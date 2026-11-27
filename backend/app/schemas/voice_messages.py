"""Phase 08 — Familiar Voice Messages API schemas."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class VoiceMessageCreate(BaseModel):
    """Fields required when uploading a new familiar voice message.

    The audio binary is submitted as a multipart form upload; this schema
    covers the accompanying metadata fields.
    """

    title: str = Field(..., min_length=1, max_length=255)
    description: str | None = Field(None, max_length=2000)
    memory_id: UUID | None = None
    family_member_id: UUID | None = None
    # The contributor must explicitly acknowledge the consent statement before
    # the backend will accept and persist the recording.
    consent_acknowledged: bool = Field(
        ...,
        description=(
            "The contributor confirms they voluntarily supply this recording "
            "and consent to its use as a familiar voice message for the patient."
        ),
    )
    scheduled_playback_at: datetime | None = None


class VoiceMessageUpdate(BaseModel):
    """Fields a caregiver may edit after upload."""

    title: str | None = Field(None, min_length=1, max_length=255)
    description: str | None = Field(None, max_length=2000)
    memory_id: UUID | None = None
    family_member_id: UUID | None = None
    is_available: bool | None = None
    scheduled_playback_at: datetime | None = None


class FamilyMemberSummary(BaseModel):
    """Minimal family-member information embedded in a voice message response."""

    id: UUID
    name: str
    relationship: str | None = None

    model_config = {"from_attributes": True}


class VoiceMessageRead(BaseModel):
    """Full metadata for a familiar voice message."""

    id: UUID
    patient_id: UUID
    recorded_by_user_id: UUID
    recorded_by_name: str | None = None
    family_member_id: UUID | None = None
    family_member: FamilyMemberSummary | None = None
    memory_id: UUID | None = None
    title: str
    description: str | None = None
    transcript: str | None = None
    mime_type: str
    file_size_bytes: int | None = None
    duration_seconds: int | None = None
    consent_status: str
    consent_acknowledged: bool
    consent_revoked_at: datetime | None = None
    is_available: bool
    scheduled_playback_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class VoiceMessageListResponse(BaseModel):
    """Paginated list of familiar voice messages."""

    items: list[VoiceMessageRead]
    total: int
