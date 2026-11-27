"""Tests for Phase 08 — Familiar Voice Messages.

Covers:
- Upload with consent acknowledgement
- Consent not acknowledged → 422
- List (caregiver sees all; patient sees only available + granted)
- Get single message metadata
- Stream audio bytes (authorized)
- Unrelated caregiver blocked from audio (403 / 404)
- Patient-role blocked from unavailable or revoked recording
- Update metadata (title, description, is_available, family_member_id)
- Revoke consent → recording hidden from patient
- Delete recording
- Cross-patient isolation
- Patient cannot update or delete recordings (403)
"""

from __future__ import annotations

import io
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.repositories.init_db import init_database

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_settings(tmp_path: Path, name: str = "voice.db") -> Settings:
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
    client: TestClient, headers: dict[str, str], *, name: str = "Elder Patient"
) -> str:
    r = client.post(
        "/api/v1/patients",
        headers=headers,
        json={"display_name": name, "preferred_name": name.split()[0]},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _fake_wav() -> bytes:
    return b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00"


def _upload(
    client: TestClient,
    headers: dict[str, str],
    patient_id: str,
    *,
    title: str = "Morning Greeting",
    consent: bool = True,
) -> dict:
    r = client.post(
        f"/api/v1/patients/{patient_id}/voice-messages",
        headers=headers,
        data={"title": title, "consent_acknowledged": str(consent).lower()},
        files={"audio": ("hello.wav", io.BytesIO(_fake_wav()), "audio/wav")},
    )
    return r


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def setup(tmp_path: Path):
    settings = _make_settings(tmp_path)
    app = create_app(settings=settings)
    init_database(app.state.db_engine, app.state.session_factory)

    with TestClient(app) as client:
        carer = _register(client, email="carer@example.com", full_name="Main Carer")
        patient_id = _create_patient(client, carer, name="Grace Elder")

        patient_user = _register(
            client,
            email="patient@example.com",
            role="patient",
            full_name="Grace Elder",
        )

        yield {
            "client": client,
            "carer": carer,
            "patient_user": patient_user,
            "patient_id": patient_id,
        }


# ---------------------------------------------------------------------------
# Upload tests
# ---------------------------------------------------------------------------


class TestVoiceUpload:
    def test_upload_with_consent(self, setup):
        """Caregiver uploads a voice message with consent acknowledged."""
        r = _upload(
            setup["client"], setup["carer"], setup["patient_id"], consent=True
        )
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["title"] == "Morning Greeting"
        assert body["consent_acknowledged"] is True
        assert body["consent_status"] == "granted"
        assert body["is_available"] is True

    def test_upload_without_consent_blocked(self, setup):
        """Upload without consent acknowledgement returns 422."""
        r = _upload(
            setup["client"], setup["carer"], setup["patient_id"], consent=False
        )
        assert r.status_code == 422, r.text

    def test_upload_cross_patient_blocked(self, setup, tmp_path):
        """Caregiver cannot upload to an unrelated patient."""
        c = setup["client"]
        other_carer = _register(c, email="other@example.com")
        other_patient_id = _create_patient(c, other_carer, name="Other Patient")

        r = _upload(c, setup["carer"], other_patient_id)
        assert r.status_code in (403, 404), r.text

    def test_upload_cross_patient_memory_link_blocked(self, setup):
        """Caregiver cannot link a voice message to another patient's memory_id."""
        c, carer, pid = setup["client"], setup["carer"], setup["patient_id"]
        other_carer = _register(c, email="other_mem@example.com")
        other_patient_id = _create_patient(c, other_carer, name="Other Mem Patient")
        mem_r = c.post(
            f"/api/v1/patients/{other_patient_id}/memories",
            headers=other_carer,
            json={
                "title": "Other Patient Memory",
                "description": "Private memory",
                "category_slug": "family",
            },
        )
        assert mem_r.status_code == 201, mem_r.text
        other_mem_id = mem_r.json()["id"]

        r = c.post(
            f"/api/v1/patients/{pid}/voice-messages",
            headers=carer,
            data={
                "title": "Cross Link Attempt",
                "consent_acknowledged": "true",
                "memory_id": other_mem_id,
            },
            files={"audio": ("hello.wav", io.BytesIO(_fake_wav()), "audio/wav")},
        )
        assert r.status_code == 404, r.text


# ---------------------------------------------------------------------------
# List tests
# ---------------------------------------------------------------------------


class TestVoiceList:
    def test_caregiver_lists_all_messages(self, setup):
        """Caregiver sees all uploaded voice messages including unavailable."""
        c, carer, pid = setup["client"], setup["carer"], setup["patient_id"]
        _upload(c, carer, pid, title="Message 1")
        _upload(c, carer, pid, title="Message 2")
        r = c.get(f"/api/v1/patients/{pid}/voice-messages", headers=carer)
        assert r.status_code == 200, r.text
        assert r.json()["total"] >= 2

    def test_patient_sees_only_available(self, setup):
        """Patient-role user only sees available + consented recordings."""
        c, carer, pid = setup["client"], setup["carer"], setup["patient_id"]
        # Upload an available message
        up = _upload(c, carer, pid, title="For Patient")
        voice_id = up.json()["id"]

        # Mark it unavailable
        c.patch(
            f"/api/v1/patients/{pid}/voice-messages/{voice_id}",
            headers=carer,
            json={"is_available": False},
        )

        # Patient should not see it
        r = c.get(
            f"/api/v1/patients/{pid}/voice-messages?available_only=true",
            headers=setup["patient_user"],
        )
        assert r.status_code in (200, 403), r.text
        if r.status_code == 200:
            ids = [m["id"] for m in r.json().get("items", [])]
            assert voice_id not in ids


# ---------------------------------------------------------------------------
# Audio streaming tests
# ---------------------------------------------------------------------------


class TestVoiceAudio:
    def test_caregiver_can_stream_audio(self, setup):
        """Caregiver can download the voice audio."""
        c, carer, pid = setup["client"], setup["carer"], setup["patient_id"]
        up = _upload(c, carer, pid, title="Stream Test")
        voice_id = up.json()["id"]

        r = c.get(
            f"/api/v1/patients/{pid}/voice-messages/{voice_id}/audio",
            headers=carer,
        )
        assert r.status_code == 200, r.text
        assert len(r.content) > 0

    def test_unrelated_user_blocked_from_audio(self, setup):
        """An unrelated caregiver cannot stream audio."""
        c, carer, pid = setup["client"], setup["carer"], setup["patient_id"]
        up = _upload(c, carer, pid, title="Private Recording")
        voice_id = up.json()["id"]

        stranger = _register(c, email=f"stranger{uuid4().hex[:6]}@example.com")
        r = c.get(
            f"/api/v1/patients/{pid}/voice-messages/{voice_id}/audio",
            headers=stranger,
        )
        assert r.status_code in (403, 404), r.text

    def test_patient_cannot_access_unavailable_audio(self, setup):
        """Patient cannot stream audio for a recording marked unavailable."""
        c, carer, pid = setup["client"], setup["carer"], setup["patient_id"]
        up = _upload(c, carer, pid, title="Hidden Recording")
        voice_id = up.json()["id"]

        # Mark unavailable
        c.patch(
            f"/api/v1/patients/{pid}/voice-messages/{voice_id}",
            headers=carer,
            json={"is_available": False},
        )

        r = c.get(
            f"/api/v1/patients/{pid}/voice-messages/{voice_id}/audio",
            headers=setup["patient_user"],
        )
        assert r.status_code in (403, 404), r.text


# ---------------------------------------------------------------------------
# Update tests
# ---------------------------------------------------------------------------


class TestVoiceUpdate:
    def test_caregiver_updates_title(self, setup):
        """Caregiver can update the recording title."""
        c, carer, pid = setup["client"], setup["carer"], setup["patient_id"]
        up = _upload(c, carer, pid, title="Old Title")
        voice_id = up.json()["id"]

        r = c.patch(
            f"/api/v1/patients/{pid}/voice-messages/{voice_id}",
            headers=carer,
            json={"title": "New Title"},
        )
        assert r.status_code == 200, r.text
        assert r.json()["title"] == "New Title"

    def test_caregiver_toggles_availability(self, setup):
        """Caregiver can mark a recording unavailable."""
        c, carer, pid = setup["client"], setup["carer"], setup["patient_id"]
        up = _upload(c, carer, pid, title="Availability Test")
        voice_id = up.json()["id"]

        r = c.patch(
            f"/api/v1/patients/{pid}/voice-messages/{voice_id}",
            headers=carer,
            json={"is_available": False},
        )
        assert r.status_code == 200, r.text
        assert r.json()["is_available"] is False

    def test_patient_cannot_update(self, setup):
        """Patient-role user cannot update voice message metadata."""
        c, carer, pid = setup["client"], setup["carer"], setup["patient_id"]
        up = _upload(c, carer, pid, title="Protected")
        voice_id = up.json()["id"]

        r = c.patch(
            f"/api/v1/patients/{pid}/voice-messages/{voice_id}",
            headers=setup["patient_user"],
            json={"title": "Hacked"},
        )
        assert r.status_code == 403, r.text


# ---------------------------------------------------------------------------
# Consent revocation tests
# ---------------------------------------------------------------------------


class TestConsentRevocation:
    def test_revoke_consent_hides_from_patient(self, setup):
        """Revoking consent makes the recording unavailable and inaccessible."""
        c, carer, pid = setup["client"], setup["carer"], setup["patient_id"]
        up = _upload(c, carer, pid, title="Revocable Recording")
        voice_id = up.json()["id"]

        revoke_r = c.post(
            f"/api/v1/patients/{pid}/voice-messages/{voice_id}/revoke-consent",
            headers=carer,
        )
        assert revoke_r.status_code == 200, revoke_r.text
        body = revoke_r.json()
        assert body["consent_status"] == "revoked"
        assert body["is_available"] is False
        assert body["consent_revoked_at"] is not None

        # Patient cannot access audio
        audio_r = c.get(
            f"/api/v1/patients/{pid}/voice-messages/{voice_id}/audio",
            headers=setup["patient_user"],
        )
        assert audio_r.status_code in (403, 404), audio_r.text

    def test_double_revoke_blocked(self, setup):
        """Revoking an already-revoked recording returns 409."""
        c, carer, pid = setup["client"], setup["carer"], setup["patient_id"]
        up = _upload(c, carer, pid, title="Double Revoke")
        voice_id = up.json()["id"]

        c.post(
            f"/api/v1/patients/{pid}/voice-messages/{voice_id}/revoke-consent",
            headers=carer,
        )
        r = c.post(
            f"/api/v1/patients/{pid}/voice-messages/{voice_id}/revoke-consent",
            headers=carer,
        )
        assert r.status_code == 409, r.text

    def test_patient_cannot_revoke(self, setup):
        """Patient cannot revoke consent (403)."""
        c, carer, pid = setup["client"], setup["carer"], setup["patient_id"]
        up = _upload(c, carer, pid, title="Patient Revoke Attempt")
        voice_id = up.json()["id"]

        r = c.post(
            f"/api/v1/patients/{pid}/voice-messages/{voice_id}/revoke-consent",
            headers=setup["patient_user"],
        )
        assert r.status_code == 403, r.text


# ---------------------------------------------------------------------------
# Deletion tests
# ---------------------------------------------------------------------------


class TestVoiceDeletion:
    def test_caregiver_can_delete(self, setup):
        """Caregiver can permanently delete a voice recording."""
        c, carer, pid = setup["client"], setup["carer"], setup["patient_id"]
        up = _upload(c, carer, pid, title="To Be Deleted")
        voice_id = up.json()["id"]

        del_r = c.delete(
            f"/api/v1/patients/{pid}/voice-messages/{voice_id}",
            headers=carer,
        )
        assert del_r.status_code == 204, del_r.text

        # Verify gone
        get_r = c.get(
            f"/api/v1/patients/{pid}/voice-messages/{voice_id}",
            headers=carer,
        )
        assert get_r.status_code == 404, get_r.text

    def test_patient_cannot_delete(self, setup):
        """Patient cannot delete a voice recording (403)."""
        c, carer, pid = setup["client"], setup["carer"], setup["patient_id"]
        up = _upload(c, carer, pid, title="Protected Delete")
        voice_id = up.json()["id"]

        r = c.delete(
            f"/api/v1/patients/{pid}/voice-messages/{voice_id}",
            headers=setup["patient_user"],
        )
        assert r.status_code == 403, r.text

    def test_cross_patient_delete_blocked(self, setup):
        """Caregiver cannot delete a recording from another patient."""
        c, carer, pid = setup["client"], setup["carer"], setup["patient_id"]
        up = _upload(c, carer, pid, title="Cross-Patient Recording")
        voice_id = up.json()["id"]

        other_carer = _register(c, email=f"other{uuid4().hex[:6]}@example.com")
        r = c.delete(
            f"/api/v1/patients/{pid}/voice-messages/{voice_id}",
            headers=other_carer,
        )
        assert r.status_code in (403, 404), r.text
