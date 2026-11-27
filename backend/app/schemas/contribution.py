"""Pydantic schemas for Phase 7 Caregiver Contribution Network & Invitations."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.enums import ContributionStage, InvitationStatus, PermissionLevel
from app.schemas.memory import MemoryImageRead
from app.schemas.patient import (
    AuditLogRead,
    CaregiverRelationshipRead,
    FamilyMemberRead,
)


class CaregiverInvitationCreate(BaseModel):
    """Payload for inviting a caregiver or family contributor to a patient network."""

    invitee_email: EmailStr
    invitee_name: str | None = Field(default=None, max_length=150)
    relationship_label: str = Field(default="Family Contributor", min_length=2, max_length=100)
    permission_level: PermissionLevel = PermissionLevel.CONTRIBUTOR
    can_manage_memories: bool = True
    can_manage_consents: bool = False
    expires_in_hours: int = Field(default=168, ge=1, le=720)
    note: str | None = Field(default=None, max_length=1000)


class CaregiverInvitationRead(BaseModel):
    """Serialized caregiver invitation details."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    patient_id: UUID
    patient_name: str | None = None
    invited_by_user_id: UUID
    invited_by_name: str | None = None
    invitee_email: str
    invitee_name: str | None = None
    relationship_label: str
    permission_level: PermissionLevel
    can_manage_memories: bool
    can_manage_consents: bool
    token: str
    status: InvitationStatus
    expires_at: datetime
    responded_at: datetime | None = None
    accepted_by_user_id: UUID | None = None
    note: str | None = None
    created_at: datetime


class InvitationAcceptByTokenRequest(BaseModel):
    """Payload to accept an invitation directly using its secret token."""

    token: str = Field(min_length=8, max_length=128)


class VoiceContributionRead(BaseModel):
    """Metadata for a voluntary family voice message attached to a memory or patient."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    patient_id: UUID
    memory_id: UUID | None = None
    recorded_by_user_id: UUID
    recorded_by_name: str | None = None
    title: str
    transcript: str | None = None
    original_filename: str | None = None
    mime_type: str
    file_size_bytes: int | None = None
    duration_seconds: int | None = None
    consent_status: str
    created_at: datetime


class ContributionCreate(BaseModel):
    """Payload for a family caregiver creating a draft or submitted memory contribution."""

    title: str = Field(min_length=2, max_length=255)
    description: str = Field(min_length=3, max_length=5000)
    category_slug: str = Field(default="family", min_length=2, max_length=64)
    event_date: date | None = None
    event_year: int | None = Field(default=None, ge=1900, le=2100)
    date_precision: Literal["exact", "approximate", "unknown"] | None = None
    approximate_date_label: str | None = Field(default=None, max_length=120)
    event_group: str | None = Field(default=None, max_length=120)
    related_people_names: list[str] = Field(default_factory=list, max_length=20)
    family_member_ids: list[UUID] = Field(default_factory=list, max_length=20)
    submit_immediately: bool = False


class ContributionUpdate(BaseModel):
    """Payload for editing an unapproved draft or rejected contribution before resubmission."""

    title: str | None = Field(default=None, min_length=2, max_length=255)
    description: str | None = Field(default=None, min_length=3, max_length=5000)
    category_slug: str | None = Field(default=None, min_length=2, max_length=64)
    event_date: date | None = None
    event_year: int | None = Field(default=None, ge=1900, le=2100)
    date_precision: Literal["exact", "approximate", "unknown"] | None = None
    approximate_date_label: str | None = Field(default=None, max_length=120)
    event_group: str | None = Field(default=None, max_length=120)
    related_people_names: list[str] | None = None
    family_member_ids: list[UUID] | None = None


class ContributionReviewRequest(BaseModel):
    """Primary caregiver review transition: Pending Review -> Approved or Rejected."""

    decision: Literal["pending_review", "approved", "rejected"]
    review_notes: str | None = Field(default=None, max_length=1000)
    rejection_reason: str | None = Field(default=None, max_length=1000)


class ContributionRead(BaseModel):
    """Enriched contribution item including contributor, reviewer, images, and voice notes."""

    id: UUID
    patient_id: UUID
    contributor_id: UUID
    contributor_name: str | None = None
    contributor_email: str | None = None
    category_slug: str
    category_name: str
    title: str
    description: str
    event_date: date | None = None
    event_year: int | None = None
    date_precision: str = "unknown"
    approximate_date_label: str | None = None
    event_group: str | None = None
    related_people_names: list[str] = Field(default_factory=list)
    workflow_stage: ContributionStage
    verification_status: str
    consent_status: str
    submitted_by_user_id: UUID | None = None
    submitted_at: datetime | None = None
    reviewed_by_user_id: UUID | None = None
    reviewed_by_name: str | None = None
    reviewed_at: datetime | None = None
    review_notes: str | None = None
    rejection_reason: str | None = None
    images: list[MemoryImageRead] = Field(default_factory=list)
    voice_messages: list[VoiceContributionRead] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class CaregiverDashboardResponse(BaseModel):
    """Aggregated caregiver network dashboard for reviewing, managing, and auditing."""

    patient_id: UUID
    family_members: list[FamilyMemberRead] = Field(default_factory=list)
    caregivers: list[CaregiverRelationshipRead] = Field(default_factory=list)
    invitations: list[CaregiverInvitationRead] = Field(default_factory=list)
    draft_submissions: list[ContributionRead] = Field(default_factory=list)
    pending_submissions: list[ContributionRead] = Field(default_factory=list)
    approved_submissions: list[ContributionRead] = Field(default_factory=list)
    rejected_submissions: list[ContributionRead] = Field(default_factory=list)
    voice_messages: list[VoiceContributionRead] = Field(default_factory=list)
    contribution_history: list[AuditLogRead] = Field(default_factory=list)
