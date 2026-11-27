"""Shared pytest fixtures for Masthishq backend tests."""

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.main import create_app
from app.repositories.init_db import init_database


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    """Provide isolated test settings without requiring external services."""
    db_file = tmp_path / "test_masthishq.db"
    storage_dir = tmp_path / "storage"
    return Settings(
        app_name="Masthishq",
        app_env="test",
        app_version="0.1.0",
        log_level="WARNING",
        log_format="json",
        database_url=f"sqlite+pysqlite:///{db_file}",
        qdrant_url=":memory:",
        local_storage_path=str(storage_dir),
        jwt_secret_key="test-secret-key-at-least-thirty-two-bytes-long",
        allow_admin_registration=True,
        groq_api_key="",
    )


@pytest.fixture
def qdrant_memory_client() -> QdrantClient:
    """Provide an isolated in-memory Qdrant client for vector retrieval tests."""
    return QdrantClient(location=":memory:")


@pytest.fixture
def app_instance(
    test_settings: Settings,
    qdrant_memory_client: QdrantClient,
) -> FastAPI:
    """Create a FastAPI app with initialized schema, categories, and in-memory Qdrant."""
    application = create_app(settings=test_settings, qdrant_client=qdrant_memory_client)
    init_database(application.state.db_engine, application.state.session_factory)
    return application


@pytest.fixture
def client(app_instance: FastAPI) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient bound to an isolated initialized application."""
    with TestClient(app_instance) as test_client:
        yield test_client


@pytest.fixture
def db_session(app_instance: FastAPI) -> Generator[Session, None, None]:
    """Provide a direct SQLAlchemy session against the test database."""
    with app_instance.state.session_factory() as session:
        yield session
