"""End-to-end scenario tests for Masthishq.

Each test executes a full user journey across multiple API layers using
the shared conftest fixtures (synchronous SQLite + in-memory Qdrant).

Scenarios:
  1.  Caregiver registration and patient setup
  2.  Family-member enrolment (face recognition pipeline)
  3.  Known-person recognition → grounded introduction
  4.  Unknown-person recognition → safe unknown response
  5.  Memory creation and timeline retrieval
  6.  Environmental awareness with object detection
  7.  Daily-companion reminder lifecycle
  8.  Memory-conversation RAG pipeline
  9.  Multi-caregiver contribution and approval workflow
  10. Familiar-voice-message upload, management, and playback
"""

from __future__ import annotations

import io
import wave
from datetime import datetime, timedelta
from pathlib import Path

import cv2
import numpy as np
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

from app.core.config import Settings
from app.main import create_app
from app.repositories.init_db import init_database
from app.services.face_pipeline_service import DetectedFace
from app.services.object_detector_service import RawObjectDetection

# ---------------------------------------------------------------------------
# Minimal AI stubs matching patterns in test_people_recognition.py,
# test_awareness.py, and test_conversation.py
# ---------------------------------------------------------------------------


class _StubFaceAnalyzer:
    model_name = "buffalo_l"

    def __init__(self) -> None:
        self.next_faces: list[DetectedFace] = []

    def analyze(self, image_bgr: np.ndarray) -> list[DetectedFace]:
        _ = image_bgr
        return list(self.next_faces)


class _StubYoloDetector:
    model_name = "yolov8n.pt"

    def __init__(self) -> None:
        self.next_detections: list[RawObjectDetection] = []
        self.unavailable: bool = False

    def detect(
        self,
        image_bgr: np.ndarray,
        *,
        confidence_threshold: float,
        max_detections: int,
    ) -> list[RawObjectDetection]:
        _ = image_bgr
        filtered = [d for d in self.next_detections if d.confidence >= confidence_threshold]
        return filtered[:max_detections]


class _StubConversationLLM:
    """Implements NarrationLLMClient Protocol."""

    def __init__(self, reply: str) -> None:
        self.reply = reply

    def generate(self, *, system_prompt: str, user_prompt: str, model: str) -> str:
        _ = (system_prompt, user_prompt, model)
        return self.reply


# ---------------------------------------------------------------------------
# Shared helpers (mirror patterns from test_contributions.py / test_voice_messages.py)
# ---------------------------------------------------------------------------


def _register(
    c: TestClient,
    email: str,
    *,
    role: str = "caregiver",
    full_name: str = "Test User",
) -> dict:
    r = c.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Password123!", "full_name": full_name, "role": role},
    )
    assert r.status_code == 201, r.text
    return r.json()  # {"user": {...}, "tokens": {"access_token": ...}}


def _headers(reg_response: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {reg_response['tokens']['access_token']}"}


def _login_headers(c: TestClient, email: str) -> dict[str, str]:
    r = c.post("/api/v1/auth/login", json={"email": email, "password": "Password123!"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['tokens']['access_token']}"}


def _create_patient(c: TestClient, h: dict, name: str = "Elder Patient") -> str:
    r = c.post(
        "/api/v1/patients",
        headers=h,
        json={"display_name": name, "preferred_name": name.split()[0]},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _grant_consent(c: TestClient, h: dict, pid: str, scope: str) -> None:
    r = c.put(f"/api/v1/patients/{pid}/consents/{scope}", headers=h, json={"status": "granted"})
    assert r.status_code == 200, f"consent grant failed for {scope}: {r.text}"


def _make_jpeg_bytes(*, width: int = 320, height: int = 320, brightness: int = 130) -> bytes:
    img = np.full((height, width, 3), brightness, dtype=np.uint8)
    for step in range(40, 260, 14):
        cv2.line(img, (step, 40), (step, 260), (max(0, brightness - 70), 80, 200), 2)
        cv2.line(img, (40, step), (260, step), (min(255, brightness + 70), 190, 90), 2)
    _, buf = cv2.imencode(".jpg", img)
    return buf.tobytes()


def _make_wav_bytes(duration_ms: int = 100) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x00\x00" * int(16000 * duration_ms / 1000))
    return buf.getvalue()


def _unit_vector(dim: int, seed: int, secondary_weight: float = 0.0) -> list[float]:
    vec = np.zeros(dim, dtype=np.float32)
    vec[seed] = 1.0
    if secondary_weight:
        vec[(seed + 1) % dim] = secondary_weight
    return (vec / np.linalg.norm(vec)).tolist()


def _make_settings(tmp_path: Path, db_name: str = "e2e.db") -> Settings:
    return Settings(
        app_name="Masthishq",
        app_env="test",
        app_version="0.1.0",
        log_level="WARNING",
        log_format="json",
        database_url=f"sqlite+pysqlite:///{tmp_path / db_name}",
        qdrant_url=":memory:",
        local_storage_path=str(tmp_path / "storage"),
        jwt_secret_key="test-secret-key-at-least-thirty-two-bytes-long",
        allow_admin_registration=True,
        groq_api_key="",
    )


# ===========================================================================
# Scenario 1: Caregiver registration and patient setup
# ===========================================================================


class TestScenario01CaregiverAndPatientSetup:
    """register → login → create patient → verify isolation."""

    def test_caregiver_registers_and_creates_patient(self, client: TestClient) -> None:
        reg = _register(client, "cg1@example.com", full_name="Care Giver")
        assert reg["user"]["email"] == "cg1@example.com"
        h = _headers(reg)

        pid = _create_patient(client, h, "Grandma Rose")

        r = client.get(f"/api/v1/patients/{pid}", headers=h)
        assert r.status_code == 200
        assert r.json()["display_name"] == "Grandma Rose"

        r = client.get("/api/v1/patients", headers=h)
        assert r.status_code == 200
        assert pid in [p["id"] for p in r.json()]

    def test_unauthenticated_access_is_rejected(self, client: TestClient) -> None:
        r = client.get("/api/v1/patients")
        assert r.status_code == 401

    def test_caregiver_cannot_access_other_caregivers_patient(self, client: TestClient) -> None:
        h1 = _headers(_register(client, "cg_a@example.com"))
        h2 = _headers(_register(client, "cg_b@example.com"))
        pid = _create_patient(client, h1)

        r = client.get(f"/api/v1/patients/{pid}", headers=h2)
        assert r.status_code in (403, 404)


# ===========================================================================
# Scenario 2: Family-member enrolment
# ===========================================================================


class TestScenario02FamilyMemberEnrolment:
    """Create family member → grant consent → enroll photo → verify profile."""

    def test_family_member_enrolment_pipeline(self, tmp_path: Path) -> None:
        analyzer = _StubFaceAnalyzer()
        app = create_app(
            settings=_make_settings(tmp_path, "enrol.db"),
            qdrant_client=QdrantClient(location=":memory:"),
            face_analyzer=analyzer,
        )
        init_database(app.state.db_engine, app.state.session_factory)

        with TestClient(app) as c:
            h = _headers(_register(c, "enrol_cg@example.com"))
            pid = _create_patient(c, h)
            _grant_consent(c, h, pid, "face_recognition")

            fm = c.post(
                f"/api/v1/patients/{pid}/family-members",
                headers=h,
                json={"full_name": "Uncle Bob", "relationship_to_patient": "Uncle"},
            )
            assert fm.status_code == 201, fm.text
            person_id = fm.json()["id"]

            # Grant per-person consent
            cp = c.put(
                f"/api/v1/patients/{pid}/people/{person_id}/consent",
                headers=h,
                json={"status": "granted"},
            )
            assert cp.status_code == 200, cp.text

            # Inject face with valid embedding
            emb = _unit_vector(512, 10)
            analyzer.next_faces = [
                DetectedFace(bbox=(70, 70, 230, 230), det_score=0.98, embedding=emb)
            ]
            enroll = c.post(
                f"/api/v1/patients/{pid}/people/{person_id}/enroll",
                headers=h,
                files=[("files", ("face.jpg", _make_jpeg_bytes(), "image/jpeg"))],
            )
            assert enroll.status_code == 201, enroll.text
            assert enroll.json()["embedding_count"] == 1

            # Verify profile still accessible
            r = c.get(f"/api/v1/patients/{pid}/people/{person_id}", headers=h)
            assert r.status_code == 200
            assert r.json()["full_name"] == "Uncle Bob"

    def test_enrolment_requires_face_recognition_consent(self, client: TestClient) -> None:
        h = _headers(_register(client, "enrol_nc@example.com"))
        pid = _create_patient(client, h)
        # face_recognition consent NOT granted

        fm = client.post(
            f"/api/v1/patients/{pid}/family-members",
            headers=h,
            json={"full_name": "Aunt Sue", "relationship_to_patient": "Aunt"},
        )
        assert fm.status_code == 201, fm.text
        person_id = fm.json()["id"]

        r = client.post(
            f"/api/v1/patients/{pid}/people/{person_id}/enroll",
            headers=h,
            files=[("files", ("face.jpg", _make_jpeg_bytes(), "image/jpeg"))],
        )
        assert r.status_code == 403, r.text


# ===========================================================================
# Scenario 3: Known-person recognition → grounded introduction
# ===========================================================================


class TestScenario03KnownPersonRecognition:
    def test_recognition_endpoint_known_person(self, tmp_path: Path) -> None:
        analyzer = _StubFaceAnalyzer()
        app = create_app(
            settings=_make_settings(tmp_path, "recog.db"),
            qdrant_client=QdrantClient(location=":memory:"),
            face_analyzer=analyzer,
        )
        init_database(app.state.db_engine, app.state.session_factory)

        with TestClient(app) as c:
            h = _headers(_register(c, "recog_cg@example.com"))
            pid = _create_patient(c, h)
            _grant_consent(c, h, pid, "face_recognition")

            fm = c.post(
                f"/api/v1/patients/{pid}/family-members",
                headers=h,
                json={"full_name": "Rahul", "relationship_to_patient": "Son"},
            )
            assert fm.status_code == 201
            person_id = fm.json()["id"]

            c.put(
                f"/api/v1/patients/{pid}/people/{person_id}/consent",
                headers=h,
                json={"status": "granted"},
            )

            emb = _unit_vector(512, 12)
            analyzer.next_faces = [
                DetectedFace(bbox=(70, 70, 230, 230), det_score=0.98, embedding=emb)
            ]
            c.post(
                f"/api/v1/patients/{pid}/people/{person_id}/enroll",
                headers=h,
                files=[("files", ("rahul.jpg", _make_jpeg_bytes(), "image/jpeg"))],
            )

            # Recognition request
            rec = c.post(
                f"/api/v1/patients/{pid}/people/recognize",
                headers=h,
                files={"frame": ("cam.jpg", _make_jpeg_bytes(), "image/jpeg")},
            )
            assert rec.status_code == 200, rec.text
            body = rec.json()
            assert body["status"] == "recognized"
            assert "Rahul" in body["introduction"]
            assert body["frame_retained"] is False

    def test_recognition_without_consent_is_rejected(self, client: TestClient) -> None:
        h = _headers(_register(client, "recog_nc@example.com"))
        pid = _create_patient(client, h)
        # No face_recognition consent

        r = client.post(
            f"/api/v1/patients/{pid}/people/recognize",
            headers=h,
            files={"frame": ("cam.jpg", _make_jpeg_bytes(), "image/jpeg")},
        )
        assert r.status_code == 403, r.text


# ===========================================================================
# Scenario 4: Unknown-person safety (no false positive)
# ===========================================================================


class TestScenario04UnknownPersonSafety:
    def test_no_false_positive_for_unknown_person(self, tmp_path: Path) -> None:
        analyzer = _StubFaceAnalyzer()
        app = create_app(
            settings=_make_settings(tmp_path, "unknown.db"),
            qdrant_client=QdrantClient(location=":memory:"),
            face_analyzer=analyzer,
        )
        init_database(app.state.db_engine, app.state.session_factory)

        with TestClient(app) as c:
            h = _headers(_register(c, "unknown_cg@example.com"))
            pid = _create_patient(c, h)
            _grant_consent(c, h, pid, "face_recognition")

            # No enrolled people; submit a stranger embedding
            stranger_emb = _unit_vector(512, 200)
            analyzer.next_faces = [
                DetectedFace(bbox=(70, 70, 230, 230), det_score=0.98, embedding=stranger_emb)
            ]
            r = c.post(
                f"/api/v1/patients/{pid}/people/recognize",
                headers=h,
                files={"frame": ("stranger.jpg", _make_jpeg_bytes(), "image/jpeg")},
            )
            assert r.status_code == 200, r.text
            # Must never return "recognized" when no enrolled people exist
            assert r.json()["status"] != "recognized", (
                "False positive: system returned 'recognized' with no enrolled people. "
                f"Response: {r.json()}"
            )


# ===========================================================================
# Scenario 5: Memory creation and timeline retrieval
# ===========================================================================


class TestScenario05MemoryTimeline:
    def test_full_memory_creation_and_timeline_flow(self, client: TestClient) -> None:
        h = _headers(_register(client, "mem_cg@example.com"))
        pid = _create_patient(client, h)

        # Create memory
        r = client.post(
            f"/api/v1/patients/{pid}/memories",
            headers=h,
            json={
                "title": "First birthday",
                "description": "Alice's first birthday at home.",
                "event_year": 1941,
                "category_slug": "family",
            },
        )
        assert r.status_code == 201, r.text
        mid = r.json()["id"]

        # Attach photo
        r = client.post(
            f"/api/v1/patients/{pid}/memories/{mid}/images",
            headers=h,
            files={"file": ("birthday.jpg", _make_jpeg_bytes(), "image/jpeg")},
        )
        assert r.status_code == 201, r.text

        # List memories
        r = client.get(f"/api/v1/patients/{pid}/memories", headers=h)
        assert r.status_code == 200
        assert mid in [m["id"] for m in r.json()]

        # Fetch single memory
        r = client.get(f"/api/v1/patients/{pid}/memories/{mid}", headers=h)
        assert r.status_code == 200
        assert r.json()["title"] == "First birthday"


# ===========================================================================
# Scenario 6: Environmental awareness
# ===========================================================================


class TestScenario06EnvironmentalAwareness:
    def test_awareness_endpoint_returns_valid_response(self, tmp_path: Path) -> None:
        detector = _StubYoloDetector()
        detector.next_detections = [
            RawObjectDetection(raw_label="cup", confidence=0.88, bbox=(50, 50, 150, 150)),
        ]
        app = create_app(
            settings=_make_settings(tmp_path, "aware.db"),
            qdrant_client=QdrantClient(location=":memory:"),
            object_detector=detector,
        )
        init_database(app.state.db_engine, app.state.session_factory)

        with TestClient(app) as c:
            h = _headers(_register(c, "aware_cg@example.com"))
            pid = _create_patient(c, h)
            _grant_consent(c, h, pid, "object_recognition")

            r = c.post(
                f"/api/v1/patients/{pid}/awareness/analyze",
                headers=h,
                files={"frame": ("scene.jpg", _make_jpeg_bytes(), "image/jpeg")},
                data={"include_crops": "true"},
            )
            assert r.status_code == 200, r.text
            body = r.json()
            assert body["frame_retained"] is False
            assert len(body["detections"]) == 1
            assert body["detections"][0]["object_class"] == "cup"

    def test_awareness_without_consent_is_rejected(self, client: TestClient) -> None:
        h = _headers(_register(client, "aware_nc@example.com"))
        pid = _create_patient(client, h)
        # object_recognition NOT granted

        r = client.post(
            f"/api/v1/patients/{pid}/awareness/analyze",
            headers=h,
            files={"frame": ("scene.jpg", _make_jpeg_bytes(), "image/jpeg")},
        )
        assert r.status_code == 403, r.text


# ===========================================================================
# Scenario 7: Daily-companion reminder lifecycle
# ===========================================================================


class TestScenario07ReminderLifecycle:
    def test_reminder_creation_and_acknowledgement(self, client: TestClient) -> None:
        h = _headers(_register(client, "remind_cg@example.com"))
        pid = _create_patient(client, h)

        # Create medication reminder
        r = client.post(
            f"/api/v1/patients/{pid}/companion/reminders",
            headers=h,
            json={
                "title": "Morning Blood Pressure Pill",
                "reminder_type": "medication",
                "timezone": "UTC",
                "grace_period_minutes": 30,
                "schedule": {"frequency": "daily", "time_of_day": "08:00:00", "days_of_week": []},
                "medication_detail": {
                    "medication_name": "BP Tablet",
                    "caregiver_dosage_note": "1 tablet",
                    "caregiver_instructions": "Take with breakfast.",
                },
            },
        )
        assert r.status_code == 201, r.text
        rid = r.json()["id"]
        next_run_iso = r.json()["schedules"][0]["next_run_at"]
        next_run = datetime.fromisoformat(next_run_iso.replace("Z", "+00:00"))

        # Process to create due occurrence
        proc = client.post(
            f"/api/v1/patients/{pid}/companion/process",
            headers=h,
            params={"as_of": (next_run + timedelta(minutes=1)).isoformat()},
        )
        assert proc.status_code == 200
        assert proc.json()["due_created_count"] == 1

        # Dashboard shows current reminder
        dash = client.get(f"/api/v1/patients/{pid}/companion/dashboard", headers=h)
        assert dash.status_code == 200
        occ_id = dash.json()["current_reminder"]["id"]

        # Acknowledge occurrence
        ack = client.post(
            f"/api/v1/patients/{pid}/companion/occurrences/{occ_id}/acknowledge",
            headers=h,
            json={"note": "Seen at kitchen table"},
        )
        assert ack.status_code == 200, ack.text
        assert ack.json()["status"] == "acknowledged"
        assert "not proof" in ack.json()["acknowledgement_disclaimer"].lower()

        # Reminder still listed
        rems = client.get(f"/api/v1/patients/{pid}/companion/reminders", headers=h)
        assert rems.status_code == 200
        assert rid in [item["id"] for item in rems.json()]


# ===========================================================================
# Scenario 8: Memory-conversation RAG pipeline
# ===========================================================================


class TestScenario08MemoryConversation:
    def test_conversation_rag_pipeline(self, tmp_path: Path) -> None:
        llm = _StubConversationLLM("Alice hosted a lovely garden tea party in 1965.")
        app = create_app(
            settings=_make_settings(tmp_path, "conv.db"),
            qdrant_client=QdrantClient(location=":memory:"),
            conversation_llm_client=llm,
        )
        init_database(app.state.db_engine, app.state.session_factory)

        with TestClient(app) as c:
            h = _headers(_register(c, "conv_cg@example.com"))
            pid = _create_patient(c, h)

            # Seed and verify memory
            r = c.post(
                f"/api/v1/patients/{pid}/memories",
                headers=h,
                json={
                    "title": "Garden tea party",
                    "description": "Alice hosted a beautiful garden tea party in 1965.",
                    "event_year": 1965,
                    "category_slug": "family",
                    "consent_status": "granted",
                },
            )
            assert r.status_code == 201, r.text
            mid = r.json()["id"]

            ver = c.post(
                f"/api/v1/patients/{pid}/memories/{mid}/verify",
                headers=h,
                json={"verification_status": "verified"},
            )
            assert ver.status_code == 200, ver.text

            # Ask AI companion
            ask = c.post(
                f"/api/v1/patients/{pid}/conversations/ask",
                headers=h,
                json={"question": "Tell me about Alice's garden tea party.", "speak": False},
            )
            assert ask.status_code == 201, ask.text
            body = ask.json()
            assert body["insufficient_evidence"] is False
            assert mid in body["source_memory_ids"]
            assert "garden" in body["answer_text"].lower()

    def test_conversation_without_ai_consent_is_rejected(self, client: TestClient) -> None:
        h = _headers(_register(client, "conv_nc@example.com"))
        pid = _create_patient(client, h)

        # Revoke ai_storytelling (auto-granted on patient creation)
        rev = client.put(
            f"/api/v1/patients/{pid}/consents/ai_storytelling",
            headers=h,
            json={"status": "revoked"},
        )
        assert rev.status_code == 200, rev.text

        r = client.post(
            f"/api/v1/patients/{pid}/conversations/ask",
            headers=h,
            json={"question": "What is Alice's favourite colour?", "speak": False},
        )
        assert r.status_code == 403, r.text


# ===========================================================================
# Scenario 9: Multi-caregiver contribution and approval workflow
# ===========================================================================


class TestScenario09ContributionApprovalWorkflow:
    def test_contribution_lifecycle(self, client: TestClient) -> None:
        h1 = _headers(_register(client, "primary_cg@example.com", full_name="Primary Carer"))
        h2 = _headers(_register(client, "secondary_cg@example.com", full_name="Family Helper"))
        pid = _create_patient(client, h1)

        # Invite secondary caregiver
        inv_r = client.post(
            f"/api/v1/patients/{pid}/invitations",
            headers=h1,
            json={
                "invitee_email": "secondary_cg@example.com",
                "invitee_name": "Family Helper",
                "relationship_label": "daughter",
                "permission_level": "contributor",
            },
        )
        assert inv_r.status_code == 201, inv_r.text
        inv_id = inv_r.json()["id"]

        # Secondary accepts
        acc = client.post(f"/api/v1/invitations/{inv_id}/accept", headers=h2)
        assert acc.status_code == 200, acc.text

        # Secondary creates a contribution
        create_r = client.post(
            f"/api/v1/patients/{pid}/contributions",
            headers=h2,
            json={
                "title": "Summer picnic 1970",
                "description": "We had a wonderful summer picnic in the park.",
                "category_slug": "family",
                "event_year": 1970,
            },
        )
        assert create_r.status_code == 201, create_r.text
        cid = create_r.json()["id"]
        assert create_r.json()["workflow_stage"] == "draft"

        # Submit
        sub = client.post(f"/api/v1/patients/{pid}/contributions/{cid}/submit", headers=h2)
        assert sub.status_code == 200, sub.text
        assert sub.json()["workflow_stage"] == "submitted"

        # Primary begins review
        begin = client.post(f"/api/v1/patients/{pid}/contributions/{cid}/begin-review", headers=h1)
        assert begin.status_code == 200, begin.text
        assert begin.json()["workflow_stage"] == "pending_review"

        # Primary approves
        approve = client.post(
            f"/api/v1/patients/{pid}/contributions/{cid}/review",
            headers=h1,
            json={"decision": "approved", "review_notes": "Looks good!"},
        )
        assert approve.status_code == 200, approve.text
        assert approve.json()["workflow_stage"] == "approved"

    def test_uninvited_caregiver_cannot_contribute(self, client: TestClient) -> None:
        h1 = _headers(_register(client, "prim2_cg@example.com"))
        pid = _create_patient(client, h1)

        h_stranger = _headers(_register(client, "stranger@example.com"))
        r = client.post(
            f"/api/v1/patients/{pid}/contributions",
            headers=h_stranger,
            json={"title": "Fake memory", "description": "Fake content", "category_slug": "family"},
        )
        assert r.status_code in (403, 404)


# ===========================================================================
# Scenario 10: Familiar-voice-message lifecycle
# ===========================================================================


class TestScenario10FamiliarVoiceMessages:
    def test_voice_message_full_lifecycle(self, client: TestClient) -> None:
        h = _headers(_register(client, "voice_cg@example.com"))
        pid = _create_patient(client, h)

        wav_bytes = _make_wav_bytes(200)

        # Upload with consent
        r = client.post(
            f"/api/v1/patients/{pid}/voice-messages",
            headers=h,
            data={"title": "Love from Grandma", "consent_acknowledged": "true"},
            files={"audio": ("message.wav", io.BytesIO(wav_bytes), "audio/wav")},
        )
        assert r.status_code == 201, r.text
        vm_id = r.json()["id"]

        # List
        r = client.get(f"/api/v1/patients/{pid}/voice-messages", headers=h)
        assert r.status_code == 200
        assert vm_id in [v["id"] for v in r.json()["items"]]

        # Fetch metadata
        r = client.get(f"/api/v1/patients/{pid}/voice-messages/{vm_id}", headers=h)
        assert r.status_code == 200
        assert r.json()["id"] == vm_id

        # Stream audio
        r = client.get(f"/api/v1/patients/{pid}/voice-messages/{vm_id}/audio", headers=h)
        assert r.status_code == 200, r.text
        assert len(r.content) > 0

    def test_upload_without_consent_is_rejected(self, client: TestClient) -> None:
        h = _headers(_register(client, "voice_nc@example.com"))
        pid = _create_patient(client, h)

        r = client.post(
            f"/api/v1/patients/{pid}/voice-messages",
            headers=h,
            data={"title": "No consent", "consent_acknowledged": "false"},
            files={"audio": ("msg.wav", io.BytesIO(_make_wav_bytes(100)), "audio/wav")},
        )
        assert r.status_code in (400, 422), r.text

    def test_unrelated_user_cannot_access_voice_message(self, client: TestClient) -> None:
        h1 = _headers(_register(client, "vm_owner@example.com"))
        pid = _create_patient(client, h1)
        wav_bytes = _make_wav_bytes(100)

        r = client.post(
            f"/api/v1/patients/{pid}/voice-messages",
            headers=h1,
            data={"title": "Private", "consent_acknowledged": "true"},
            files={"audio": ("msg.wav", io.BytesIO(wav_bytes), "audio/wav")},
        )
        assert r.status_code == 201, r.text
        vm_id = r.json()["id"]

        h2 = _headers(_register(client, "vm_intruder@example.com"))
        r = client.get(f"/api/v1/patients/{pid}/voice-messages/{vm_id}", headers=h2)
        assert r.status_code in (403, 404)
