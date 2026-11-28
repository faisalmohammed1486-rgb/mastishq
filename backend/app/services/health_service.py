"""Health and readiness evaluation service."""

from datetime import UTC, datetime

from app.core.config import Settings
from app.schemas.health import DependencyStatus, HealthResponse, ReadinessResponse


class HealthService:
    """Evaluates application liveness and Phase 0 subsystem readiness."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def get_liveness(self) -> HealthResponse:
        """Return basic service liveness status without external I/O."""
        return HealthResponse(
            status="ok",
            service=self._settings.app_name,
            version=self._settings.app_version,
            environment=self._settings.app_env,
            face_recognition_demo_mode=self._settings.face_recognition_demo_mode,
            timestamp=datetime.now(UTC),
        )

    def get_readiness(self) -> ReadinessResponse:
        """Report configuration state for core and Phase 1+ optional subsystems."""
        dependencies: dict[str, DependencyStatus] = {
            "configuration": DependencyStatus(
                status="ok",
                detail="Environment configuration loaded and validated.",
            ),
            "database": DependencyStatus(
                status="configured" if self._settings.database_url else "not_configured",
                detail="PostgreSQL connection string configured (activated in Phase 1).",
            ),
            "vector_store": DependencyStatus(
                status="configured" if self._settings.qdrant_url else "not_configured",
                detail="Qdrant endpoint configured (activated in Phase 2).",
            ),
            "object_storage": DependencyStatus(
                status="configured",
                detail=f"Storage backend '{self._settings.storage_backend}' selected.",
            ),
            "groq_llm": DependencyStatus(
                status="configured" if self._settings.is_groq_configured else "not_configured",
                detail=(
                    "Groq API key present."
                    if self._settings.is_groq_configured
                    else "Groq API key not set; graceful fallback mode active."
                ),
            ),
        }

        return ReadinessResponse(
            status="ready",
            service=self._settings.app_name,
            version=self._settings.app_version,
            environment=self._settings.app_env,
            timestamp=datetime.now(UTC),
            dependencies=dependencies,
        )
