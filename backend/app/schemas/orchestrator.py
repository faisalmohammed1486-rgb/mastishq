"""Phase 09 — Orchestrator Pydantic schemas."""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


class FeatureAvailabilityResponse(BaseModel):
    """Unified feature availability and consent snapshot for the patient dashboard."""

    patient_id: str
    consents: dict[str, bool]
    feature_availability: dict[str, bool]


FeatureNameLiteral = Literal[
    "memory_lane",
    "face_recognition",
    "environmental_awareness",
    "daily_companion",
    "memory_conversation",
    "caregiver_contribution",
    "familiar_voice",
    "memory_narration",
]


class WorkflowInvokeRequest(BaseModel):
    """Request body for authorizing a feature invocation."""

    feature: FeatureNameLiteral = Field(
        ...,
        description=(
            "Feature identifier. One of: memory_lane, face_recognition, "
            "environmental_awareness, daily_companion, memory_conversation, "
            "caregiver_contribution, familiar_voice, memory_narration."
        ),
    )
    source: str = Field(
        default="web",
        description="Invocation source: web, api, voice.",
    )
    payload: dict[str, Any] = Field(default_factory=dict)


class WorkflowInvokeResponse(BaseModel):
    """Authorization result returned by the orchestrator."""

    authorized: bool
    request_id: str
    feature: str
    patient_id: UUID
    consents_granted: list[str]
    consents_missing: list[str]
