"""Shared FastAPI dependencies for DB sessions, authentication, storage, and Qdrant."""

from collections.abc import Callable, Generator
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings
from app.core.exceptions import AppError
from app.core.security import decode_token
from app.models import User
from app.models.enums import UserRole
from app.repositories.storage import LocalObjectStorage
from app.services.auth_service import AuthService
from app.services.awareness_service import EnvironmentalAwarenessService
from app.services.companion_service import CompanionService
from app.services.contribution_service import CaregiverContributionService
from app.services.conversation_service import MemoryConversationService
from app.services.face_pipeline_service import FacePipelineService
from app.services.google_verifier import GoogleTokenVerifierProtocol
from app.services.health_service import HealthService
from app.services.memory_service import MemoryService
from app.services.narration_service import MemoryNarrationService
from app.services.object_detector_service import ObjectDetectorProtocol
from app.services.patient_service import PatientService
from app.services.people_service import PeopleMemoryService
from app.services.qdrant_face_store import QdrantFaceStore
from app.services.qdrant_service import QdrantMemoryStore
from app.services.retrieval_service import MemoryRetrievalService
from app.services.timeline_service import TimelineService

bearer_scheme = HTTPBearer(auto_error=False)


def get_app_settings(request: Request) -> Settings:
    """Retrieve the Settings bound to the current FastAPI application instance."""
    return request.app.state.settings


def get_db(request: Request) -> Generator[Session, None, None]:
    """Yield a SQLAlchemy Session per HTTP request."""
    session_factory = request.app.state.session_factory
    with session_factory() as session:
        yield session


def get_storage(request: Request) -> LocalObjectStorage:
    """Return the configured object storage adapter."""
    return request.app.state.storage


def get_qdrant_store(request: Request) -> QdrantMemoryStore:
    """Return the configured Qdrant memory store."""
    return request.app.state.qdrant_store


def get_face_store(request: Request) -> QdrantFaceStore:
    """Return the configured Qdrant face store."""
    return request.app.state.face_store


def get_face_pipeline(request: Request) -> FacePipelineService:
    """Return the configured OpenCV/InsightFace pipeline."""
    return request.app.state.face_pipeline


def get_object_detector(request: Request) -> ObjectDetectorProtocol:
    """Return the configured YOLO object detector."""
    return request.app.state.object_detector


def get_health_service(
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> HealthService:
    """Provide a HealthService instance bound to current settings."""
    return HealthService(settings=settings)


def get_google_verifier(request: Request) -> GoogleTokenVerifierProtocol | None:
    """Retrieve the configured Google ID-token verifier."""
    return getattr(request.app.state, "google_verifier", None)


def get_auth_service(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    google_verifier: Annotated[GoogleTokenVerifierProtocol | None, Depends(get_google_verifier)],
) -> AuthService:
    """Provide an AuthService instance."""
    return AuthService(db=db, settings=settings, google_verifier=google_verifier)


def get_patient_service(
    db: Annotated[Session, Depends(get_db)],
) -> PatientService:
    """Provide a PatientService instance."""
    return PatientService(db=db)


def get_memory_service(
    db: Annotated[Session, Depends(get_db)],
    storage: Annotated[LocalObjectStorage, Depends(get_storage)],
    qdrant: Annotated[QdrantMemoryStore, Depends(get_qdrant_store)],
) -> MemoryService:
    """Provide a MemoryService instance."""
    return MemoryService(db=db, storage=storage, qdrant=qdrant)


def get_retrieval_service(
    db: Annotated[Session, Depends(get_db)],
    qdrant: Annotated[QdrantMemoryStore, Depends(get_qdrant_store)],
) -> MemoryRetrievalService:
    """Provide a MemoryRetrievalService instance."""
    return MemoryRetrievalService(db=db, qdrant=qdrant)


def get_timeline_service(
    db: Annotated[Session, Depends(get_db)],
    retrieval: Annotated[MemoryRetrievalService, Depends(get_retrieval_service)],
) -> TimelineService:
    """Provide a TimelineService instance."""
    return TimelineService(db=db, retrieval=retrieval)


def get_narration_service(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    memory_service: Annotated[MemoryService, Depends(get_memory_service)],
) -> MemoryNarrationService:
    """Provide a MemoryNarrationService instance."""
    llm_client = getattr(request.app.state, "narration_llm_client", None)
    return MemoryNarrationService(
        db=db,
        settings=settings,
        memory_service=memory_service,
        llm_client=llm_client,
    )


def get_people_service(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    storage: Annotated[LocalObjectStorage, Depends(get_storage)],
    pipeline: Annotated[FacePipelineService, Depends(get_face_pipeline)],
    face_store: Annotated[QdrantFaceStore, Depends(get_face_store)],
    retrieval: Annotated[MemoryRetrievalService, Depends(get_retrieval_service)],
) -> PeopleMemoryService:
    """Provide a PeopleMemoryService instance."""
    return PeopleMemoryService(
        db=db,
        settings=settings,
        storage=storage,
        pipeline=pipeline,
        face_store=face_store,
        retrieval=retrieval,
    )


def get_awareness_service(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    pipeline: Annotated[FacePipelineService, Depends(get_face_pipeline)],
    detector: Annotated[ObjectDetectorProtocol, Depends(get_object_detector)],
    retrieval: Annotated[MemoryRetrievalService, Depends(get_retrieval_service)],
) -> EnvironmentalAwarenessService:
    """Provide an EnvironmentalAwarenessService instance."""
    return EnvironmentalAwarenessService(
        db=db,
        settings=settings,
        pipeline=pipeline,
        detector=detector,
        retrieval=retrieval,
    )


def get_companion_service(
    db: Annotated[Session, Depends(get_db)],
) -> CompanionService:
    """Provide a CompanionService instance."""
    return CompanionService(db=db)


def get_contribution_service(
    db: Annotated[Session, Depends(get_db)],
    storage: Annotated[LocalObjectStorage, Depends(get_storage)],
    qdrant: Annotated[QdrantMemoryStore, Depends(get_qdrant_store)],
) -> CaregiverContributionService:
    """Provide a CaregiverContributionService instance."""
    return CaregiverContributionService(db=db, storage=storage, qdrant=qdrant)


def get_conversation_service(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    retrieval: Annotated[MemoryRetrievalService, Depends(get_retrieval_service)],
) -> MemoryConversationService:
    """Provide a MemoryConversationService instance."""
    return MemoryConversationService(
        db=db,
        settings=settings,
        retrieval=retrieval,
        llm_client=getattr(request.app.state, "conversation_llm_client", None),
        stt_provider=getattr(request.app.state, "stt_provider", None),
        tts_provider=getattr(request.app.state, "tts_provider", None),
    )


def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> User:
    """Authenticate Bearer header or HttpOnly access cookie and return the active User."""
    token = credentials.credentials if credentials and credentials.credentials else None
    if not token:
        token = request.cookies.get(settings.access_cookie_name)

    if not token:
        raise AppError(
            message="Authentication credentials were not provided.",
            code="not_authenticated",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    claims = decode_token(token, settings, expected_type="access")
    user_id = UUID(claims["sub"])
    user = db.scalar(
        select(User).options(joinedload(User.caregiver_profile)).where(User.id == user_id)
    )
    if user is None or not user.is_active:
        raise AppError(
            message="Authenticated user is inactive or missing.",
            code="invalid_user",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    return user


def require_roles(*allowed_roles: UserRole) -> Callable[[User], User]:
    """Build a dependency enforcing one of the specified system roles."""
    allowed_values = {role.value for role in allowed_roles}

    def _dependency(current_user: Annotated[User, Depends(get_current_user)]) -> User:
        if current_user.role not in allowed_values:
            raise AppError(
                message="Your role does not permit this operation.",
                code="insufficient_role",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        return current_user

    return _dependency

    