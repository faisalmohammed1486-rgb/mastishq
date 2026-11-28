"""Tests for email/password auth, Google OAuth, cookie sessions, rate limiting, and roles."""

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.security import hash_password, verify_password
from app.main import create_app
from app.repositories.init_db import init_database
from app.services.google_verifier import GoogleClaims


class _FakeGoogleVerifier:
    """Deterministic server-side Google token verifier test double."""

    def __init__(self) -> None:
        self.tokens: dict[str, GoogleClaims] = {}

    def verify(self, token: str) -> GoogleClaims:
        if token not in self.tokens:
            from fastapi import status

            from app.core.exceptions import AppError

            raise AppError(
                message="Google sign-in could not be verified or has expired. Please try again.",
                code="invalid_google_token",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )
        claims = self.tokens[token]
        if not claims.email_verified:
            from fastapi import status

            from app.core.exceptions import AppError

            raise AppError(
                message="Your Google email address is not verified.",
                code="google_email_unverified",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        return claims


def test_password_hashing_and_verification() -> None:
    hashed = hash_password("MyCalmPassword99!")
    assert hashed != "MyCalmPassword99!"
    assert verify_password("MyCalmPassword99!", hashed) is True
    assert verify_password("WrongPassword", hashed) is False
    assert verify_password("Anything", None) is False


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

    # Duplicate email fails clearly with 409
    dup_resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": "MEERA@example.com",
            "password": "Password123!",
            "full_name": "Meera Clone",
            "role": "caregiver",
        },
    )
    assert dup_resp.status_code == 409
    assert dup_resp.json()["error"]["code"] == "email_already_registered"

    # Current user endpoint
    me_resp = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["full_name"] == "Meera Sharma"

    # Wrong password returns clear 401
    wrong_pw = client.post(
        "/api/v1/auth/login",
        json={"email": "meera@example.com", "password": "NotThePassword"},
    )
    assert wrong_pw.status_code == 401
    assert wrong_pw.json()["error"]["code"] == "invalid_credentials"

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


def test_weak_password_validation_never_echoes_secret(client: TestClient) -> None:
    secret_input = "short1"
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": "weak@example.com",
            "password": secret_input,
            "full_name": "Weak Test",
            "role": "patient",
        },
    )
    assert resp.status_code == 422
    assert secret_input not in resp.text
    assert "at least 8 characters" in resp.json()["error"]["message"]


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


def test_google_signin_onboarding_existing_and_email_linking(tmp_path) -> None:
    db_file = tmp_path / "google_auth.db"
    verifier = _FakeGoogleVerifier()
    verifier.tokens["new-google-patient"] = GoogleClaims(
        sub="google-sub-100",
        email="ravi.patient@gmail.com",
        email_verified=True,
        full_name="Ravi Kumar",
    )
    verifier.tokens["existing-email-caregiver"] = GoogleClaims(
        sub="google-sub-200",
        email="anita@example.com",
        email_verified=True,
        full_name="Anita Rao",
    )
    verifier.tokens["unverified-google"] = GoogleClaims(
        sub="google-sub-300",
        email="unverified@gmail.com",
        email_verified=False,
        full_name="Unverified",
    )

    settings = Settings(
        app_env="test",
        database_url=f"sqlite+pysqlite:///{db_file}",
        qdrant_url=":memory:",
        local_storage_path=str(tmp_path / "storage"),
        jwt_secret_key="test-secret-key-at-least-thirty-two-bytes-long",
        google_client_id="test-google-client-id.apps.googleusercontent.com",
    )
    app = create_app(settings=settings, google_verifier=verifier)
    init_database(app.state.db_engine, app.state.session_factory)

    with TestClient(app) as c:
        # 1. Unverified email rejected
        unverified = c.post("/api/v1/auth/google", json={"id_token": "unverified-google"})
        assert unverified.status_code == 403

        # 2. First-time Google sign-in prompts for Caregiver/Patient role
        first_step = c.post("/api/v1/auth/google", json={"id_token": "new-google-patient"})
        assert first_step.status_code == 200
        body = first_step.json()
        assert body["status"] == "role_required"
        assert body["google_profile"]["email"] == "ravi.patient@gmail.com"
        setup_token = body["setup_token"]

        # Complete onboarding as patient
        complete = c.post(
            "/api/v1/auth/google/complete",
            json={"setup_token": setup_token, "role": "patient"},
        )
        assert complete.status_code == 201
        created_user = complete.json()["user"]
        assert created_user["role"] == "patient"
        assert created_user["auth_provider"] == "google"

        # Patient profile was seeded automatically
        patient_access = complete.json()["tokens"]["access_token"]
        patients = c.get("/api/v1/patients", headers={"Authorization": f"Bearer {patient_access}"})
        assert patients.status_code == 200
        assert len(patients.json()) == 1

        # Password login against Google-only account returns helpful message
        pw_attempt = c.post(
            "/api/v1/auth/login",
            json={"email": "ravi.patient@gmail.com", "password": "SomePassword1!"},
        )
        assert pw_attempt.status_code == 401
        assert pw_attempt.json()["error"]["code"] == "google_account_requires_oauth"

        # 3. Subsequent Google sign-in skips role prompt and returns authenticated
        returning = c.post("/api/v1/auth/google", json={"id_token": "new-google-patient"})
        assert returning.status_code == 200
        assert returning.json()["status"] == "authenticated"
        assert returning.json()["user"]["id"] == created_user["id"]

        # 4. Pre-existing email account links to Google instead of creating a second user
        reg = c.post(
            "/api/v1/auth/register",
            json={
                "email": "anita@example.com",
                "password": "Password123!",
                "full_name": "Anita Rao",
                "role": "caregiver",
                "relationship_title": "Daughter",
            },
        )
        assert reg.status_code == 201
        original_id = reg.json()["user"]["id"]

        linked = c.post("/api/v1/auth/google", json={"id_token": "existing-email-caregiver"})
        assert linked.status_code == 200
        linked_data = linked.json()
        assert linked_data["status"] == "authenticated"
        assert linked_data["user"]["id"] == original_id
        assert linked_data["user"]["auth_provider"] == "local,google"


def test_cookie_auth_and_rate_limiting_and_https_enforcement(tmp_path) -> None:
    db_file = tmp_path / "cookie_rl.db"
    settings = Settings(
        app_env="production",
        database_url=f"sqlite+pysqlite:///{db_file}",
        qdrant_url=":memory:",
        local_storage_path=str(tmp_path / "storage"),
        jwt_secret_key="test-secret-key-at-least-thirty-two-bytes-long",
        use_cookie_auth=True,
        enforce_https=True,
        auth_rate_limit_enabled=True,
        auth_rate_limit_max_attempts=3,
        auth_rate_limit_window_seconds=60,
    )
    app = create_app(settings=settings)
    init_database(app.state.db_engine, app.state.session_factory)

    https_headers = {"X-Forwarded-Proto": "https"}
    with TestClient(app, base_url="https://app.example.com") as c:
        # Plain HTTP request rejected when enforce_https=True in production
        plain_http = TestClient(app, base_url="http://app.example.com")
        blocked = plain_http.post(
            "/api/v1/auth/login",
            json={"email": "x@example.com", "password": "Password123!"},
        )
        assert blocked.status_code == 403
        assert blocked.json()["error"]["code"] == "https_required"

        # Register via HTTPS sets HttpOnly cookies
        reg = c.post(
            "/api/v1/auth/register",
            headers=https_headers,
            json={
                "email": "cookie@example.com",
                "password": "Password123!",
                "full_name": "Cookie User",
                "role": "caregiver",
            },
        )
        assert reg.status_code == 201
        set_cookies = reg.headers.get_list("set-cookie")
        cookie_header_blob = "\n".join(set_cookies)
        assert "masthishq_access=" in cookie_header_blob
        assert "masthishq_refresh=" in cookie_header_blob
        assert "HttpOnly" in cookie_header_blob
        assert "Secure" in cookie_header_blob

        # /auth/me authenticates via cookie alone (no Authorization header)
        me = c.get("/api/v1/auth/me", headers=https_headers)
        assert me.status_code == 200
        assert me.json()["email"] == "cookie@example.com"

        # /auth/refresh works using cookied refresh token
        refreshed = c.post("/api/v1/auth/refresh", headers=https_headers)
        assert refreshed.status_code == 200

        # /auth/logout clears cookies
        logged_out = c.post("/api/v1/auth/logout", headers=https_headers)
        assert logged_out.status_code == 204
        assert c.get("/api/v1/auth/me", headers=https_headers).status_code == 401

        # Login rate limit trips on 4th attempt within window
        for _ in range(3):
            r = c.post(
                "/api/v1/auth/login",
                headers=https_headers,
                json={"email": "cookie@example.com", "password": "WrongPassword!"},
            )
            assert r.status_code == 401

        rate_limited = c.post(
            "/api/v1/auth/login",
            headers=https_headers,
            json={"email": "cookie@example.com", "password": "WrongPassword!"},
        )
        assert rate_limited.status_code == 429
        assert rate_limited.json()["error"]["code"] == "rate_limit_exceeded"
        assert "Retry-After" in rate_limited.headers
