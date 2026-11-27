"""Phase 09 — Orchestrator API endpoint.

Provides the unified patient status dashboard data point and a workflow
invocation surface for the frontend to query before entering any AI feature.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.models.user import User
from app.schemas.orchestrator import (
    FeatureAvailabilityResponse,
    WorkflowInvokeRequest,
    WorkflowInvokeResponse,
)
from app.services.audit_service import AuditService
from app.services.orchestrator import AIOrchestrator, FeatureId, FeatureRequest

router = APIRouter(tags=["Orchestrator"])


def _svc(db: Annotated[Session, Depends(get_db)]) -> AIOrchestrator:
    return AIOrchestrator(db=db, audit_svc=AuditService(db=db))


@router.get(
    "/patients/{patient_id}/orchestrator/status",
    response_model=FeatureAvailabilityResponse,
    summary="Unified feature availability and consent status for a patient",
    description=(
        "Returns a single snapshot of consent grants, feature availability, "
        "and pending caregiver actions used by the patient home dashboard."
    ),
)
def get_patient_orchestrator_status(
    patient_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)] = ...,
    svc: Annotated[AIOrchestrator, Depends(_svc)] = ...,
) -> FeatureAvailabilityResponse:
    raw = svc.build_unified_status(patient_id=patient_id, user=current_user)
    return FeatureAvailabilityResponse(**raw)


@router.post(
    "/patients/{patient_id}/orchestrator/invoke",
    response_model=WorkflowInvokeResponse,
    status_code=status.HTTP_200_OK,
    summary="Authorize a feature invocation through the central orchestrator",
    description=(
        "Validates authentication, patient isolation, and consent for the "
        "requested feature. Returns an authorization token for downstream calls. "
        "Does not execute the feature itself — that is handled by each feature's "
        "own endpoint."
    ),
)
def invoke_feature(
    patient_id: UUID,
    body: WorkflowInvokeRequest,
    current_user: Annotated[User, Depends(get_current_user)] = ...,
    svc: Annotated[AIOrchestrator, Depends(_svc)] = ...,
) -> WorkflowInvokeResponse:
    ctx = svc.authorize(
        FeatureRequest(
            user=current_user,
            patient_id=patient_id,
            feature=FeatureId(body.feature),
            source=body.source,
            payload=body.payload,
        )
    )
    return WorkflowInvokeResponse(
        authorized=True,
        request_id=ctx.request_id,
        feature=body.feature,
        patient_id=patient_id,
        consents_granted=ctx.consents_granted,
        consents_missing=ctx.consents_missing,
    )
