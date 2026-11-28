"""FastAPI application factory and HTTP middleware configuration."""

import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from qdrant_client import QdrantClient

from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings
from app.core.cookies import is_https_request
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, request_id_ctx
from app.core.rate_limit import AuthRateLimiter
from app.repositories.database import create_db_engine, create_session_factory
from app.repositories.init_db import init_database
from app.repositories.storage import LocalObjectStorage
from app.services.embedding_service import create_embedding_provider
from app.services.face_pipeline_service import FaceAnalyzerProtocol, FacePipelineService
from app.services.google_verifier import GoogleOAuthVerifier, GoogleTokenVerifierProtocol
from app.services.narration_service import NarrationLLMClient
from app.services.object_detector_service import ObjectDetectorProtocol, YoloObjectDetector
from app.services.qdrant_face_store import QdrantFaceStore
from app.services.qdrant_service import QdrantMemoryStore
from app.services.speech_service import (
    STTProvider,
    TTSProvider,
    create_stt_provider,
    create_tts_provider,
)

logger = logging.getLogger(__name__)

_HTTPS_EXEMPT_PATHS = frozenset({"/", "/api/v1/health", "/api/v1/health/live"})


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Manage startup and shutdown lifecycle events."""
    settings: Settings = app.state.settings
    logger.info(
        "Starting %s backend (env=%s, version=%s)",
        settings.app_name,
        settings.app_env,
        settings.app_version,
    )
    if settings.should_auto_init_db:
        try:
            init_database(app.state.db_engine, app.state.session_factory)
            logger.info("Initialized database schema and default reference data")
        except Exception as exc:
            logger.error("Automatic database initialization failed: %s", exc)
    yield
    app.state.db_engine.dispose()
    logger.info("Shutting down %s backend", settings.app_name)


def create_app(
    settings: Settings | None = None,
    qdrant_client: QdrantClient | None = None,
    narration_llm_client: NarrationLLMClient | None = None,
    face_analyzer: FaceAnalyzerProtocol | None = None,
    object_detector: ObjectDetectorProtocol | None = None,
    conversation_llm_client: NarrationLLMClient | None = None,
    stt_provider: STTProvider | None = None,
    tts_provider: TTSProvider | None = None,
    google_verifier: GoogleTokenVerifierProtocol | None = None,
) -> FastAPI:
    """Construct and configure the FastAPI application."""
    resolved_settings = settings or get_settings()
    configure_logging(
        level=resolved_settings.log_level,
        log_format=resolved_settings.log_format,
    )

    app = FastAPI(
        title=f"{resolved_settings.app_name} API",
        version=resolved_settings.app_version,
        description=(
            "Backend API for Masthishq, an assistive cognitive memory companion "
            "for individuals living with Alzheimer's disease and dementia."
        ),
        debug=resolved_settings.debug,
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings
    app.state.db_engine = create_db_engine(resolved_settings)
    app.state.session_factory = create_session_factory(app.state.db_engine)
    app.state.storage = LocalObjectStorage(
        root_path=resolved_settings.local_storage_path,
        max_upload_bytes=resolved_settings.max_upload_size_bytes,
    )
    app.state.embedding_provider = create_embedding_provider(resolved_settings)
    app.state.qdrant_store = QdrantMemoryStore(
        settings=resolved_settings,
        embedding_provider=app.state.embedding_provider,
        client=qdrant_client,
    )
    app.state.face_store = QdrantFaceStore(
        settings=resolved_settings,
        client=qdrant_client,
    )
    app.state.face_pipeline = FacePipelineService(
        settings=resolved_settings,
        analyzer=face_analyzer,
    )
    app.state.object_detector = object_detector or YoloObjectDetector(
        model_path=resolved_settings.yolo_model_path
    )
    app.state.narration_llm_client = narration_llm_client
    app.state.conversation_llm_client = conversation_llm_client
    app.state.stt_provider = stt_provider or create_stt_provider(resolved_settings)
    app.state.tts_provider = tts_provider or create_tts_provider(resolved_settings)
    app.state.rate_limiter = AuthRateLimiter(
        enabled=resolved_settings.auth_rate_limit_enabled,
        max_attempts=resolved_settings.auth_rate_limit_max_attempts,
        window_seconds=resolved_settings.auth_rate_limit_window_seconds,
    )
    app.state.google_verifier = google_verifier or GoogleOAuthVerifier(resolved_settings)

    # Register HTTP context middleware BEFORE CORSMiddleware so CORS headers wrap all responses.
    @app.middleware("http")
    async def request_context_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        req_id = request.headers.get("X-Request-ID") or str(uuid4())
        token = request_id_ctx.set(req_id)
        start = time.perf_counter()
        try:
            if (
                resolved_settings.enforce_https
                and resolved_settings.app_env == "production"
                and request.url.path not in _HTTPS_EXEMPT_PATHS
                and not is_https_request(request)
            ):
                return JSONResponse(
                    status_code=status.HTTP_403_FORBIDDEN,
                    content={
                        "error": {
                            "code": "https_required",
                            "message": "HTTPS is required in production.",
                            "details": {},
                            "request_id": req_id,
                        }
                    },
                    headers={"X-Request-ID": req_id},
                )

            response = await call_next(request)
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            response.headers["X-Request-ID"] = req_id
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
            if resolved_settings.enforce_https and resolved_settings.app_env == "production":
                response.headers["Strict-Transport-Security"] = (
                    "max-age=31536000; includeSubDomains"
                )
            logger.info(
                "HTTP request completed",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                },
            )
            return response
        finally:
            request_id_ctx.reset(token)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)
    app.include_router(api_v1_router, prefix=resolved_settings.api_v1_prefix)

    @app.get("/", tags=["Root"], summary="API root metadata")
    async def root() -> dict[str, str]:
        """Return minimal service discovery metadata."""
        return {
            "service": resolved_settings.app_name,
            "version": resolved_settings.app_version,
            "health": f"{resolved_settings.api_v1_prefix}/health",
            "docs": "/docs",
        }

    return app


app = create_app()
