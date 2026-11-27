"""Phase 09 — Central AI Orchestrator.

Single entry point that every Masthishq AI feature routes through.
Enforces authentication, patient isolation, consent, grounding, and audit
uniformly before delegating to individual feature services.

Architecture
------------
                  ┌──────────────────────────┐
   Feature call ─►│   AIOrchestrator.run()   │
                  │  FeatureRequest envelope  │
                  └────────────┬─────────────┘
                               │
                 ┌─────────────▼──────────────┐
                 │  1. Authenticate & isolate  │
                 │     (AuthorizationService)  │
                 └─────────────┬──────────────┘
                               │
                 ┌─────────────▼──────────────┐
                 │  2. Consent gate            │
                 │     (per-feature scopes)    │
                 └─────────────┬──────────────┘
                               │
                 ┌─────────────▼──────────────┐
                 │  3. Feature dispatch        │
                 │     (typed handler)         │
                 └─────────────┬──────────────┘
                               │
                 ┌─────────────▼──────────────┐
                 │  4. Grounding validation    │
                 │     (GroundingValidator)    │
                 └─────────────┬──────────────┘
                               │
                 ┌─────────────▼──────────────┐
                 │  5. Audit trail             │
                 │     (AuditService)          │
                 └─────────────┴──────────────┘
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from fastapi import status
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.enums import ConsentScope
from app.models.user import User
from app.services.audit_service import AuditService
from app.services.authorization_service import (
    AuthorizationService,
    PatientAccessContext,
)
from app.services.grounding_validator import GroundingValidator

logger = logging.getLogger(__name__)


class FeatureId(StrEnum):
    """Identifiers for each Masthishq AI feature."""

    MEMORY_LANE = "memory_lane"
    FACE_RECOGNITION = "face_recognition"
    ENVIRONMENTAL_AWARENESS = "environmental_awareness"
    DAILY_COMPANION = "daily_companion"
    MEMORY_CONVERSATION = "memory_conversation"
    CAREGIVER_CONTRIBUTION = "caregiver_contribution"
    FAMILIAR_VOICE = "familiar_voice"
    MEMORY_NARRATION = "memory_narration"


# Required consent scopes per feature (all must be granted)
FEATURE_CONSENT_REQUIREMENTS: dict[FeatureId, list[ConsentScope]] = {
    FeatureId.MEMORY_LANE: [ConsentScope.MEMORY_STORAGE],
    FeatureId.FACE_RECOGNITION: [
        ConsentScope.FACE_RECOGNITION,
        ConsentScope.CAREGIVER_SHARING,
    ],
    FeatureId.ENVIRONMENTAL_AWARENESS: [
        ConsentScope.OBJECT_RECOGNITION,
    ],
    FeatureId.DAILY_COMPANION: [ConsentScope.MEMORY_STORAGE],
    FeatureId.MEMORY_CONVERSATION: [
        ConsentScope.MEMORY_STORAGE,
        ConsentScope.AI_STORYTELLING,
    ],
    FeatureId.CAREGIVER_CONTRIBUTION: [
        ConsentScope.MEMORY_STORAGE,
        ConsentScope.CAREGIVER_SHARING,
    ],
    FeatureId.FAMILIAR_VOICE: [
        ConsentScope.VOICE_PLAYBACK,
        ConsentScope.CAREGIVER_SHARING,
    ],
    FeatureId.MEMORY_NARRATION: [
        ConsentScope.MEMORY_STORAGE,
        ConsentScope.AI_STORYTELLING,
    ],
}


@dataclass
class FeatureRequest:
    """Envelope wrapping a single AI feature invocation.

    Every feature call carries the authenticated user, target patient, and
    feature identity so the orchestrator can apply uniform cross-cutting
    concerns before delegation.
    """

    user: User
    patient_id: UUID
    feature: FeatureId
    source: str  # e.g. "web", "api", "voice"
    payload: dict[str, Any] = field(default_factory=dict)
    # Optional: bypass consent check for internal service-to-service calls
    skip_consent_check: bool = False


@dataclass
class OrchestratorContext:
    """Resolved context returned by the orchestrator for downstream handlers."""

    request: FeatureRequest
    patient_ctx: PatientAccessContext
    consents_granted: list[str]
    consents_missing: list[str]
    request_id: str


class AIOrchestrator:
    """Central AI Orchestrator — single authorization + consent + audit gateway.

    Usage
    -----
    ::

        ctx = orchestrator.authorize(request)
        # ctx.patient_ctx carries the full access context for the feature handler
    """

    def __init__(
        self,
        *,
        db: Session,
        audit_svc: AuditService | None = None,
    ) -> None:
        self._db = db
        self._authz = AuthorizationService(db=db)
        self._audit = audit_svc or AuditService(db=db)
        self._grounding = GroundingValidator()

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------

    def authorize(self, request: FeatureRequest) -> OrchestratorContext:
        """Authenticate the user, isolate the patient, check feature consent.

        Returns an OrchestratorContext ready for feature dispatch.
        Raises AppError (403/404) if any check fails.
        """
        req_id = str(uuid4())

        # 1. Patient isolation
        patient_ctx = self._authz.resolve_patient_access(
            user=request.user,
            patient_id=request.patient_id,
            requirement="view",
        )

        # 2. Consent gate
        consents_granted: list[str] = []
        consents_missing: list[str] = []

        if not request.skip_consent_check:
            required = FEATURE_CONSENT_REQUIREMENTS.get(request.feature, [])
            for scope in required:
                if self._authz.is_consent_granted(request.patient_id, scope):
                    consents_granted.append(scope.value)
                else:
                    consents_missing.append(scope.value)

            if consents_missing:
                self._audit.record(
                    action=f"orchestrator.consent_denied.{request.feature}",
                    resource_type="patient",
                    actor_user_id=request.user.id,
                    patient_id=request.patient_id,
                    resource_id=request.patient_id,
                    status="denied",
                    details={
                        "feature": request.feature,
                        "missing_consents": consents_missing,
                        "source": request.source,
                    },
                )
                raise AppError(
                    message=(
                        f"The following consent scopes are required for "
                        f"'{request.feature}' but have not been granted: "
                        + ", ".join(consents_missing)
                    ),
                    code="consent_required",
                    status_code=status.HTTP_403_FORBIDDEN,
                    details={
                        "feature": request.feature,
                        "missing_consents": consents_missing,
                    },
                )

        # 3. Audit the authorized invocation
        self._audit.record(
            action=f"orchestrator.feature_invoked.{request.feature}",
            resource_type="patient",
            actor_user_id=request.user.id,
            patient_id=request.patient_id,
            resource_id=request.patient_id,
            status="authorized",
            details={
                "feature": request.feature,
                "source": request.source,
                "request_id": req_id,
            },
        )

        logger.info(
            "Orchestrator authorized feature=%s patient=%s user=%s req_id=%s",
            request.feature,
            request.patient_id,
            request.user.id,
            req_id,
        )

        return OrchestratorContext(
            request=request,
            patient_ctx=patient_ctx,
            consents_granted=consents_granted,
            consents_missing=consents_missing,
            request_id=req_id,
        )

    # ------------------------------------------------------------------
    # Workflow helpers
    # ------------------------------------------------------------------

    def validate_response_grounding(
        self,
        *,
        answer: str,
        source_memory_ids: list[UUID],
        patient_id: UUID,
    ) -> bool:
        """Return True if the answer appears grounded in the supplied memories.

        Delegates to the shared GroundingValidator so every feature benefits
        from the same guardrails as the Memory Conversation service.
        """
        return self._grounding.is_grounded(
            answer=answer,
            source_memory_ids=source_memory_ids,
            patient_id=patient_id,
        )

    def build_unified_status(self, patient_id: UUID, user: User) -> dict[str, Any]:
        """Return a lightweight status dictionary for the patient home dashboard.

        Enforces patient-level authorization before inspecting consent grants
        and feature availability for the unified frontend dashboard.
        """
        self._authz.resolve_patient_access(
            user=user,
            patient_id=patient_id,
            requirement="view",
        )
        consents: dict[str, bool] = {}
        for scope in ConsentScope:
            consents[scope.value] = self._authz.is_consent_granted(patient_id, scope)

        feature_available: dict[str, bool] = {}
        for feature in FeatureId:
            required = FEATURE_CONSENT_REQUIREMENTS.get(feature, [])
            feature_available[feature.value] = all(
                consents.get(s.value, False) for s in required
            )

        return {
            "patient_id": str(patient_id),
            "consents": consents,
            "feature_availability": feature_available,
        }
