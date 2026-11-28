"""Schemas for service health and readiness endpoints."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class DependencyStatus(BaseModel):
    """Status of an external or optional subsystem."""

    status: Literal["ok", "configured", "not_configured", "unavailable"]
    detail: str


class HealthResponse(BaseModel):
    """Liveness health response."""

    status: Literal["ok"]
    service: str
    version: str
    environment: str
    phase: str = Field(default="phase-0")
    face_recognition_demo_mode: bool = False
    timestamp: datetime


class ReadinessResponse(BaseModel):
    """Readiness health response covering configuration and optional integrations."""

    status: Literal["ready", "degraded"]
    service: str
    version: str
    environment: str
    timestamp: datetime
    dependencies: dict[str, DependencyStatus]
