"""Memory, MemoryCategory, and MemoryImage ORM models."""

from datetime import date, datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import ConsentStatus, ContributionStage, SyncStatus, VerificationStatus

if TYPE_CHECKING:
    from app.models.caregiver import FamilyMember, Patient
    from app.models.companion import VoiceRecording
    from app.models.user import User

memory_family_members = Table(
    "memory_family_members",
    Base.metadata,
    Column(
        "memory_id",
        Uuid,
        ForeignKey("memories.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "family_member_id",
        Uuid,
        ForeignKey("family_members.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)

memory_image_family_members = Table(
    "memory_image_family_members",
    Base.metadata,
    Column(
        "memory_image_id",
        Uuid,
        ForeignKey("memory_images.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "family_member_id",
        Uuid,
        ForeignKey("family_members.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class MemoryCategory(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Categorization taxonomy for personal life memories."""

    __tablename__ = "memory_categories"

    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_system: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    memories: Mapped[list["Memory"]] = relationship("Memory", back_populates="category")


class Memory(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Core patient-scoped personal memory record synchronized with Qdrant."""

    __tablename__ = "memories"
    __table_args__ = (
        Index("ix_memories_patient_category", "patient_id", "category_id"),
        Index("ix_memories_patient_event_date", "patient_id", "event_date"),
        Index("ix_memories_patient_event_year", "patient_id", "event_year"),
        Index("ix_memories_patient_verification", "patient_id", "verification_status"),
    )

    patient_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("patients.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    contributor_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    category_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("memory_categories.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    event_date: Mapped[date | None] = mapped_column(Date, index=True, nullable=True)
    event_year: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)
    date_precision: Mapped[str] = mapped_column(
        String(32),
        default="unknown",
        nullable=False,
    )
    approximate_date_label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    event_group: Mapped[str | None] = mapped_column(String(120), index=True, nullable=True)
    related_people_names: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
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
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    workflow_stage: Mapped[str] = mapped_column(
        String(32),
        default=ContributionStage.APPROVED.value,
        index=True,
        nullable=False,
    )
    submitted_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    consent_status: Mapped[str] = mapped_column(
        String(32),
        default=ConsentStatus.GRANTED.value,
        index=True,
        nullable=False,
    )
    qdrant_point_id: Mapped[UUID | None] = mapped_column(Uuid, index=True, nullable=True)
    sync_status: Mapped[str] = mapped_column(
        String(32),
        default=SyncStatus.PENDING.value,
        index=True,
        nullable=False,
    )

    patient: Mapped["Patient"] = relationship("Patient", back_populates="memories")
    contributor: Mapped["User"] = relationship("User", foreign_keys=[contributor_id])
    verified_by: Mapped["User | None"] = relationship("User", foreign_keys=[verified_by_user_id])
    category: Mapped["MemoryCategory"] = relationship("MemoryCategory", back_populates="memories")
    images: Mapped[list["MemoryImage"]] = relationship(
        "MemoryImage",
        back_populates="memory",
        cascade="all, delete-orphan",
    )
    related_family_members: Mapped[list["FamilyMember"]] = relationship(
        "FamilyMember",
        secondary=memory_family_members,
        back_populates="memories",
    )
    voice_messages: Mapped[list["VoiceRecording"]] = relationship(
        "VoiceRecording",
        back_populates="memory",
        cascade="all, delete-orphan",
    )


class MemoryImage(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Patient-isolated metadata for photographs attached to or linkable with memories."""

    __tablename__ = "memory_images"

    memory_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("memories.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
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
    caption: Mapped[str | None] = mapped_column(String(255), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    taken_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    taken_date_label: Mapped[str | None] = mapped_column(String(120), nullable=True)

    memory: Mapped["Memory | None"] = relationship("Memory", back_populates="images")
    tagged_family_members: Mapped[list["FamilyMember"]] = relationship(
        "FamilyMember",
        secondary=memory_image_family_members,
    )
