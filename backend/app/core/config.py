"""Application configuration loaded exclusively from environment variables."""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings validated via Pydantic."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application metadata
    app_name: str = Field(default="Masthishq")
    app_env: Literal["development", "test", "staging", "production"] = Field(default="development")
    app_version: str = Field(default="0.1.0")
    debug: bool = Field(default=False)

    # Logging
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(default="INFO")
    log_format: Literal["json", "console"] = Field(default="json")

    # Server & API
    backend_host: str = Field(default="127.0.0.1")
    backend_port: int = Field(default=8000, ge=1, le=65535)
    api_v1_prefix: str = Field(default="/api/v1")
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    # Database & Vector Store
    database_url: str = Field(
        default="postgresql+psycopg://mastishq:mastishq_dev@localhost:5432/mastishq"
    )
    db_echo: bool = Field(default=False)
    qdrant_url: str = Field(default="http://localhost:6333")
    qdrant_api_key: str = Field(default="")
    qdrant_collection_prefix: str = Field(default="mastishq")
    qdrant_memories_collection: str = Field(default="memories")
    qdrant_faces_collection: str = Field(default="faces")

    # Face Recognition & Quality Thresholds (Phase 3)
    insightface_model: str = Field(default="buffalo_l")
    face_embedding_dimension: int = Field(default=512, ge=64, le=2048)
    face_recognition_threshold: float = Field(default=0.45, ge=0.0, le=1.0)
    face_ambiguity_margin: float = Field(default=0.06, ge=0.0, le=0.5)
    face_min_size_px: int = Field(default=64, ge=24, le=512)
    face_min_blur_variance: float = Field(default=35.0, ge=0.0)
    face_min_brightness: float = Field(default=35.0, ge=0.0, le=255.0)
    face_max_brightness: float = Field(default=235.0, ge=0.0, le=255.0)

    # Environmental Object Detection (Phase 4)
    yolo_model_path: str = Field(default="yolov8n.pt")
    yolo_confidence_threshold: float = Field(default=0.45, ge=0.05, le=1.0)
    yolo_max_detections: int = Field(default=10, ge=1, le=50)

    # Embedding Provider
    embedding_provider: Literal["hash", "openai_compatible"] = Field(default="hash")
    embedding_dimension: int = Field(default=384, ge=32, le=4096)
    embedding_api_url: str = Field(default="")
    embedding_api_key: str = Field(default="")
    embedding_model: str = Field(default="BAAI/bge-small-en-v1.5")

    # Storage
    storage_backend: Literal["local", "s3"] = Field(default="local")
    local_storage_path: str = Field(default="./storage")
    max_upload_size_bytes: int = Field(default=10 * 1024 * 1024, ge=1024)

    # Security & JWT Authentication
    jwt_secret_key: str = Field(default="dev-only-change-me-in-production-32bytes-min")
    jwt_algorithm: str = Field(default="HS256")
    access_token_expire_minutes: int = Field(default=30, ge=1, le=1440)
    refresh_token_expire_days: int = Field(default=7, ge=1, le=90)
    allow_admin_registration: bool = Field(default=False)

    # External AI & Speech Providers (optional; graceful degradation when blank)
    groq_api_key: str = Field(default="")
    groq_model: str = Field(default="llama-3.3-70b-versatile")
    stt_provider: Literal["groq_whisper", "none"] = Field(default="groq_whisper")
    groq_whisper_model: str = Field(default="whisper-large-v3-turbo")
    tts_provider: Literal["browser", "local_say", "none"] = Field(default="browser")
    conversation_min_relevance_score: float = Field(default=0.15, ge=0.0, le=1.0)
    conversation_history_window: int = Field(default=6, ge=1, le=20)
    max_audio_upload_bytes: int = Field(default=10 * 1024 * 1024, ge=1024)

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        """Support comma-separated or JSON-array CORS origins in environment files."""
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("["):
                import json

                parsed = json.loads(stripped)
                return [str(origin).strip() for origin in parsed if str(origin).strip()]
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        return value

    @property
    def is_groq_configured(self) -> bool:
        """Return True when a non-empty Groq API key is present."""
        return bool(self.groq_api_key.strip())

    @property
    def qdrant_collection_name(self) -> str:
        """Return prefixed Qdrant collection name for memories."""
        return f"{self.qdrant_collection_prefix}_{self.qdrant_memories_collection}"

    @property
    def qdrant_faces_collection_name(self) -> str:
        """Return prefixed Qdrant collection name for consented face embeddings."""
        return f"{self.qdrant_collection_prefix}_{self.qdrant_faces_collection}"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
