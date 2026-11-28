"""Tests for Phase 02 Memory Lane timeline, photographs, consent, and grounded narration."""

from pathlib import Path

from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

from app.core.config import Settings
from app.main import create_app
from app.repositories.init_db import init_database


class StubGroqClient:
    """Deterministic stub verifying only supplied facts are sent to the LLM."""

    def __init__(self, *, should_fail: bool = False) -> None:
        self.should_fail = should_fail
        self.last_system_prompt = ""
        self.last_user_prompt = ""
        self.last_model = ""

    def generate(self, *, system_prompt: str, user_prompt: str, model: str) -> str:
        self.last_system_prompt = system_prompt
        self.last_user_prompt = user_prompt
        self.last_model = model
        if self.should_fail:
            raise RuntimeError("Simulated Groq timeout")
        return "Rahul is your son. You both enjoyed a family trip to Mysore in 2018."


def _setup_patient_context(
    client: TestClient,
    email: str = "lane.owner@example.com",
) -> tuple[str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "Password123!",
            "full_name": "Primary Caregiver",
            "role": "caregiver",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["tokens"]["access_token"]
    patient = client.post(
        "/api/v1/patients",
        headers={"Authorization": f"Bearer {token}"},
        json={"display_name": "Raghavendra Rao", "preferred_name": "Appa"},
    )
    assert patient.status_code == 201
    return token, patient.json()["id"]


def test_timeline_ordering_grouping_approximate_unknown_dates_and_filters(
    client: TestClient,
) -> None:
    token, patient_id = _setup_patient_context(client)
    headers = {"Authorization": f"Bearer {token}"}

    # Add a family member
    fm_resp = client.post(
        f"/api/v1/patients/{patient_id}/family-members",
        headers=headers,
        json={"full_name": "Rahul", "relationship_to_patient": "Son"},
    )
    assert fm_resp.status_code == 201
    rahul_id = fm_resp.json()["id"]

    # 1) Exact date memory (2018)
    m1 = client.post(
        f"/api/v1/patients/{patient_id}/memories",
        headers=headers,
        json={
            "title": "Family trip to Mysore",
            "description": "Visited Mysore Palace with Rahul.",
            "category_slug": "travel",
            "event_date": "2018-10-14",
            "event_group": "Mysore Holiday",
            "family_member_ids": [rahul_id],
        },
    )
    assert m1.status_code == 201
    verify_response = client.post(
        f"/api/v1/patients/{patient_id}/memories/{m1.json()['id']}/verify",
        headers=headers,
        json={"verification_status": "verified"},
    )
    assert verify_response.status_code == 404

    # 2) Approximate year-only memory (1992)
    m2 = client.post(
        f"/api/v1/patients/{patient_id}/memories",
        headers=headers,
        json={
            "title": "First Home Garden",
            "description": "Planted jasmine along the front porch.",
            "category_slug": "daily_life",
            "date_precision": "approximate",
            "event_year": 1992,
            "approximate_date_label": "Summer 1992",
            "event_group": "Home Milestones",
        },
    )
    assert m2.status_code == 201

    # 3) Unknown date memory
    m3 = client.post(
        f"/api/v1/patients/{patient_id}/memories",
        headers=headers,
        json={
            "title": "Favorite Brass Coffee Filter",
            "description": "Always used every morning for filter coffee.",
            "category_slug": "daily_life",
            "date_precision": "unknown",
        },
    )
    assert m3.status_code == 201

    # Year grouping (newest first, unknown last)
    tl_desc = client.get(
        f"/api/v1/patients/{patient_id}/timeline",
        headers=headers,
        params={"group_by": "year", "order": "desc"},
    )
    assert tl_desc.status_code == 200
    groups = tl_desc.json()["groups"]
    assert [g["group_key"] for g in groups] == ["2018", "1992", "unknown"]

    # Oldest first
    tl_asc = client.get(
        f"/api/v1/patients/{patient_id}/timeline",
        headers=headers,
        params={"group_by": "year", "order": "asc", "include_unknown_dates": False},
    )
    assert tl_asc.status_code == 200
    assert [g["group_key"] for g in tl_asc.json()["groups"]] == ["1992", "2018"]

    # Event grouping + person filter
    tl_event = client.get(
        f"/api/v1/patients/{patient_id}/timeline",
        headers=headers,
        params={"group_by": "event", "person": "Rahul", "category": "travel"},
    )
    assert tl_event.status_code == 200
    ev_groups = tl_event.json()["groups"]
    assert len(ev_groups) == 1
    assert ev_groups[0]["label"] == "Mysore Holiday"


def test_photograph_upload_metadata_and_linking_to_existing_memory(
    client: TestClient,
) -> None:
    token, patient_id = _setup_patient_context(client, email="photo.owner@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    fm = client.post(
        f"/api/v1/patients/{patient_id}/family-members",
        headers=headers,
        json={"full_name": "Ananya", "relationship_to_patient": "Granddaughter"},
    )
    assert fm.status_code == 201
    ananya_id = fm.json()["id"]

    mem = client.post(
        f"/api/v1/patients/{patient_id}/memories",
        headers=headers,
        json={
            "title": "Diwali Courtyard Lanterns",
            "description": "Lighting oil lamps together in the evening.",
            "category_slug": "family",
            "event_date": "2021-11-04",
        },
    )
    assert mem.status_code == 201
    memory_id = mem.json()["id"]

    # Upload standalone photograph with caregiver-authored metadata
    jpg_bytes = b"\xff\xd8\xff\xe0fake-jpeg-data"
    upload_resp = client.post(
        f"/api/v1/patients/{patient_id}/photographs",
        headers=headers,
        files={"file": ("diwali\u202fphoto.jpg", jpg_bytes, "image/jpeg")},
        data={
            "caption": "Ananya holding a diya",
            "description": "Evening celebration at home",
            "taken_date": "2021-11-04",
            "family_member_ids": ananya_id,
        },
    )
    assert upload_resp.status_code == 201
    photo = upload_resp.json()
    assert photo["memory_id"] is None
    assert photo["caption"] == "Ananya holding a diya"
    assert photo["tagged_family_members"][0]["full_name"] == "Ananya"

    # Link photograph to existing memory
    link_resp = client.post(
        f"/api/v1/patients/{patient_id}/photographs/{photo['id']}/link",
        headers=headers,
        json={"memory_id": memory_id},
    )
    assert link_resp.status_code == 200
    assert link_resp.json()["memory_id"] == memory_id

    # Verify secure download
    dl_resp = client.get(
        f"/api/v1/patients/{patient_id}/photographs/{photo['id']}",
        headers=headers,
    )
    assert dl_resp.status_code == 200
    assert dl_resp.content == jpg_bytes
    assert "filename*=UTF-8''diwali%E2%80%AFphoto.jpg" in dl_resp.headers["content-disposition"]


def test_grounded_groq_narration_fallback_and_consent_enforcement(tmp_path: Path) -> None:
    stub = StubGroqClient(should_fail=False)
    settings = Settings(
        app_name="Masthishq",
        app_env="test",
        log_level="WARNING",
        database_url=f"sqlite+pysqlite:///{tmp_path / 'narration.db'}",
        qdrant_url=":memory:",
        local_storage_path=str(tmp_path / "storage"),
        jwt_secret_key="test-secret-key-at-least-thirty-two-bytes-long",
    )
    app = create_app(
        settings=settings,
        qdrant_client=QdrantClient(location=":memory:"),
        narration_llm_client=stub,
    )
    init_database(app.state.db_engine, app.state.session_factory)

    with TestClient(app) as custom_client:
        token, patient_id = _setup_patient_context(custom_client, email="narrate@example.com")
        headers = {"Authorization": f"Bearer {token}"}

        fm = custom_client.post(
            f"/api/v1/patients/{patient_id}/family-members",
            headers=headers,
            json={"full_name": "Rahul", "relationship_to_patient": "Son"},
        )
        rahul_id = fm.json()["id"]

        mem = custom_client.post(
            f"/api/v1/patients/{patient_id}/memories",
            headers=headers,
            json={
                "title": "Family trip to Mysore",
                "description": "Enjoyed visiting Mysore together.",
                "category_slug": "travel",
                "event_year": 2018,
                "date_precision": "approximate",
                "family_member_ids": [rahul_id],
            },
        )
        memory_id = mem.json()["id"]

        # Grounded narration via stubbed Groq client
        narrate_resp = custom_client.post(
            f"/api/v1/patients/{patient_id}/memories/{memory_id}/narrate",
            headers=headers,
        )
        assert narrate_resp.status_code == 200
        payload = narrate_resp.json()
        assert payload["degraded_fallback"] is False
        assert payload["source_memory_ids"] == [memory_id]
        assert "Rahul" in stub.last_user_prompt
        assert "2018" in stub.last_user_prompt

        # Fallback when LLM raises error
        stub.should_fail = True
        fallback_resp = custom_client.post(
            f"/api/v1/patients/{patient_id}/memories/{memory_id}/narrate",
            headers=headers,
        )
        assert fallback_resp.status_code == 200
        fb = fallback_resp.json()
        assert fb["degraded_fallback"] is True
        assert fb["model_name"] == "deterministic-fallback"
        assert "Rahul is your son" in fb["narration"]

        # Revoking ai_storytelling consent blocks narration (403)
        revoke = custom_client.put(
            f"/api/v1/patients/{patient_id}/consents/ai_storytelling",
            headers=headers,
            json={"status": "revoked"},
        )
        assert revoke.status_code == 200
        blocked = custom_client.post(
            f"/api/v1/patients/{patient_id}/memories/{memory_id}/narrate",
            headers=headers,
        )
        assert blocked.status_code == 403
