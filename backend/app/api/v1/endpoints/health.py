"""Health and readiness endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import get_health_service
from app.schemas.health import HealthResponse, ReadinessResponse
from app.services.health_service import HealthService

router = APIRouter(prefix="/health", tags=["Health"])


@router.get(
    "",
    response_model=HealthResponse,
    summary="Service health check",
    description="Returns basic service liveness metadata without querying external dependencies.",
)
@router.get(
    "/live",
    response_model=HealthResponse,
    summary="Liveness probe",
    include_in_schema=False,
)
async def health_check(
    health_service: Annotated[HealthService, Depends(get_health_service)],
) -> HealthResponse:
    """Return service liveness metadata."""
    return health_service.get_liveness()


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    summary="Readiness check",
    description="Reports configuration readiness for core and Phase 1+ optional integrations.",
)
async def readiness_check(
    health_service: Annotated[HealthService, Depends(get_health_service)],
) -> ReadinessResponse:
    """Return subsystem readiness metadata."""
    return health_service.get_readiness()
