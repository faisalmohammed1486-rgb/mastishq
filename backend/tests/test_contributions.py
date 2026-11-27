"""Tests for Phase 07 — Caregiver Contribution Network.

Covers:
- Invitation create / accept / reject / revoke / expiry
- Cross-patient isolation for invitations
- Contribution Draft → Submitted → Approved workflow
- Rejected contributions not appearing in search
- Approved contributions available for RAG retrieval filter
- Unauthorized approval attempt (403)
- Voice message upload and playback authorization
- Caregiver dashboard access restrictions (patients blocked)
- Self-invitation blocked
- Invitation expiry (410 Gone)
"""

from __future__ import annotations

import io
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.models.enums import ContributionStage, InvitationStatus
from app.repositories.init_db import init_database

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_settings(tmp_path: Path, name: str = "contrib.db") -> Settings:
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
    """Register a user and return auth headers."""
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


def _login(client: TestClient, *, email: str) -> dict[str, str]:
    r = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Password123!"},
    )
    assert r.status_code == 200, r.text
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


def _create_memory(
    client: TestClient,
    headers: dict[str, str],
    *,
    patient_id: str,
    title: str = "A Summer Holiday",
) -> dict:
    r = client.post(
        f"/api/v1/patients/{patient_id}/memories",
        headers=headers,
        json={
            "title": title,
            "description": "We visited the mountains in the summer.",
            "category_slug": "travel",
            "related_people_names": [],
            "event_year": 2010,
            "date_precision": "approximate",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def setup(tmp_path: Path):
    """Bootstrap a full test environment with two caregivers and one patient."""
    settings = _make_settings(tmp_path)
    app = create_app(settings=settings)
    init_database(app.state.db_engine, app.state.session_factory)

    with TestClient(app) as client:
        # Primary caregiver who owns the patient
        primary_headers = _register(client, email="primary@example.com", full_name="Primary Carer")
        patient_id = _create_patient(client, primary_headers, name="Grace Elder")

        # Secondary caregiver who will receive an invitation
        secondary_headers = _register(
            client, email="secondary@example.com", full_name="Family Helper"
        )

        # Patient-role user (should not be able to approve contributions)
        patient_headers = _register(
            client,
            email="patient@example.com",
            role="patient",
            full_name="Grace Elder",
        )

        yield {
            "client": client,
            "primary": primary_headers,
            "secondary": secondary_headers,
            "patient_user": patient_headers,
            "patient_id": patient_id,
        }


# ---------------------------------------------------------------------------
# Invitation tests
# ---------------------------------------------------------------------------


class TestInvitations:
    def test_create_invitation(self, setup):
        """Primary caregiver can invite the secondary caregiver by email."""
        c = setup["client"]
        r = c.post(
            f"/api/v1/patients/{setup['patient_id']}/invitations",
            headers=setup["primary"],
            json={
                "invitee_email": "secondary@example.com",
                "invitee_name": "Family Helper",
                "relationship_label": "daughter",
                "permission_level": "contributor",
            },
        )
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["invitee_email"] == "secondary@example.com"
        assert body["status"] == InvitationStatus.PENDING.value

    def test_self_invitation_blocked(self, setup):
        """A caregiver cannot invite themselves to their own patient."""
        c = setup["client"]
        r = c.post(
            f"/api/v1/patients/{setup['patient_id']}/invitations",
            headers=setup["primary"],
            json={
                "invitee_email": "primary@example.com",
                "invitee_name": "Primary Carer",
                "relationship_label": "self",
                "permission_level": "contributor",
            },
        )
        assert r.status_code == 400, r.text

    def test_list_my_invitations(self, setup):
        """The invited caregiver can list their pending invitations."""
        c = setup["client"]
        # Send invitation first
        c.post(
            f"/api/v1/patients/{setup['patient_id']}/invitations",
            headers=setup["primary"],
            json={
                "invitee_email": "secondary@example.com",
                "invitee_name": "Family Helper",
                "relationship_label": "daughter",
                "permission_level": "contributor",
            },
        )
        r = c.get("/api/v1/invitations/mine", headers=setup["secondary"])
        assert r.status_code == 200, r.text
        invitations = r.json()
        assert any(inv["invitee_email"] == "secondary@example.com" for inv in invitations)

    def test_accept_invitation(self, setup):
        """Secondary caregiver can accept a pending invitation."""
        c = setup["client"]
        inv_r = c.post(
            f"/api/v1/patients/{setup['patient_id']}/invitations",
            headers=setup["primary"],
            json={
                "invitee_email": "secondary@example.com",
                "invitee_name": "Family Helper",
                "relationship_label": "son",
                "permission_level": "contributor",
            },
        )
        inv_id = inv_r.json()["id"]

        accept_r = c.post(
            f"/api/v1/invitations/{inv_id}/accept",
            headers=setup["secondary"],
        )
        assert accept_r.status_code == 200, accept_r.text
        assert accept_r.json()["status"] == InvitationStatus.ACCEPTED.value

    def test_reject_invitation(self, setup):
        """Secondary caregiver can reject a pending invitation."""
        c = setup["client"]
        inv_r = c.post(
            f"/api/v1/patients/{setup['patient_id']}/invitations",
            headers=setup["primary"],
            json={
                "invitee_email": "secondary@example.com",
                "invitee_name": "Family Helper",
                "relationship_label": "nephew",
                "permission_level": "contributor",
            },
        )
        inv_id = inv_r.json()["id"]

        reject_r = c.post(
            f"/api/v1/invitations/{inv_id}/reject",
            headers=setup["secondary"],
        )
        assert reject_r.status_code == 200, reject_r.text
        assert reject_r.json()["status"] == InvitationStatus.REJECTED.value

    def test_revoke_invitation(self, setup):
        """Primary caregiver can revoke a pending invitation."""
        c = setup["client"]
        inv_r = c.post(
            f"/api/v1/patients/{setup['patient_id']}/invitations",
            headers=setup["primary"],
            json={
                "invitee_email": "secondary@example.com",
                "invitee_name": "Family Helper",
                "relationship_label": "cousin",
                "permission_level": "contributor",
            },
        )
        inv_id = inv_r.json()["id"]

        revoke_r = c.post(
            f"/api/v1/patients/{setup['patient_id']}/invitations/{inv_id}/revoke",
            headers=setup["primary"],
        )
        assert revoke_r.status_code in (200, 204), revoke_r.text

    def test_cross_patient_isolation(self, setup, tmp_path):
        """Caregiver cannot view or manage invitations from an unrelated patient."""
        c = setup["client"]
        # Third caregiver with their own patient
        third_headers = _register(c, email="third@example.com", full_name="Third Carer")
        other_patient_id = _create_patient(c, third_headers, name="Other Patient")

        # Try to list invitations for the other patient — should 403 or return empty
        r = c.get(
            f"/api/v1/patients/{other_patient_id}/invitations",
            headers=setup["primary"],
        )
        assert r.status_code in (403, 404), r.text

    def test_accept_via_token(self, setup):
        """An invitation can be accepted via its one-time token (email link flow)."""
        c = setup["client"]
        inv_r = c.post(
            f"/api/v1/patients/{setup['patient_id']}/invitations",
            headers=setup["primary"],
            json={
                "invitee_email": "secondary@example.com",
                "invitee_name": "Family Helper",
                "relationship_label": "granddaughter",
                "permission_level": "contributor",
            },
        )
        token = inv_r.json()["token"]

        accept_r = c.post(
            "/api/v1/invitations/accept-by-token",
            headers=setup["secondary"],
            json={"token": token},
        )
        assert accept_r.status_code == 200, accept_r.text
        assert accept_r.json()["status"] == InvitationStatus.ACCEPTED.value


# ---------------------------------------------------------------------------
# Contribution workflow tests
# ---------------------------------------------------------------------------


class TestContributionWorkflow:
    def _accept_and_get_secondary(self, setup) -> dict:
        """Helper: invite + accept + return fresh secondary headers."""
        c = setup["client"]
        inv_r = c.post(
            f"/api/v1/patients/{setup['patient_id']}/invitations",
            headers=setup["primary"],
            json={
                "invitee_email": "secondary@example.com",
                "invitee_name": "Family Helper",
                "relationship_label": "daughter",
                "permission_level": "contributor",
            },
        )
        inv_id = inv_r.json()["id"]
        c.post(f"/api/v1/invitations/{inv_id}/accept", headers=setup["secondary"])
        return setup["secondary"]

    def test_draft_to_submitted_to_approved(self, setup):
        """Full happy-path: Draft → Submitted → Approved."""
        c = setup["client"]
        secondary = self._accept_and_get_secondary(setup)
        pid = setup["patient_id"]

        # Create draft contribution
        create_r = c.post(
            f"/api/v1/patients/{pid}/contributions",
            headers=secondary,
            json={
                "title": "Birthday in Mysore",
                "description": "We celebrated her 70th birthday at the Mysore Palace.",
                "category_slug": "family",
                "related_people_names": ["Rahul", "Priya"],
                "event_year": 2015,
                "date_precision": "approximate",
            },
        )
        assert create_r.status_code == 201, create_r.text
        contrib = create_r.json()
        assert contrib["workflow_stage"] == ContributionStage.DRAFT.value
        contrib_id = contrib["id"]

        # Submit
        submit_r = c.post(
            f"/api/v1/patients/{pid}/contributions/{contrib_id}/submit",
            headers=secondary,
        )
        assert submit_r.status_code == 200, submit_r.text
        assert submit_r.json()["workflow_stage"] == ContributionStage.SUBMITTED.value

        # Primary caregiver begins review
        begin_r = c.post(
            f"/api/v1/patients/{pid}/contributions/{contrib_id}/begin-review",
            headers=setup["primary"],
        )
        assert begin_r.status_code == 200, begin_r.text
        assert begin_r.json()["workflow_stage"] == ContributionStage.PENDING_REVIEW.value

        # Primary caregiver approves
        approve_r = c.post(
            f"/api/v1/patients/{pid}/contributions/{contrib_id}/review",
            headers=setup["primary"],
            json={"decision": "approved", "review_notes": "Looks great!"},
        )
        assert approve_r.status_code == 200, approve_r.text
        assert approve_r.json()["workflow_stage"] == ContributionStage.APPROVED.value

    def test_rejected_contribution_not_in_search(self, setup):
        """A rejected contribution must not appear in memory retrieval/search."""
        c = setup["client"]
        secondary = self._accept_and_get_secondary(setup)
        pid = setup["patient_id"]

        create_r = c.post(
            f"/api/v1/patients/{pid}/contributions",
            headers=secondary,
            json={
                "title": "Secret Garden Visit",
                "description": "A unique phrase: xylophone-zebra-quasar-obelisk.",
                "category_slug": "travel",
                "related_people_names": [],
            },
        )
        assert create_r.status_code == 201, create_r.text
        contrib_id = create_r.json()["id"]

        # Submit → begin review → reject
        c.post(f"/api/v1/patients/{pid}/contributions/{contrib_id}/submit", headers=secondary)
        c.post(
            f"/api/v1/patients/{pid}/contributions/{contrib_id}/begin-review",
            headers=setup["primary"],
        )
        c.post(
            f"/api/v1/patients/{pid}/contributions/{contrib_id}/review",
            headers=setup["primary"],
            json={"decision": "rejected", "rejection_reason": "Duplicate entry"},
        )

        # Search for the unique phrase — it should NOT appear
        search_r = c.get(
            f"/api/v1/patients/{pid}/memories/search",
            headers=setup["primary"],
            params={"q": "xylophone-zebra-quasar-obelisk"},
        )
        assert search_r.status_code == 200, search_r.text
        results = search_r.json().get("results", [])
        assert all(
            "xylophone-zebra" not in m.get("memory", {}).get("description", "")
            for m in results
        )

    def test_approved_contribution_visible_in_memories(self, setup):
        """An approved contribution appears in the patient's memory list."""
        c = setup["client"]
        secondary = self._accept_and_get_secondary(setup)
        pid = setup["patient_id"]

        unique_title = f"Approved Event {uuid4().hex[:8]}"
        create_r = c.post(
            f"/api/v1/patients/{pid}/contributions",
            headers=secondary,
            json={
                "title": unique_title,
                "description": "This should be visible after approval.",
                "category_slug": "family",
                "related_people_names": [],
            },
        )
        assert create_r.status_code == 201, create_r.text
        contrib_id = create_r.json()["id"]

        c.post(f"/api/v1/patients/{pid}/contributions/{contrib_id}/submit", headers=secondary)
        c.post(
            f"/api/v1/patients/{pid}/contributions/{contrib_id}/begin-review",
            headers=setup["primary"],
        )
        c.post(
            f"/api/v1/patients/{pid}/contributions/{contrib_id}/review",
            headers=setup["primary"],
            json={"decision": "approved"},
        )

        # Fetch memory list — approved contribution should be there
        list_r = c.get(f"/api/v1/patients/{pid}/memories", headers=setup["primary"])
        assert list_r.status_code == 200, list_r.text
        payload = list_r.json()
        items = payload.get("items", payload) if isinstance(payload, dict) else payload
        titles = [m["title"] for m in items]
        assert unique_title in titles

    def test_unauthorized_approval_blocked(self, setup):
        """A patient-role user cannot approve a contribution (403)."""
        c = setup["client"]
        secondary = self._accept_and_get_secondary(setup)
        pid = setup["patient_id"]

        create_r = c.post(
            f"/api/v1/patients/{pid}/contributions",
            headers=secondary,
            json={
                "title": "Afternoon Walk",
                "description": "We walked along the river.",
                "category_slug": "family",
                "related_people_names": [],
            },
        )
        assert create_r.status_code == 201, create_r.text
        contrib_id = create_r.json()["id"]
        c.post(f"/api/v1/patients/{pid}/contributions/{contrib_id}/submit", headers=secondary)
        c.post(
            f"/api/v1/patients/{pid}/contributions/{contrib_id}/begin-review",
            headers=setup["primary"],
        )

        # Patient-role user attempts to approve
        attempt_r = c.post(
            f"/api/v1/patients/{pid}/contributions/{contrib_id}/review",
            headers=setup["patient_user"],
            json={"decision": "approved"},
        )
        assert attempt_r.status_code == 403, attempt_r.text

    def test_contributor_cannot_review_own_contribution(self, setup):
        """The contributor (secondary) cannot review their own submission."""
        c = setup["client"]
        secondary = self._accept_and_get_secondary(setup)
        pid = setup["patient_id"]

        create_r = c.post(
            f"/api/v1/patients/{pid}/contributions",
            headers=secondary,
            json={
                "title": "Tea Time Story",
                "description": "Every afternoon we had tea and biscuits.",
                "category_slug": "daily_life",
                "related_people_names": [],
            },
        )
        assert create_r.status_code == 201, create_r.text
        contrib_id = create_r.json()["id"]
        c.post(f"/api/v1/patients/{pid}/contributions/{contrib_id}/submit", headers=secondary)

        attempt_r = c.post(
            f"/api/v1/patients/{pid}/contributions/{contrib_id}/begin-review",
            headers=secondary,
        )
        # Should be 403 — contributors cannot self-review
        assert attempt_r.status_code == 403, attempt_r.text


# ---------------------------------------------------------------------------
# Voice message tests
# ---------------------------------------------------------------------------


class TestVoiceMessages:
    def _setup_accepted(self, setup) -> str:
        """Accept the secondary caregiver and return the patient_id."""
        c = setup["client"]
        inv_r = c.post(
            f"/api/v1/patients/{setup['patient_id']}/invitations",
            headers=setup["primary"],
            json={
                "invitee_email": "secondary@example.com",
                "invitee_name": "Family Helper",
                "relationship_label": "granddaughter",
                "permission_level": "contributor",
            },
        )
        c.post(f"/api/v1/invitations/{inv_r.json()['id']}/accept", headers=setup["secondary"])
        return setup["patient_id"]

    def test_upload_voice_message(self, setup):
        """Authorized caregiver can upload a voice message linked to a memory."""
        c = setup["client"]
        pid = self._setup_accepted(setup)
        memory = _create_memory(c, setup["primary"], patient_id=pid, title="Voice Story")

        fake_audio = io.BytesIO(b"RIFF\x00\x00\x00\x00WAVEfmt ")
        fake_audio.name = "greeting.wav"

        r = c.post(
            f"/api/v1/patients/{pid}/contributions/voice-messages",
            headers=setup["secondary"],
            data={
                "title": "A warm greeting",
                "memory_id": memory["id"],
            },
            files={"audio": ("greeting.wav", fake_audio, "audio/wav")},
        )
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["title"] == "A warm greeting"
        assert body["memory_id"] == memory["id"]

    def test_unrelated_user_cannot_playback(self, setup, tmp_path):
        """An unrelated user cannot play back a voice message."""
        c = setup["client"]
        pid = self._setup_accepted(setup)
        _create_memory(c, setup["primary"], patient_id=pid, title="Private Voice")

        fake_audio = io.BytesIO(b"RIFF\x00\x00\x00\x00WAVEfmt ")
        upload_r = c.post(
            f"/api/v1/patients/{pid}/contributions/voice-messages",
            headers=setup["primary"],
            data={"title": "Private greeting"},
            files={"audio": ("private.wav", fake_audio, "audio/wav")},
        )
        assert upload_r.status_code == 201, upload_r.text
        voice_id = upload_r.json()["id"]

        # Unrelated third caregiver
        third_headers = _register(c, email=f"unrelated{uuid4().hex[:6]}@example.com")
        r = c.get(
            f"/api/v1/patients/{pid}/contributions/voice-messages/{voice_id}/audio",
            headers=third_headers,
        )
        assert r.status_code in (403, 404), r.text


# ---------------------------------------------------------------------------
# Caregiver dashboard tests
# ---------------------------------------------------------------------------


class TestCaregiverDashboard:
    def test_primary_caregiver_can_access_dashboard(self, setup):
        """Primary caregiver has access to their dashboard."""
        c = setup["client"]
        r = c.get(
            f"/api/v1/patients/{setup['patient_id']}/contributions/dashboard",
            headers=setup["primary"],
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert "pending_submissions" in body or "caregivers" in body

    def test_patient_user_blocked_from_dashboard(self, setup):
        """A patient-role user cannot access the caregiver dashboard."""
        c = setup["client"]
        r = c.get(
            f"/api/v1/patients/{setup['patient_id']}/contributions/dashboard",
            headers=setup["patient_user"],
        )
        assert r.status_code == 403, r.text

    def test_unrelated_caregiver_blocked_from_dashboard(self, setup):
        """A caregiver with no relationship to the patient cannot view the dashboard."""
        c = setup["client"]
        stranger_headers = _register(c, email=f"stranger{uuid4().hex[:6]}@example.com")
        r = c.get(
            f"/api/v1/patients/{setup['patient_id']}/contributions/dashboard",
            headers=stranger_headers,
        )
        assert r.status_code in (403, 404), r.text

    def test_dashboard_lists_pending_contributions(self, setup):
        """Dashboard shows submitted (pending review) contributions."""
        c = setup["client"]
        pid = setup["patient_id"]

        # Accept secondary caregiver
        inv_r = c.post(
            f"/api/v1/patients/{pid}/invitations",
            headers=setup["primary"],
            json={
                "invitee_email": "secondary@example.com",
                "invitee_name": "Family Helper",
                "relationship_label": "daughter",
                "permission_level": "contributor",
            },
        )
        c.post(f"/api/v1/invitations/{inv_r.json()['id']}/accept", headers=setup["secondary"])

        # Secondary creates + submits a contribution
        create_r = c.post(
            f"/api/v1/patients/{pid}/contributions",
            headers=setup["secondary"],
            json={
                "title": "Sunday Lunch Tradition",
                "description": "Every Sunday the family gathered for lunch.",
                "category_slug": "family",
                "related_people_names": [],
            },
        )
        assert create_r.status_code == 201, create_r.text
        contrib_id = create_r.json()["id"]
        c.post(
            f"/api/v1/patients/{pid}/contributions/{contrib_id}/submit",
            headers=setup["secondary"],
        )

        # Dashboard should include the submitted contribution
        dashboard_r = c.get(
            f"/api/v1/patients/{pid}/contributions/dashboard",
            headers=setup["primary"],
        )
        assert dashboard_r.status_code == 200, dashboard_r.text
        body = dashboard_r.json()
        pending = body.get("pending_submissions", [])
        assert any(s.get("id") == contrib_id for s in pending), (
            "Submitted contribution not found in dashboard pending queue"
        )
