"""Tests for strict patient-level data isolation, consent enforcement, and Qdrant sync."""

from fastapi.testclient import TestClient


def _setup_caregiver_and_patient(
    client: TestClient,
    email: str,
    patient_name: str,
) -> tuple[str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "Password123!",
            "full_name": email.split("@")[0],
            "role": "caregiver",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["tokens"]["access_token"]
    patient = client.post(
        "/api/v1/patients",
        headers={"Authorization": f"Bearer {token}"},
        json={"display_name": patient_name},
    )
    assert patient.status_code == 201
    return token, patient.json()["id"]


def test_patient_isolation_prevents_cross_patient_access_and_qdrant_leakage(
    client: TestClient,
) -> None:
    token_a, patient_a = _setup_caregiver_and_patient(
        client, "caregiver.a@example.com", "Patient Alpha"
    )
    token_b, patient_b = _setup_caregiver_and_patient(
        client, "caregiver.b@example.com", "Patient Beta"
    )

    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # Create distinct memories with overlapping words for both patients
    mem_a = client.post(
        f"/api/v1/patients/{patient_a}/memories",
        headers=headers_a,
        json={
            "title": "Alpha Blue Lighthouse Vacation",
            "description": "Private memory for Alpha near the ocean lighthouse.",
            "category_slug": "travel",
            "related_people_names": ["Alpha Sister"],
        },
    )
    assert mem_a.status_code == 201
    mem_a_id = mem_a.json()["id"]

    mem_b = client.post(
        f"/api/v1/patients/{patient_b}/memories",
        headers=headers_b,
        json={
            "title": "Beta Lighthouse Picnic",
            "description": "Private memory for Beta near the ocean lighthouse.",
            "category_slug": "travel",
            "related_people_names": ["Beta Brother"],
        },
    )
    assert mem_b.status_code == 201
    mem_b_id = mem_b.json()["id"]

    # Caregiver A searching Patient A must never see Patient B's memory
    search_a = client.get(
        f"/api/v1/patients/{patient_a}/memories/search",
        headers=headers_a,
        params={"q": "lighthouse", "mode": "semantic"},
    )
    assert search_a.status_code == 200
    ids_a = [item["source_id"] for item in search_a.json()["results"]]
    assert mem_a_id in ids_a
    assert mem_b_id not in ids_a

    # Caregiver B attempting direct read/search on Patient A must be denied (403)
    cross_get = client.get(
        f"/api/v1/patients/{patient_a}/memories/{mem_a_id}",
        headers=headers_b,
    )
    assert cross_get.status_code == 403

    cross_search = client.get(
        f"/api/v1/patients/{patient_a}/memories/search",
        headers=headers_b,
        params={"q": "lighthouse"},
    )
    assert cross_search.status_code == 403


def test_revoking_semantic_consent_removes_qdrant_vectors_and_regrant_resyncs(
    client: TestClient,
) -> None:
    token, patient_id = _setup_caregiver_and_patient(
        client, "consent.owner@example.com", "Patient Consent"
    )
    headers = {"Authorization": f"Bearer {token}"}

    created = client.post(
        f"/api/v1/patients/{patient_id}/memories",
        headers=headers,
        json={
            "title": "College Graduation Ceremony",
            "description": "Receiving honors on stage in 1972.",
            "category_slug": "achievements",
            "related_people_names": ["Professor Nair"],
        },
    )
    assert created.status_code == 201
    assert created.json()["sync_status"] == "synced"

    # Revoke semantic_indexing consent
    revoke_resp = client.put(
        f"/api/v1/patients/{patient_id}/consents/semantic_indexing",
        headers=headers,
        json={"status": "revoked", "notes": "Paused vector indexing by family request"},
    )
    assert revoke_resp.status_code == 200
    assert revoke_resp.json()["status"] == "revoked"

    # Semantic search gracefully degrades to PostgreSQL fallback
    degraded_search = client.get(
        f"/api/v1/patients/{patient_id}/memories/search",
        headers=headers,
        params={"q": "graduation", "mode": "hybrid"},
    )
    assert degraded_search.status_code == 200
    assert degraded_search.json()["degraded_semantic"] is True
    assert degraded_search.json()["total"] == 1

    # Re-grant semantic_indexing consent and verify sync restores Qdrant points
    grant_resp = client.put(
        f"/api/v1/patients/{patient_id}/consents/semantic_indexing",
        headers=headers,
        json={"status": "granted"},
    )
    assert grant_resp.status_code == 200

    restored_search = client.get(
        f"/api/v1/patients/{patient_id}/memories/search",
        headers=headers,
        params={"q": "graduation", "mode": "semantic"},
    )
    assert restored_search.status_code == 200
    assert restored_search.json()["degraded_semantic"] is False
    assert restored_search.json()["total"] == 1
