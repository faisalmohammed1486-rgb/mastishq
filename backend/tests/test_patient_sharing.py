"""Tests for permanent patient codes and approval-based caregiver access."""

from fastapi.testclient import TestClient


def _register(client: TestClient, email: str, role: str = "caregiver") -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "Password123!",
            "full_name": email.split("@", 1)[0].title(),
            "role": role,
        },
    )
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['tokens']['access_token']}"}


def _create_patient(client: TestClient, headers: dict[str, str]) -> str:
    response = client.post(
        "/api/v1/patients",
        headers=headers,
        json={"display_name": "Asha Rao"},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_permanent_code_requires_approval_before_contributor_access(client: TestClient) -> None:
    primary = _register(client, "primary-share@example.com")
    contributor = _register(client, "contributor-share@example.com")
    patient_id = _create_patient(client, primary)

    sharing_url = f"/api/v1/patients/{patient_id}/sharing"
    first_code_response = client.get(sharing_url, headers=primary)
    assert first_code_response.status_code == 200, first_code_response.text
    code = first_code_response.json()["share_code"]
    assert code.startswith("MSH-")
    assert len(code.replace("-", "")) == 19
    assert client.get(sharing_url, headers=primary).json()["share_code"] == code

    request_response = client.post(
        "/api/v1/patients/access-requests",
        headers=contributor,
        json={
            "share_code": code.lower().replace("-", ""),
            "relationship_label": "Daughter",
        },
    )
    assert request_response.status_code == 201, request_response.text
    request_body = request_response.json()
    assert request_body["status"] == "pending"
    assert request_body["patient_id"] == patient_id

    # Knowing a code creates a request, but grants no access before approval.
    assert client.get("/api/v1/patients", headers=contributor).json() == []
    duplicate = client.post(
        "/api/v1/patients/access-requests",
        headers=contributor,
        json={"share_code": code, "relationship_label": "Daughter"},
    )
    assert duplicate.status_code == 201
    assert duplicate.json()["id"] == request_body["id"]

    denied_review = client.post(
        f"/api/v1/patients/{patient_id}/access-requests/{request_body['id']}/review",
        headers=contributor,
        json={"decision": "approved"},
    )
    assert denied_review.status_code == 403

    approved = client.post(
        f"/api/v1/patients/{patient_id}/access-requests/{request_body['id']}/review",
        headers=primary,
        json={"decision": "approved"},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    visible_patients = client.get("/api/v1/patients", headers=contributor).json()
    assert [patient["id"] for patient in visible_patients] == [patient_id]

    # A linked contributor can add a memory, which stays in the review queue.
    contribution = client.post(
        f"/api/v1/patients/{patient_id}/contributions",
        headers=contributor,
        json={
            "title": "Family picnic",
            "description": "We had a picnic together by the lake.",
            "category_slug": "family",
            "related_people_names": [],
            "submit_immediately": True,
        },
    )
    assert contribution.status_code == 201, contribution.text
    assert contribution.json()["workflow_stage"] == "submitted"
    dashboard = client.get(
        f"/api/v1/patients/{patient_id}/contributions/dashboard",
        headers=primary,
    )
    assert dashboard.status_code == 200, dashboard.text
    assert [item["id"] for item in dashboard.json()["pending_submissions"]] == [
        contribution.json()["id"]
    ]


def test_invalid_code_and_patient_role_cannot_request_access(client: TestClient) -> None:
    caregiver = _register(client, "requester-share@example.com")
    patient_user = _register(client, "patient-share@example.com", role="patient")

    invalid_code = client.post(
        "/api/v1/patients/access-requests",
        headers=caregiver,
        json={"share_code": "MSH-INVALID-CODE"},
    )
    assert invalid_code.status_code == 404

    patient_request = client.post(
        "/api/v1/patients/access-requests",
        headers=patient_user,
        json={"share_code": "MSH-INVALID-CODE"},
    )
    assert patient_request.status_code == 403


def test_only_patient_owner_or_primary_can_view_share_code(client: TestClient) -> None:
    primary = _register(client, "primary-profile@example.com")
    contributor = _register(client, "contributor-profile@example.com")
    patient_id = _create_patient(client, primary)

    created = client.post(
        f"/api/v1/patients/{patient_id}/invitations",
        headers=primary,
        json={"invitee_email": "contributor-profile@example.com"},
    )
    assert created.status_code == 201, created.text
    accepted = client.post(
        f"/api/v1/invitations/{created.json()['id']}/accept",
        headers=contributor,
    )
    assert accepted.status_code == 200, accepted.text

    response = client.get(f"/api/v1/patients/{patient_id}/sharing", headers=contributor)
    assert response.status_code == 403


def test_approval_does_not_downgrade_an_existing_relationship(client: TestClient) -> None:
    primary = _register(client, "primary-existing-link@example.com")
    contributor = _register(client, "contributor-existing-link@example.com")
    patient_id = _create_patient(client, primary)
    code = client.get(
        f"/api/v1/patients/{patient_id}/sharing", headers=primary
    ).json()["share_code"]
    access_request = client.post(
        "/api/v1/patients/access-requests",
        headers=contributor,
        json={"share_code": code, "relationship_label": "Daughter"},
    )
    assert access_request.status_code == 201, access_request.text

    assigned = client.post(
        f"/api/v1/patients/{patient_id}/caregivers",
        headers=primary,
        json={
            "caregiver_email": "contributor-existing-link@example.com",
            "relationship_label": "Family Primary",
            "permission_level": "primary",
            "can_manage_memories": True,
            "can_manage_consents": True,
        },
    )
    assert assigned.status_code == 201, assigned.text

    approved = client.post(
        f"/api/v1/patients/{patient_id}/access-requests/{access_request.json()['id']}/review",
        headers=primary,
        json={"decision": "approved"},
    )
    assert approved.status_code == 200, approved.text

    caregivers = client.get(
        f"/api/v1/patients/{patient_id}/caregivers", headers=primary
    ).json()
    relationship = next(
        caregiver for caregiver in caregivers if caregiver["id"] == assigned.json()["id"]
    )
    assert relationship["permission_level"] == "primary"
    assert relationship["can_manage_consents"] is True
