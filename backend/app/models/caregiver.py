"""Patient, Caregiver, CaregiverPatientRelationship, and FamilyMember ORM models."""

import secrets
from datetime import date, datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import (
    ConsentStatus,
    InvitationStatus,
    PatientAccessRequestStatus,
    PermissionLevel,
    RelationshipStatus,
    VerificationStatus,
)

if TYPE_CHECKING:
    from app.models.companion import Reminder, VoiceRecording
    from app.models.conversation import ConversationSession
    from app.models.governance import ConsentRecord
    from app.models.memory import Memory
    from app.models.user import User


def _new_patient_share_code() -> str:
    """Create a permanent, non-sequential code used only to request patient access."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    value = "".join(secrets.choice(alphabet) for _ in range(16))
    return f"MSH-{value[:4]}-{value[4:8]}-{value[8:12]}-{value[12:]}"


class Patient(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Patient profile serving as the primary tenant isolation boundary."""

    __tablename__ = "patients"

    user_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        unique=True,
        index=True,
        nullable=True,
    )
    created_by_user_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    share_code: Mapped[str] = mapped_column(
        String(32),
        unique=True,
        index=True,
        default=_new_patient_share_code,
        nullable=False,
    )
    preferred_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    language_preference: Mapped[str] = mapped_column(String(32), default="en", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    user: Mapped["User | None"] = relationship(
        "User",
        back_populates="patient_profile",
        foreign_keys=[user_id],
    )
    created_by: Mapped["User"] = relationship("User", foreign_keys=[created_by_user_id])
    caregiver_relationships: Mapped[list["CaregiverPatientRelationship"]] = relationship(
        "CaregiverPatientRelationship",
        back_populates="patient",
        cascade="all, delete-orphan",
    )
    family_members: Mapped[list["FamilyMember"]] = relationship(
        "FamilyMember",
        back_populates="patient",
        cascade="all, delete-orphan",
    )
    memories: Mapped[list["Memory"]] = relationship(
        "Memory",
        back_populates="patient",
        cascade="all, delete-orphan",
    )
    consent_records: Mapped[list["ConsentRecord"]] = relationship(
        "ConsentRecord",
        back_populates="patient",
        cascade="all, delete-orphan",
    )
    reminders: Mapped[list["Reminder"]] = relationship(
        "Reminder",
        back_populates="patient",
        cascade="all, delete-orphan",
    )
    voice_recordings: Mapped[list["VoiceRecording"]] = relationship(
        "VoiceRecording",
        back_populates="patient",
        cascade="all, delete-orphan",
    )
    conversation_sessions: Mapped[list["ConversationSession"]] = relationship(
        "ConversationSession",
        back_populates="patient",
        cascade="all, delete-orphan",
    )


class Caregiver(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Caregiver profile linked 1:1 with a User account."""

    __tablename__ = "caregivers"

    user_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    phone_number: Mapped[str | None] = mapped_column(String(40), nullable=True)
    relationship_title: Mapped[str | None] = mapped_column(String(100), nullable=True)
    organization: Mapped[str | None] = mapped_column(String(150), nullable=True)

    user: Mapped["User"] = relationship("User", back_populates="caregiver_profile")
    patient_relationships: Mapped[list["CaregiverPatientRelationship"]] = relationship(
        "CaregiverPatientRelationship",
        back_populates="caregiver",
        cascade="all, delete-orphan",
    )


class CaregiverPatientRelationship(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Authorized mapping between a Caregiver and a Patient with explicit permissions."""

    __tablename__ = "caregiver_patient_relationships"
    __table_args__ = (
        UniqueConstraint("caregiver_id", "patient_id", name="uq_caregiver_patient"),
    )

    caregiver_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("caregivers.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    patient_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("patients.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    relationship_label: Mapped[str] = mapped_column(
        String(100),
        default="Caregiver",
        nullable=False,
    )
    permission_level: Mapped[str] = mapped_column(
        String(32),
        default=PermissionLevel.CONTRIBUTOR.value,
        nullable=False,
    )
    can_manage_memories: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    can_manage_consents: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        default=RelationshipStatus.ACTIVE.value,
        index=True,
        nullable=False,
    )
    granted_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    caregiver: Mapped["Caregiver"] = relationship(
        "Caregiver",
        back_populates="patient_relationships",
    )
    patient: Mapped["Patient"] = relationship(
        "Patient",
        back_populates="caregiver_relationships",
    )


class CaregiverInvitation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Expiring invitation granting a caregiver role/permissions upon acceptance."""

    __tablename__ = "caregiver_invitations"

    patient_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("patients.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    invited_by_user_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    invitee_email: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    invitee_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    relationship_label: Mapped[str] = mapped_column(
        String(100),
        default="Family Contributor",
        nullable=False,
    )
    permission_level: Mapped[str] = mapped_column(
        String(32),
        default=PermissionLevel.CONTRIBUTOR.value,
        nullable=False,
    )
    can_manage_memories: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    can_manage_consents: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    token: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        default=InvitationStatus.PENDING.value,
        index=True,
        nullable=False,
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    accepted_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)

    patient: Mapped["Patient"] = relationship("Patient")
    invited_by: Mapped["User"] = relationship("User", foreign_keys=[invited_by_user_id])


class PatientAccessRequest(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Caregiver request to join a patient network using its permanent share code."""

    __tablename__ = "patient_access_requests"
    __table_args__ = (
        UniqueConstraint(
            "patient_id",
            "requester_user_id",
            name="uq_patient_access_requests_patient_requester",
        ),
    )

    patient_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("patients.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    requester_user_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    relationship_label: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        default=PatientAccessRequestStatus.PENDING.value,
        index=True,
        nullable=False,
    )
    reviewed_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    patient: Mapped["Patient"] = relationship("Patient")
    requester: Mapped["User"] = relationship("User", foreign_keys=[requester_user_id])
    reviewer: Mapped["User | None"] = relationship("User", foreign_keys=[reviewed_by_user_id])


class FamilyMember(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Important family member or acquaintance enrolled for a patient."""

    __tablename__ = "family_members"

    patient_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("patients.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    created_by_user_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    full_name: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    relationship_to_patient: Mapped[str] = mapped_column(String(100), nullable=False)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    birth_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    enrollment_consent_status: Mapped[str] = mapped_column(
        String(32),
        default=ConsentStatus.PENDING.value,
        index=True,
        nullable=False,
    )
    enrollment_consent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    enrolled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    verification_status: Mapped[str] = mapped_column(
        String(32),
        default=VerificationStatus.VERIFIED.value,
        index=True,
        nullable=False,
    )
    verified_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    embedding_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    patient: Mapped["Patient"] = relationship("Patient", back_populates="family_members")
    memories: Mapped[list["Memory"]] = relationship(
        "Memory",
        secondary="memory_family_members",
        back_populates="related_family_members",
    )
    enrollment_photos: Mapped[list["FamilyMemberPhoto"]] = relationship(
        "FamilyMemberPhoto",
        back_populates="family_member",
        cascade="all, delete-orphan",
    )
    face_embeddings: Mapped[list["FaceEmbeddingRecord"]] = relationship(
        "FaceEmbeddingRecord",
        back_populates="family_member",
        cascade="all, delete-orphan",
    )


class FamilyMemberPhoto(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Approved enrollment photograph stored for an enrolled family member."""

    __tablename__ = "family_member_photos"

    family_member_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("family_members.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    patient_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("patients.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    uploaded_by_user_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    storage_key: Mapped[str] = mapped_column(String(512), unique=True, nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    checksum_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    is_approved: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    quality_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    quality_notes: Mapped[str | None] = mapped_column(String(255), nullable=True)

    family_member: Mapped["FamilyMember"] = relationship(
        "FamilyMember",
        back_populates="enrollment_photos",
    )
    embedding: Mapped["FaceEmbeddingRecord | None"] = relationship(
        "FaceEmbeddingRecord",
        back_populates="photo",
        cascade="all, delete-orphan",
        uselist=False,
    )


class FaceEmbeddingRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Patient-isolated biometric face embedding synchronized with Qdrant."""

    __tablename__ = "face_embeddings"

    family_member_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("family_members.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    patient_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("patients.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    photo_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("family_member_photos.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    qdrant_point_id: Mapped[UUID | None] = mapped_column(Uuid, index=True, nullable=True)
    embedding_vector: Mapped[list[float]] = mapped_column(JSON, default=list, nullable=False)
    model_name: Mapped[str] = mapped_column(String(100), default="buffalo_l", nullable=False)
    det_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    quality_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True, nullable=False)

    family_member: Mapped["FamilyMember"] = relationship(
        "FamilyMember",
        back_populates="face_embeddings",
    )
    photo: Mapped["FamilyMemberPhoto"] = relationship(
        "FamilyMemberPhoto",
        back_populates="embedding",
    )
