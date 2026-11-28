"""Pydantic schemas for patients, caregiver permissions, family members, consents, and audit."""

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models.enums import (
    ConsentScope,
    ConsentStatus,
    PatientAccessRequestStatus,
    PermissionLevel,
    RelationshipStatus,
)


class PatientCreate(BaseModel):
    """Create a patient profile."""

    display_name: str = Field(min_length=2, max_length=200)
    preferred_name: str | None = Field(default=None, max_length=120)
    date_of_birth: date | None = None
    language_preference: str = Field(default="en", min_length=2, max_length=32)
    notes: str | None = Field(default=None, max_length=2000)
    relationship_label: str = Field(default="Primary Caregiver", max_length=100)
    # Optional: link to an existing patient-role user account by email
    patient_user_email: EmailStr | None = Field(default=None)


class PatientLinkUser(BaseModel):
    """Link a patient-role user account to this patient record."""

    patient_user_email: EmailStr


class PatientUpdate(BaseModel):
    """Update patient profile metadata."""

    display_name: str | None = Field(default=None, min_length=2, max_length=200)
    preferred_name: str | None = Field(default=None, max_length=120)
    date_of_birth: date | None = None
    language_preference: str | None = Field(default=None, min_length=2, max_length=32)
    notes: str | None = Field(default=None, max_length=2000)


class PatientRead(BaseModel):
    """Patient profile response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID | None = None
    created_by_user_id: UUID
    display_name: str
    preferred_name: str | None = None
    date_of_birth: date | None = None
    language_preference: str
    notes: str | None = None
    created_at: datetime
    updated_at: datetime


class PatientAccessRequestCreate(BaseModel):
    """Request caregiver access by a patient share code."""

    share_code: str = Field(min_length=12, max_length=32)
    relationship_label: str = Field(default="Family Contributor", min_length=2, max_length=100)

    @field_validator("relationship_label")
    @classmethod
    def normalize_relationship_label(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 2:
            raise ValueError("Relationship label must contain at least two non-space characters.")
        return normalized


class PatientAccessRequestReview(BaseModel):
    """Approve or reject a caregiver's request to join a patient network."""

    decision: Literal["approved", "rejected"]
    review_note: str | None = Field(default=None, max_length=1000)


class PatientAccessRequestRead(BaseModel):
    """Patient access request details for the requester or patient network managers."""

    id: UUID
    patient_id: UUID
    patient_name: str
    requester_user_id: UUID
    requester_name: str
    requester_email: EmailStr
    relationship_label: str
    status: PatientAccessRequestStatus
    reviewed_by_user_id: UUID | None = None
    reviewed_at: datetime | None = None
    review_note: str | None = None
    created_at: datetime


class PatientSharingInfo(BaseModel):
    """Share code and access requests visible to patient owners and network managers."""

    patient_id: UUID
    patient_name: str
    share_code: str
    access_requests: list[PatientAccessRequestRead] = Field(default_factory=list)


class CaregiverRelationshipCreate(BaseModel):
    """Assign an existing caregiver user to a patient."""

    caregiver_email: EmailStr
    relationship_label: str = Field(default="Family Contributor", min_length=2, max_length=100)
    permission_level: PermissionLevel = Field(default=PermissionLevel.CONTRIBUTOR)
    can_manage_memories: bool = True
    can_manage_consents: bool = False


class CaregiverRelationshipUpdate(BaseModel):
    """Modify caregiver permissions or relationship status."""

    relationship_label: str | None = Field(default=None, min_length=2, max_length=100)
    permission_level: PermissionLevel | None = None
    can_manage_memories: bool | None = None
    can_manage_consents: bool | None = None
    status: RelationshipStatus | None = None


class CaregiverRelationshipRead(BaseModel):
    """Caregiver-patient permission record."""

    id: UUID
    caregiver_id: UUID
    caregiver_user_id: UUID
    caregiver_name: str
    caregiver_email: EmailStr
    patient_id: UUID
    relationship_label: str
    permission_level: str
    can_manage_memories: bool
    can_manage_consents: bool
    status: str
    created_at: datetime
    updated_at: datetime


class FamilyMemberCreate(BaseModel):
    """Create a patient-scoped family member entry."""

    full_name: str = Field(min_length=1, max_length=200)
    relationship_to_patient: str = Field(min_length=1, max_length=100)
    bio: str | None = Field(default=None, max_length=1000)
    birth_year: int | None = Field(default=None, ge=1850, le=2100)


class FamilyMemberRead(BaseModel):
    """Family member response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    patient_id: UUID
    full_name: str
    relationship_to_patient: str
    bio: str | None = None
    birth_year: int | None = None
    created_at: datetime
    updated_at: datetime


class ConsentUpdate(BaseModel):
    """Update explicit patient consent for a given processing scope."""

    status: ConsentStatus
    notes: str | None = Field(default=None, max_length=1000)


class ConsentRecordRead(BaseModel):
    """Consent state response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    patient_id: UUID
    scope: ConsentScope | str
    status: str
    granted_by_user_id: UUID
    granted_at: datetime | None = None
    revoked_at: datetime | None = None
    notes: str | None = None
    updated_at: datetime


class AuditLogRead(BaseModel):
    """Immutable audit log entry response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    patient_id: UUID | None = None
    actor_user_id: UUID | None = None
    action: str
    resource_type: str
    resource_id: str | None = None
    status: str
    details: dict[str, Any]
    request_id: str | None = None
    created_at: datetime
