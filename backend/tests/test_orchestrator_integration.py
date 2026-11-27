"""Phase 09 — Integration tests for the Unified AI Orchestration layer.

Covers:
- Orchestrator status endpoint (GET /patients/{id}/orchestrator/status)
- Orchestrator invoke endpoint (POST /patients/{id}/orchestrator/invoke)
- Consent gating: feature blocked when required consent is missing
- Consent gating: feature authorized when required consent is present
- Known-person workflow: authorize → face recognition consent present
- Unknown-person workflow: no consent → 403 from orchestrator
- Environmental awareness: object recognition consent gating
- Memory conversation: memory + AI storytelling consent gating
- Memory Lane: memory storage consent gating
- Familiar voice: voice playback + caregiver sharing consent gating
- Caregiver contribution: memory storage + caregiver sharing consent gating
- Daily companion: memory storage consent gating
- GroundingValidator unit tests (8 cases)
"""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.repositories.init_db import init_database
from app.services.grounding_validator import (
    INSUFFICIENT_EVIDENCE_MESSAGE,
    GroundingValidator,
)

# ---------------------------------------------------------------------------
# Test helpers (mirror test_contributions.py pattern)
# ---------------------------------------------------------------------------


def _make_settings(tmp_path: Path, name: str = "integration.db") -> Settings:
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


def _register(
    client: TestClient,
    *,
    email: str,
    role: str = "caregiver",
    full_name: str = "Test User",
) -> dict[str, str]:
    r = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "Password123!",
            "full_name": full_name,
            "role": role,
        },
    )
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['tokens']['access_token']}"}


def _create_patient(
    client: TestClient,
    headers: dict[str, str],
    *,
    name: str = "Elder Patient",
) -> str:
    r = client.post(
        "/api/v1/patients",
        headers=headers,
        json={"display_name": name, "preferred_name": name.split()[0]},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _grant_consent(
    client: TestClient,
    headers: dict[str, str],
    *,
    patient_id: str,
    scope: str,
) -> None:
    r = client.put(
        f"/api/v1/patients/{patient_id}/consents/{scope}",
        headers=headers,
        json={"status": "granted"},
    )
    assert r.status_code in (200, 201), r.text


def _revoke_consent(
    client: TestClient,
    headers: dict[str, str],
    *,
    patient_id: str,
    scope: str,
) -> None:
    r = client.put(
        f"/api/v1/patients/{patient_id}/consents/{scope}",
        headers=headers,
        json={"status": "revoked"},
    )
    assert r.status_code in (200, 201), r.text


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def setup(tmp_path: Path):
    """Create a fresh app, caregiver, and patient for each test."""
    settings = _make_settings(tmp_path)
    app = create_app(settings=settings)
    init_database(app.state.db_engine, app.state.session_factory)
    with TestClient(app, raise_server_exceptions=True) as client:
        headers = _register(client, email="caregiver@test.com")
        patient_id = _create_patient(client, headers)

        yield client, headers, patient_id


# ---------------------------------------------------------------------------
# Orchestrator — status endpoint
# ---------------------------------------------------------------------------


class TestOrchestratorStatus:
    def test_status_returns_all_features(self, setup):
        client, headers, patient_id = setup
        r = client.get(
            f"/api/v1/patients/{patient_id}/orchestrator/status",
            headers=headers,
        )
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["patient_id"] == patient_id
        assert "consents" in data
        assert "feature_availability" in data

    def test_status_features_all_unavailable_with_no_consents(self, setup):
        client, headers, patient_id = setup
        for scope in (
            "memory_storage",
            "semantic_indexing",
            "media_storage",
            "caregiver_sharing",
            "ai_storytelling",
            "voice_playback",
            "face_recognition",
            "object_recognition",
        ):
            _revoke_consent(client, headers, patient_id=patient_id, scope=scope)
        r = client.get(
            f"/api/v1/patients/{patient_id}/orchestrator/status",
            headers=headers,
        )
        assert r.status_code == 200
        availability = r.json()["feature_availability"]
        assert all(not v for v in availability.values()), (
            "Expected all features unavailable when all consents are revoked"
        )

    def test_status_memory_lane_available_after_consent(self, setup):
        client, headers, patient_id = setup
        _grant_consent(client, headers, patient_id=patient_id, scope="memory_storage")
        r = client.get(
            f"/api/v1/patients/{patient_id}/orchestrator/status",
            headers=headers,
        )
        assert r.status_code == 200
        assert r.json()["feature_availability"]["memory_lane"] is True

    def test_status_requires_auth(self, setup):
        client, _headers, patient_id = setup
        r = client.get(
            f"/api/v1/patients/{patient_id}/orchestrator/status",
        )
        assert r.status_code == 401

    def test_status_isolated_across_patients(self, setup):
        """Caregiver cannot view another caregiver's patient status."""
        client, headers, patient_id = setup
        other_headers = _register(client, email="other@test.com")
        # other caregiver has no access to first patient
        r = client.get(
            f"/api/v1/patients/{patient_id}/orchestrator/status",
            headers=other_headers,
        )
        assert r.status_code == 403


# ---------------------------------------------------------------------------
# Orchestrator — invoke endpoint
# ---------------------------------------------------------------------------


class TestOrchestratorInvoke:
    """Test the POST /patients/{id}/orchestrator/invoke endpoint."""

    # --- Memory Lane (requires: memory_storage) ---

    def test_memory_lane_denied_without_consent(self, setup):
        client, headers, patient_id = setup
        _revoke_consent(client, headers, patient_id=patient_id, scope="memory_storage")
        r = client.post(
            f"/api/v1/patients/{patient_id}/orchestrator/invoke",
            headers=headers,
            json={"feature": "memory_lane", "source": "web"},
        )
        assert r.status_code == 403

    def test_memory_lane_authorized_with_consent(self, setup):
        client, headers, patient_id = setup
        _grant_consent(client, headers, patient_id=patient_id, scope="memory_storage")
        r = client.post(
            f"/api/v1/patients/{patient_id}/orchestrator/invoke",
            headers=headers,
            json={"feature": "memory_lane", "source": "web"},
        )
        assert r.status_code == 200
        data = r.json()
        assert data["authorized"] is True
        assert data["feature"] == "memory_lane"
        assert isinstance(data["request_id"], str)
        assert "memory_storage" in data["consents_granted"]

    # --- Known-person / Face recognition (requires: face_recognition, caregiver_sharing) ---

    def test_face_recognition_denied_without_consent(self, setup):
        client, headers, patient_id = setup
        r = client.post(
            f"/api/v1/patients/{patient_id}/orchestrator/invoke",
            headers=headers,
            json={"feature": "face_recognition", "source": "web"},
        )
        assert r.status_code == 403
        body = r.json()
        assert "face_recognition" in body["error"]["details"]["missing_consents"]

    def test_face_recognition_authorized_with_both_consents(self, setup):
        client, headers, patient_id = setup
        _grant_consent(
            client, headers, patient_id=patient_id, scope="face_recognition"
        )
        _grant_consent(
            client, headers, patient_id=patient_id, scope="caregiver_sharing"
        )
        r = client.post(
            f"/api/v1/patients/{patient_id}/orchestrator/invoke",
            headers=headers,
            json={"feature": "face_recognition", "source": "web"},
        )
        assert r.status_code == 200
        data = r.json()
        assert data["authorized"] is True
        assert "face_recognition" in data["consents_granted"]

    # --- Unknown-person (no consent → 403) ---

    def test_unknown_person_no_match_no_consent_403(self, setup):
        """Face recognition without consent returns 403 (unknown person gate)."""
        client, headers, patient_id = setup
        r = client.post(
            f"/api/v1/patients/{patient_id}/orchestrator/invoke",
            headers=headers,
            json={"feature": "face_recognition", "source": "web"},
        )
        assert r.status_code == 403

    # --- Environmental awareness (requires: object_recognition) ---

    def test_awareness_denied_without_consent(self, setup):
        client, headers, patient_id = setup
        r = client.post(
            f"/api/v1/patients/{patient_id}/orchestrator/invoke",
            headers=headers,
            json={"feature": "environmental_awareness", "source": "web"},
        )
        assert r.status_code == 403

    def test_awareness_authorized_with_consent(self, setup):
        client, headers, patient_id = setup
        _grant_consent(
            client, headers, patient_id=patient_id, scope="object_recognition"
        )
        r = client.post(
            f"/api/v1/patients/{patient_id}/orchestrator/invoke",
            headers=headers,
            json={"feature": "environmental_awareness", "source": "web"},
        )
        assert r.status_code == 200
        assert r.json()["authorized"] is True

    # --- Memory conversation (requires: memory_storage, ai_storytelling) ---

    def test_conversation_denied_partial_consent(self, setup):
        """Only memory_storage granted — ai_storytelling revoked → 403."""
        client, headers, patient_id = setup
        _grant_consent(client, headers, patient_id=patient_id, scope="memory_storage")
        _revoke_consent(client, headers, patient_id=patient_id, scope="ai_storytelling")
        r = client.post(
            f"/api/v1/patients/{patient_id}/orchestrator/invoke",
            headers=headers,
            json={"feature": "memory_conversation", "source": "web"},
        )
        assert r.status_code == 403
        body = r.json()
        assert "ai_storytelling" in body["error"]["details"]["missing_consents"]

    def test_conversation_authorized_with_full_consent(self, setup):
        client, headers, patient_id = setup
        _grant_consent(client, headers, patient_id=patient_id, scope="memory_storage")
        _grant_consent(
            client, headers, patient_id=patient_id, scope="ai_storytelling"
        )
        r = client.post(
            f"/api/v1/patients/{patient_id}/orchestrator/invoke",
            headers=headers,
            json={"feature": "memory_conversation", "source": "voice"},
        )
        assert r.status_code == 200
        assert r.json()["authorized"] is True

    # --- Daily companion (requires: memory_storage) ---

    def test_daily_companion_authorized(self, setup):
        client, headers, patient_id = setup
        _grant_consent(client, headers, patient_id=patient_id, scope="memory_storage")
        r = client.post(
            f"/api/v1/patients/{patient_id}/orchestrator/invoke",
            headers=headers,
            json={"feature": "daily_companion", "source": "web"},
        )
        assert r.status_code == 200

    # --- Caregiver contribution (requires: memory_storage, caregiver_sharing) ---

    def test_caregiver_contribution_authorized(self, setup):
        client, headers, patient_id = setup
        _grant_consent(client, headers, patient_id=patient_id, scope="memory_storage")
        _grant_consent(
            client, headers, patient_id=patient_id, scope="caregiver_sharing"
        )
        r = client.post(
            f"/api/v1/patients/{patient_id}/orchestrator/invoke",
            headers=headers,
            json={"feature": "caregiver_contribution", "source": "web"},
        )
        assert r.status_code == 200

    # --- Familiar voice (requires: voice_playback, caregiver_sharing) ---

    def test_familiar_voice_authorized(self, setup):
        client, headers, patient_id = setup
        _grant_consent(
            client, headers, patient_id=patient_id, scope="voice_playback"
        )
        _grant_consent(
            client, headers, patient_id=patient_id, scope="caregiver_sharing"
        )
        r = client.post(
            f"/api/v1/patients/{patient_id}/orchestrator/invoke",
            headers=headers,
            json={"feature": "familiar_voice", "source": "web"},
        )
        assert r.status_code == 200

    def test_invoke_invalid_feature_name(self, setup):
        """Unrecognised feature name must return 422."""
        client, headers, patient_id = setup
        r = client.post(
            f"/api/v1/patients/{patient_id}/orchestrator/invoke",
            headers=headers,
            json={"feature": "not_a_real_feature", "source": "web"},
        )
        assert r.status_code == 422

    def test_invoke_requires_auth(self, setup):
        client, _headers, patient_id = setup
        r = client.post(
            f"/api/v1/patients/{patient_id}/orchestrator/invoke",
            json={"feature": "memory_lane", "source": "web"},
        )
        assert r.status_code == 401


# ---------------------------------------------------------------------------
# GroundingValidator unit tests
# ---------------------------------------------------------------------------


class TestGroundingValidator:
    """Unit tests for the shared GroundingValidator.

    These run without a database or HTTP client.
    """

    def setup_method(self):
        self.validator = GroundingValidator()
        self.fake_id = UUID("00000000-0000-0000-0000-000000000001")
        self.patient_id = UUID("00000000-0000-0000-0000-000000000002")

    # --- is_grounded ---

    def test_no_sources_returns_false(self):
        assert (
            self.validator.is_grounded(
                answer="Rahul visited Mysore in 2018.",
                source_memory_ids=[],
                patient_id=self.patient_id,
            )
            is False
        )

    def test_insufficient_evidence_message_always_true(self):
        """Explicitly admitting insufficient evidence is a valid grounded response."""
        assert (
            self.validator.is_grounded(
                answer=INSUFFICIENT_EVIDENCE_MESSAGE,
                source_memory_ids=[],
                patient_id=self.patient_id,
            )
            is True
        )

    def test_hallucination_signal_returns_false(self):
        assert (
            self.validator.is_grounded(
                answer="I believe you visited Mysore with your son.",
                source_memory_ids=[self.fake_id],
                patient_id=self.patient_id,
            )
            is False
        )

    def test_medical_content_returns_false(self):
        assert (
            self.validator.is_grounded(
                answer="You have a diagnosis of hypertension.",
                source_memory_ids=[self.fake_id],
                patient_id=self.patient_id,
            )
            is False
        )

    def test_valid_grounded_answer_returns_true(self):
        assert (
            self.validator.is_grounded(
                answer="Rahul is your son. You visited Mysore with him in 2018.",
                source_memory_ids=[self.fake_id],
                patient_id=self.patient_id,
            )
            is True
        )

    def test_case_insensitive_hallucination_check(self):
        assert (
            self.validator.is_grounded(
                answer="I THINK this was a great trip.",
                source_memory_ids=[self.fake_id],
                patient_id=self.patient_id,
            )
            is False
        )

    # --- contains_medical_content ---

    def test_contains_medical_content_true(self):
        assert (
            self.validator.contains_medical_content("Your prescri ption is ready.")
            is True
        )

    def test_contains_medical_content_false(self):
        assert (
            self.validator.contains_medical_content("You enjoyed a sunny afternoon.")
            is False
        )

    # --- validate_workflow_response ---

    def test_validate_workflow_response_structure(self):
        report = self.validator.validate_workflow_response(
            answer="Rahul is your son.",
            source_memory_ids=[self.fake_id],
            patient_id=self.patient_id,
            feature="memory_conversation",
        )
        assert report["grounded"] is True
        assert report["source_count"] == 1
        assert report["has_medical_content"] is False
        assert report["is_insufficient_evidence"] is False
        assert report["feature"] == "memory_conversation"

    def test_validate_workflow_response_ungrounded(self):
        report = self.validator.validate_workflow_response(
            answer="Probably your son visited.",
            source_memory_ids=[self.fake_id],
            patient_id=self.patient_id,
            feature="memory_lane",
        )
        assert report["grounded"] is False
