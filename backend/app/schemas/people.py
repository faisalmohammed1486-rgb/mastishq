"""Pydantic schemas for People Memory, enrollment, recognition, and threshold calibration."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import ConsentStatus, VerificationStatus
from app.schemas.memory import MemoryRead


class FamilyMemberPhotoRead(BaseModel):
    """Approved enrollment photograph metadata for a family member."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    family_member_id: UUID
    patient_id: UUID
    original_filename: str
    mime_type: str
    file_size_bytes: int
    is_approved: bool
    quality_score: float | None = None
    quality_notes: str | None = None
    created_at: datetime


class PersonProfileRead(BaseModel):
    """Complete enrolled family member directory profile."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    patient_id: UUID
    full_name: str
    relationship_to_patient: str
    bio: str | None = None
    birth_year: int | None = None
    enrollment_consent_status: str
    enrollment_consent_at: datetime | None = None
    enrolled_at: datetime | None = None
    verification_status: str
    verified_at: datetime | None = None
    embedding_count: int
    enrollment_photos: list[FamilyMemberPhotoRead] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class PersonEnrollmentConsentUpdate(BaseModel):
    """Update per-person biometric enrollment consent."""

    status: ConsentStatus
    notes: str | None = Field(default=None, max_length=500)


class PersonVerifyRequest(BaseModel):
    """Caregiver verification action on an enrolled person profile."""

    verification_status: VerificationStatus


class FaceQualityReport(BaseModel):
    """Image quality and detection diagnostics from the recognition pipeline."""

    passed: bool
    face_count: int
    quality_score: float
    brightness: float
    sharpness: float
    face_size_px: int
    issues: list[str] = Field(default_factory=list)


class RecognitionResponse(BaseModel):
    """Consent-aware face recognition result with non-proof safety notice."""

    status: Literal["recognized", "unknown", "uncertain", "poor_quality", "multiple_faces"]
    patient_id: UUID
    person: PersonProfileRead | None = None
    confidence: float | None = None
    threshold_used: float
    introduction: str
    safety_notice: str = Field(
        default=(
            "Assistive memory cue only. Visual recognition is probabilistic and is not "
            "proof of identity or trustworthiness."
        )
    )
    quality: FaceQualityReport
    relevant_memories: list[MemoryRead] = Field(default_factory=list)
    source_memory_ids: list[UUID] = Field(default_factory=list)
    frame_retained: bool = False


class ThresholdEvaluationRequest(BaseModel):
    """Genuine vs impostor similarity scores used to calibrate the confidence threshold."""

    genuine_scores: list[float] = Field(min_length=1)
    impostor_scores: list[float] = Field(min_length=1)
    candidate_thresholds: list[float] | None = None


class ThresholdEvaluationPoint(BaseModel):
    """FAR/FRR/F1 metrics at a single candidate similarity threshold."""

    threshold: float
    false_accept_rate: float
    false_reject_rate: float
    true_accept_rate: float
    accuracy: float
    f1_score: float


class ThresholdEvaluationResponse(BaseModel):
    """Calibration summary recommending the optimal threshold from genuine/impostor data."""

    recommended_threshold: float
    min_eer_gap: float
    evaluations: list[ThresholdEvaluationPoint]
