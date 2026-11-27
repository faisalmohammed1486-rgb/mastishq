"""Tests for registration, login, bcrypt hashing, JWT rotation, logout, and roles."""

from fastapi.testclient import TestClient

from app.core.security import hash_password, verify_password


def test_password_hashing_and_verification() -> None:
    hashed = hash_password("MyCalmPassword99!")
    assert hashed != "MyCalmPassword99!"
    assert verify_password("MyCalmPassword99!", hashed) is True
    assert verify_password("WrongPassword", hashed) is False


def test_register_login_me_refresh_and_logout_flow(client: TestClient) -> None:
    register_resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": "meera@example.com",
            "password": "Password123!",
            "full_name": "Meera Sharma",
            "role": "caregiver",
            "relationship_title": "Daughter",
        },
    )
    assert register_resp.status_code == 201
    reg_data = register_resp.json()
    assert reg_data["user"]["email"] == "meera@example.com"
    assert reg_data["user"]["role"] == "caregiver"
    assert "password_hash" not in reg_data["user"]

    access_token = reg_data["tokens"]["access_token"]
    refresh_token = reg_data["tokens"]["refresh_token"]

    # Current user endpoint
    me_resp = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["full_name"] == "Meera Sharma"

    # Login endpoint
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "meera@example.com", "password": "Password123!"},
    )
    assert login_resp.status_code == 200

    # Refresh token rotation
    refresh_resp = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert refresh_resp.status_code == 200
    rotated_refresh = refresh_resp.json()["refresh_token"]
    assert rotated_refresh != refresh_token

    # Reusing rotated old refresh token must fail
    reuse_resp = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert reuse_resp.status_code == 401

    # Logout revokes active refresh token
    logout_resp = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"refresh_token": rotated_refresh},
    )
    assert logout_resp.status_code == 204

    post_logout_refresh = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": rotated_refresh},
    )
    assert post_logout_refresh.status_code == 401


def test_patient_role_cannot_create_other_patient_profiles(client: TestClient) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "patient.user@example.com",
            "password": "Password123!",
            "full_name": "Arjun Verma",
            "role": "patient",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["tokens"]["access_token"]

    create_resp = client.post(
        "/api/v1/patients",
        headers={"Authorization": f"Bearer {token}"},
        json={"display_name": "Someone Else"},
    )
    assert create_resp.status_code == 403
