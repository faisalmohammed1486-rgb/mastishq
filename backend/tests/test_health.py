"""Tests for Phase 0 health, readiness, and error-contract endpoints."""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.main import create_app


def test_root_endpoint_returns_service_metadata(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    payload = response.json()
    assert payload["service"] == "Masthishq"
    assert payload["version"] == "0.1.0"
    assert payload["health"] == "/api/v1/health"
    assert "X-Request-ID" in response.headers


def test_health_endpoint_returns_ok(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "Masthishq"
    assert payload["environment"] == "test"
    assert payload["phase"] == "phase-0"
    assert payload["face_recognition_demo_mode"] is False
    assert "timestamp" in payload


def test_face_recognition_demo_mode_cannot_be_enabled_outside_development() -> None:
    with pytest.raises(ValidationError, match="only available in development or test"):
        Settings(app_env="production", face_recognition_demo_mode=True)


def test_liveness_endpoint_returns_ok(client: TestClient) -> None:
    response = client.get("/api/v1/health/live")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_readiness_endpoint_degrades_gracefully_without_groq_key(client: TestClient) -> None:
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ready"
    deps = payload["dependencies"]
    assert deps["configuration"]["status"] == "ok"
    assert deps["groq_llm"]["status"] == "not_configured"
    assert deps["database"]["status"] == "configured"


def test_readiness_reports_groq_configured_when_key_present() -> None:
    settings = Settings(app_env="test", groq_api_key="test-placeholder-value", log_level="WARNING")
    app = create_app(settings=settings)
    with TestClient(app) as custom_client:
        response = custom_client.get("/api/v1/health/ready")
    assert response.status_code == 200
    assert response.json()["dependencies"]["groq_llm"]["status"] == "configured"


def test_unknown_route_uses_standard_error_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/nonexistent", headers={"X-Request-ID": "req-123"})
    assert response.status_code == 404
    assert response.headers["X-Request-ID"] == "req-123"
    payload = response.json()
    assert payload["error"]["code"] == "http_404"
    assert payload["error"]["request_id"] == "req-123"


def test_security_headers_present_on_responses(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.headers.get("X-Content-Type-Options") == "nosniff"
    assert response.headers.get("X-Frame-Options") == "DENY"
    assert response.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
