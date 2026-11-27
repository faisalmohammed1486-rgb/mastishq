"""Tests for Phase 06 Memory Conversation RAG, grounding, hallucination guardrails, and voice."""

from pathlib import Path

from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

from app.core.config import Settings
from app.main import create_app
from app.repositories.init_db import init_database
from app.services.conversation_service import (
    INSUFFICIENT_EVIDENCE_MESSAGE,
    MEDICAL_REFUSAL_MESSAGE,
)
from app.services.speech_service import (
    SpeechSynthesisResult,
    SpeechTranscriptionResult,
)


class StubConversationLLM:
    """Controllable LLM stub capturing grounded prompts for verification."""

    def __init__(self, reply: str, *, should_fail: bool = False) -> None:
        self.reply = reply
        self.should_fail = should_fail
        self.calls: list[dict[str, str]] = []

    def generate(self, *, system_prompt: str, user_prompt: str, model: str) -> str:
        self.calls.append(
            {
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "model": model,
            }
        )
        if self.should_fail:
            raise RuntimeError("Simulated LLM outage")
        return self.reply


class StubSTTProvider:
    """Modular STT stub returning a deterministic transcript from uploaded audio."""

    def __init__(self, transcript: str = "Tell me about the family trip to Mysore") -> None:
        self.transcript = transcript
        self.calls = 0

    def transcribe(
        self,
        *,
        audio_bytes: bytes,
        filename: str,
        mime_type: str,
        language: str | None = None,
    ) -> SpeechTranscriptionResult:
        self.calls += 1
        assert len(audio_bytes) > 0
        return SpeechTranscriptionResult(
            text=self.transcript,
            provider="stub-stt",
            language=language,
        )


class StubTTSProvider:
    """Modular TTS stub returning mock audio bytes for spoken playback verification."""

    def __init__(self, audio_bytes: bytes = b"RIFFmockwavdata") -> None:
        self.audio_bytes = audio_bytes
        self.last_text = ""

    def synthesize(self, *, text: str, language: str = "en") -> SpeechSynthesisResult:
        self.last_text = text
        return SpeechSynthesisResult(
            mode="audio_bytes",
            provider="stub-tts",
            audio_bytes=self.audio_bytes,
            mime_type="audio/wav",
        )


def _make_settings(tmp_path: Path, name: str = "conv.db") -> Settings:
    return Settings(
        app_name="Masthishq",
        app_env="test",
        app_version="0.1.0",
        log_level="WARNING",
        log_format="json",
        database_url=f"sqlite+pysqlite:///{tmp_path / name}",
        qdrant_url=":memory:",
        local_storage_path=str(tmp_path / "storage"),
        jwt_secret_key="test-secret-key-at-least-thirty-two-bytes-long",
        allow_admin_registration=True,
        groq_api_key="",
    )


def _register_caregiver_and_patient(
    client: TestClient,
    *,
    email: str,
    patient_name: str,
    preferred_name: str,
) -> tuple[dict[str, str], str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "Password123!",
            "full_name": "Caregiver User",
            "role": "caregiver",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['tokens']['access_token']}"}
    patient = client.post(
        "/api/v1/patients",
        headers=headers,
        json={"display_name": patient_name, "preferred_name": preferred_name},
    )
    assert patient.status_code == 201
    return headers, patient.json()["id"]


def _seed_memory(
    client: TestClient,
    headers: dict[str, str],
    patient_id: str,
    *,
    title: str,
    description: str,
    event_year: int | None = None,
    related_people_names: list[str] | None = None,
    verify: bool = True,
) -> str:
    resp = client.post(
        f"/api/v1/patients/{patient_id}/memories",
        headers=headers,
        json={
            "title": title,
            "description": description,
            "category_slug": "travel",
            "event_year": event_year,
            "related_people_names": related_people_names or [],
            "consent_status": "granted",
        },
    )
    assert resp.status_code == 201
    mem_id = resp.json()["id"]
    if verify:
        ver = client.post(
            f"/api/v1/patients/{patient_id}/memories/{mem_id}/verify",
            headers=headers,
            json={"verification_status": "verified", "consent_status": "granted"},
        )
        assert ver.status_code == 200
    return mem_id


def test_grounded_rag_retrieval_and_evidence_sources(tmp_path: Path) -> None:
    llm = StubConversationLLM(
        "You enjoyed a wonderful family trip to Mysore in 2018 with Rahul."
    )
    app = create_app(
        settings=_make_settings(tmp_path),
        qdrant_client=QdrantClient(location=":memory:"),
        conversation_llm_client=llm,
    )
    init_database(app.state.db_engine, app.state.session_factory)

    with TestClient(app) as client:
        headers, patient_id = _register_caregiver_and_patient(
            client,
            email="rag@example.com",
            patient_name="Raghavendra Rao",
            preferred_name="Appa",
        )
        verified_id = _seed_memory(
            client,
            headers,
            patient_id,
            title="Family trip to Mysore",
            description="Visited Mysore Palace and walked in Brindavan Gardens together.",
            event_year=2018,
            related_people_names=["Rahul"],
            verify=True,
        )
        unverified_id = _seed_memory(
            client,
            headers,
            patient_id,
            title="Unverified Mysore note",
            description="Secret draft detail that must never be surfaced by RAG.",
            event_year=2019,
            related_people_names=["SecretDraftPerson"],
            verify=False,
        )

        resp = client.post(
            f"/api/v1/patients/{patient_id}/conversations/ask",
            headers=headers,
            json={"question": "Tell me about our trip to Mysore.", "speak": False},
        )
        assert resp.status_code == 201
        body = resp.json()
        assert body["insufficient_evidence"] is False
        assert body["hallucination_rejected"] is False
        assert body["source_memory_ids"] == [verified_id]
        assert unverified_id not in body["source_memory_ids"]
        assert "Mysore" in body["answer_text"]
        assert len(llm.calls) == 1
        assert "SecretDraftPerson" not in llm.calls[0]["user_prompt"]
        assert "Brindavan Gardens" in llm.calls[0]["user_prompt"]


def test_insufficient_evidence_returns_required_fallback(tmp_path: Path) -> None:
    llm = StubConversationLLM("You climbed Mount Everest in 1995.")
    app = create_app(
        settings=_make_settings(tmp_path),
        qdrant_client=QdrantClient(location=":memory:"),
        conversation_llm_client=llm,
    )
    init_database(app.state.db_engine, app.state.session_factory)

    with TestClient(app) as client:
        headers, patient_id = _register_caregiver_and_patient(
            client,
            email="insufficient@example.com",
            patient_name="Meera Nair",
            preferred_name="Amma",
        )
        _seed_memory(
            client,
            headers,
            patient_id,
            title="Family trip to Mysore",
            description="A warm holiday with Rahul.",
            event_year=2018,
            related_people_names=["Rahul"],
            verify=True,
        )

        resp = client.post(
            f"/api/v1/patients/{patient_id}/conversations/ask",
            headers=headers,
            json={"question": "Did we ever climb Mount Everest?"},
        )
        assert resp.status_code == 201
        body = resp.json()
        assert body["insufficient_evidence"] is True
        assert body["answer_text"] == INSUFFICIENT_EVIDENCE_MESSAGE
        assert body["source_memory_ids"] == []
        assert len(llm.calls) == 0


def test_hallucination_rejection_blocks_invented_names_and_years(tmp_path: Path) -> None:
    fabricated_llm = StubConversationLLM(
        "Vikram met you in London during 1995 for the Mysore trip."
    )
    app = create_app(
        settings=_make_settings(tmp_path),
        qdrant_client=QdrantClient(location=":memory:"),
        conversation_llm_client=fabricated_llm,
    )
    init_database(app.state.db_engine, app.state.session_factory)

    with TestClient(app) as client:
        headers, patient_id = _register_caregiver_and_patient(
            client,
            email="hallucination@example.com",
            patient_name="Suresh Iyer",
            preferred_name="Suresh",
        )
        _seed_memory(
            client,
            headers,
            patient_id,
            title="Family trip to Mysore",
            description="You enjoyed Mysore Palace with Rahul.",
            event_year=2018,
            related_people_names=["Rahul"],
            verify=True,
        )

        resp = client.post(
            f"/api/v1/patients/{patient_id}/conversations/ask",
            headers=headers,
            json={"question": "Who came on our Mysore trip?"},
        )
        assert resp.status_code == 201
        body = resp.json()
        assert body["hallucination_rejected"] is True
        assert body["degraded_fallback"] is True
        assert "Vikram" not in body["answer_text"]
        assert "London" not in body["answer_text"]
        assert "1995" not in body["answer_text"]
        assert "Mysore" in body["answer_text"]


def test_distress_and_medical_safety_guardrails(tmp_path: Path) -> None:
    llm = StubConversationLLM("Should never be used for unsafe queries.")
    app = create_app(
        settings=_make_settings(tmp_path),
        qdrant_client=QdrantClient(location=":memory:"),
        conversation_llm_client=llm,
    )
    init_database(app.state.db_engine, app.state.session_factory)

    with TestClient(app) as client:
        headers, patient_id = _register_caregiver_and_patient(
            client,
            email="safety@example.com",
            patient_name="Ananya Sharma",
            preferred_name="Ananya",
        )

        med_resp = client.post(
            f"/api/v1/patients/{patient_id}/conversations/ask",
            headers=headers,
            json={"question": "Can you diagnose if I have Alzheimer's and prescribe pills?"},
        )
        assert med_resp.status_code == 201
        med_body = med_resp.json()
        assert med_body["safety_flagged"] is True
        assert med_body["safety_reason"] == "medical_advice_refused"
        assert med_body["answer_text"] == MEDICAL_REFUSAL_MESSAGE

        distress_resp = client.post(
            f"/api/v1/patients/{patient_id}/conversations/ask",
            headers=headers,
            json={
                "question": "I am very scared and lost and do not know where I am.",
                "session_id": med_body["session_id"],
            },
        )
        assert distress_resp.status_code == 201
        distress_body = distress_resp.json()
        assert distress_body["safety_flagged"] is True
        assert distress_body["safety_reason"] == "distress_support"
        assert "safe" in distress_body["answer_text"].lower()
        assert len(llm.calls) == 0


def test_followup_context_and_conversation_history(tmp_path: Path) -> None:
    llm = StubConversationLLM("Your family trip to Mysore took place in 2018 with Rahul.")
    app = create_app(
        settings=_make_settings(tmp_path),
        qdrant_client=QdrantClient(location=":memory:"),
        conversation_llm_client=llm,
    )
    init_database(app.state.db_engine, app.state.session_factory)

    with TestClient(app) as client:
        headers, patient_id = _register_caregiver_and_patient(
            client,
            email="followup@example.com",
            patient_name="Lakshmi Menon",
            preferred_name="Lakshmi",
        )
        mem_id = _seed_memory(
            client,
            headers,
            patient_id,
            title="Family trip to Mysore",
            description="Enjoyed evening lights at Mysore Palace with Rahul.",
            event_year=2018,
            related_people_names=["Rahul"],
            verify=True,
        )

        first = client.post(
            f"/api/v1/patients/{patient_id}/conversations/ask",
            headers=headers,
            json={"question": "Tell me about the Mysore trip."},
        )
        assert first.status_code == 201
        session_id = first.json()["session_id"]

        followup = client.post(
            f"/api/v1/patients/{patient_id}/conversations/ask",
            headers=headers,
            json={"question": "When was that?", "session_id": session_id},
        )
        assert followup.status_code == 201
        fu_body = followup.json()
        assert fu_body["session_id"] == session_id
        assert fu_body["rewritten_query"] is not None
        assert "mysore" in fu_body["rewritten_query"].lower()
        assert mem_id in fu_body["source_memory_ids"]

        history = client.get(
            f"/api/v1/patients/{patient_id}/conversations",
            headers=headers,
            params={"session_id": session_id},
        )
        assert history.status_code == 200
        hist_body = history.json()
        assert len(hist_body["sessions"]) == 1
        assert len(hist_body["active_session"]["turns"]) == 2


def test_cross_patient_isolation_prevents_memory_and_session_leakage(tmp_path: Path) -> None:
    app = create_app(
        settings=_make_settings(tmp_path),
        qdrant_client=QdrantClient(location=":memory:"),
    )
    init_database(app.state.db_engine, app.state.session_factory)

    with TestClient(app) as client:
        headers_a, patient_a = _register_caregiver_and_patient(
            client,
            email="caregiver.a@example.com",
            patient_name="Patient Alpha",
            preferred_name="Alpha",
        )
        headers_b, patient_b = _register_caregiver_and_patient(
            client,
            email="caregiver.b@example.com",
            patient_name="Patient Beta",
            preferred_name="Beta",
        )
        _seed_memory(
            client,
            headers_a,
            patient_a,
            title="Alpha private trip to Darjeeling",
            description="Tea gardens with Kavita.",
            event_year=2016,
            related_people_names=["Kavita"],
            verify=True,
        )

        ask_a = client.post(
            f"/api/v1/patients/{patient_a}/conversations/ask",
            headers=headers_a,
            json={"question": "Tell me about Darjeeling."},
        )
        assert ask_a.status_code == 201
        session_a = ask_a.json()["session_id"]

        # Caregiver B cannot query Patient A directly
        forbidden = client.post(
            f"/api/v1/patients/{patient_a}/conversations/ask",
            headers=headers_b,
            json={"question": "Tell me about Darjeeling."},
        )
        assert forbidden.status_code == 403

        # Patient B asking about Darjeeling must not retrieve Patient A's memory
        ask_b = client.post(
            f"/api/v1/patients/{patient_b}/conversations/ask",
            headers=headers_b,
            json={"question": "Tell me about Darjeeling."},
        )
        assert ask_b.status_code == 201
        assert ask_b.json()["insufficient_evidence"] is True
        assert ask_b.json()["source_memory_ids"] == []

        # Patient B cannot attach to Patient A's session ID
        session_leak = client.post(
            f"/api/v1/patients/{patient_b}/conversations/ask",
            headers=headers_b,
            json={"question": "Hello", "session_id": session_a},
        )
        assert session_leak.status_code == 404


def test_voice_stt_input_and_tts_repeat_playback(tmp_path: Path) -> None:
    stt = StubSTTProvider(transcript="Tell me about our Mysore family trip")
    tts = StubTTSProvider(audio_bytes=b"RIFFmockwavplayback")
    llm = StubConversationLLM("You visited Mysore in 2018 with Rahul.")
    app = create_app(
        settings=_make_settings(tmp_path),
        qdrant_client=QdrantClient(location=":memory:"),
        conversation_llm_client=llm,
        stt_provider=stt,
        tts_provider=tts,
    )
    init_database(app.state.db_engine, app.state.session_factory)

    with TestClient(app) as client:
        headers, patient_id = _register_caregiver_and_patient(
            client,
            email="voice@example.com",
            patient_name="Kiran Deshmukh",
            preferred_name="Kiran",
        )
        _seed_memory(
            client,
            headers,
            patient_id,
            title="Family trip to Mysore",
            description="Visited Mysore in 2018 with Rahul.",
            event_year=2018,
            related_people_names=["Rahul"],
            verify=True,
        )

        voice_resp = client.post(
            f"/api/v1/patients/{patient_id}/conversations/voice",
            headers=headers,
            files={"audio": ("question.webm", b"fake-webm-audio-bytes", "audio/webm")},
            data={"speak": "true"},
        )
        assert voice_resp.status_code == 201
        voice_body = voice_resp.json()
        assert stt.calls == 1
        assert voice_body["input_mode"] == "voice"
        assert voice_body["question_text"] == "Tell me about our Mysore family trip"
        assert voice_body["speech"]["mode"] == "audio_bytes"
        assert voice_body["speech"]["mime_type"] == "audio/wav"
        assert voice_body["speech"]["audio_base64"] is not None

        turn_id = voice_body["id"]
        repeat_resp = client.post(
            f"/api/v1/patients/{patient_id}/conversations/turns/{turn_id}/speak",
            headers=headers,
            json={},
        )
        assert repeat_resp.status_code == 200
        repeat_body = repeat_resp.json()
        assert repeat_body["turn_id"] == turn_id
        assert repeat_body["speech"]["mode"] == "audio_bytes"
        assert tts.last_text == voice_body["answer_text"]
