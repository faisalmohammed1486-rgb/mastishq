"""Tests for memory CRUD, image uploads, verification, and unified retrieval."""

from fastapi.testclient import TestClient


def _register_and_create_patient(
    client: TestClient,
    email: str,
    patient_name: str,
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

    patient_resp = client.post(
        "/api/v1/patients",
        headers={"Authorization": f"Bearer {token}"},
        json={"display_name": patient_name, "preferred_name": "Dad"},
    )
    assert patient_resp.status_code == 201
    return token, patient_resp.json()["id"]


def test_memory_crud_image_upload_and_unified_search(client: TestClient) -> None:
    token, patient_id = _register_and_create_patient(
        client, "caregiver.crud@example.com", "Suresh Patel"
    )
    headers = {"Authorization": f"Bearer {token}"}

    # Create memory
    create_resp = client.post(
        f"/api/v1/patients/{patient_id}/memories",
        headers=headers,
        json={
            "title": "Summer Train Trip to Shimla",
            "description": "Took the toy train through pine hills with Meera and drank hot chai.",
            "category_slug": "travel",
            "event_date": "1998-06-15",
            "related_people_names": ["Meera", "Uncle Mohan"],
        },
    )
    assert create_resp.status_code == 201
    memory = create_resp.json()
    memory_id = memory["id"]
    assert memory["category"]["slug"] == "travel"
    assert memory["verification_status"] == "verified"
    assert memory["sync_status"] == "synced"

    # Upload PNG image attachment and retrieve with auth
    png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRfake-png-content"
    upload_resp = client.post(
        f"/api/v1/patients/{patient_id}/memories/{memory_id}/images",
        headers=headers,
        files={"file": ("shimla.png", png_bytes, "image/png")},
        data={"caption": "Shimla station"},
    )
    assert upload_resp.status_code == 201
    image_id = upload_resp.json()["id"]

    download_resp = client.get(
        f"/api/v1/patients/{patient_id}/memories/{memory_id}/images/{image_id}",
        headers=headers,
    )
    assert download_resp.status_code == 200
    assert download_resp.content == png_bytes

    # Update memory
    patch_resp = client.patch(
        f"/api/v1/patients/{patient_id}/memories/{memory_id}",
        headers=headers,
        json={"title": "Toy Train Journey to Shimla"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["title"] == "Toy Train Journey to Shimla"

    # Semantic search
    semantic_resp = client.get(
        f"/api/v1/patients/{patient_id}/memories/search",
        headers=headers,
        params={"q": "pine hills train", "mode": "semantic"},
    )
    assert semantic_resp.status_code == 200
    sem_payload = semantic_resp.json()
    assert sem_payload["total"] == 1
    assert sem_payload["results"][0]["source_id"] == memory_id

    # Person, category, and date range filtering
    filtered_resp = client.get(
        f"/api/v1/patients/{patient_id}/memories/search",
        headers=headers,
        params={
            "mode": "keyword",
            "category": "travel",
            "person": "Meera",
            "date_from": "1998-01-01",
            "date_to": "1998-12-31",
        },
    )
    assert filtered_resp.status_code == 200
    assert filtered_resp.json()["total"] == 1

    # Delete memory
    del_resp = client.delete(
        f"/api/v1/patients/{patient_id}/memories/{memory_id}",
        headers=headers,
    )
    assert del_resp.status_code == 204

    after_del = client.get(
        f"/api/v1/patients/{patient_id}/memories/search",
        headers=headers,
        params={"q": "Shimla", "mode": "hybrid"},
    )
    assert after_del.status_code == 200
    assert after_del.json()["total"] == 0
