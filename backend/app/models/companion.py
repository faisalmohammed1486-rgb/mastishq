"""Daily Life Companion ORM models: Reminder/Routine, Schedule, Details, Acknowledgements."""

from datetime import date, datetime, time
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    Time,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import (
    ConsentStatus,
    NotificationStatus,
    OccurrenceStatus,
    RecurrenceFrequency,
    ReminderType,
)

if TYPE_CHECKING:
    from app.models.caregiver import Patient
    from app.models.memory import Memory


class Reminder(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Caregiver-authored routine, meal, hydration, activity, appointment, visit, or medication."""

    __tablename__ = "reminders"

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
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    reminder_type: Mapped[str] = mapped_column(
        String(32),
        default=ReminderType.ROUTINE.value,
        index=True,
        nullable=False,
    )
    scheduled_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    recurrence_rule: Mapped[str | None] = mapped_column(String(100), nullable=True)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_paused: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    grace_period_minutes: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    patient: Mapped["Patient"] = relationship("Patient", back_populates="reminders")
    schedules: Mapped[list["Schedule"]] = relationship(
        "Schedule",
        back_populates="reminder",
        cascade="all, delete-orphan",
    )
    medication_detail: Mapped["MedicationReminder | None"] = relationship(
        "MedicationReminder",
        back_populates="reminder",
        cascade="all, delete-orphan",
        uselist=False,
    )
    appointment_detail: Mapped["Appointment | None"] = relationship(
        "Appointment",
        back_populates="reminder",
        cascade="all, delete-orphan",
        uselist=False,
    )
    family_visit_detail: Mapped["FamilyVisit | None"] = relationship(
        "FamilyVisit",
        back_populates="reminder",
        cascade="all, delete-orphan",
        uselist=False,
    )
    acknowledgements: Mapped[list["Acknowledgement"]] = relationship(
        "Acknowledgement",
        back_populates="reminder",
        cascade="all, delete-orphan",
    )


# Routine reuses the Reminder model cleanly without duplicating tables.
Routine = Reminder


class Schedule(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Recurring or one-time schedule entry driving reminder execution in a patient's timezone."""

    __tablename__ = "companion_schedules"

    reminder_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("reminders.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    patient_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("patients.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    frequency: Mapped[str] = mapped_column(
        String(32),
        default=RecurrenceFrequency.DAILY.value,
        nullable=False,
    )
    time_of_day: Mapped[time] = mapped_column(Time, nullable=False)
    days_of_week: Mapped[list[int]] = mapped_column(JSON, default=list, nullable=False)
    specific_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", nullable=False)
    next_run_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=True,
    )
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    reminder: Mapped["Reminder"] = relationship("Reminder", back_populates="schedules")


class MedicationReminder(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Explicit caregiver-entered medication reminder details (never AI-prescribed)."""

    __tablename__ = "medication_reminders"

    reminder_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("reminders.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    patient_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("patients.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    entered_by_user_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    medication_name: Mapped[str] = mapped_column(String(200), nullable=False)
    caregiver_dosage_note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    caregiver_instructions: Mapped[str] = mapped_column(Text, nullable=False)

    reminder: Mapped["Reminder"] = relationship("Reminder", back_populates="medication_detail")


class Appointment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Caregiver-scheduled medical or personal appointment details."""

    __tablename__ = "appointments"

    reminder_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("reminders.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    patient_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("patients.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    provider_or_location: Mapped[str] = mapped_column(String(255), nullable=False)
    appointment_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    reminder: Mapped["Reminder"] = relationship("Reminder", back_populates="appointment_detail")


class FamilyVisit(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Scheduled visit by a family member or friend."""

    __tablename__ = "family_visits"

    reminder_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("reminders.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    patient_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("patients.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    family_member_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("family_members.id", ondelete="SET NULL"),
        nullable=True,
    )
    visitor_name: Mapped[str] = mapped_column(String(200), nullable=False)
    relationship_label: Mapped[str | None] = mapped_column(String(100), nullable=True)
    visit_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    reminder: Mapped["Reminder"] = relationship("Reminder", back_populates="family_visit_detail")


class Acknowledgement(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Tracks a single scheduled reminder occurrence, snoozing, acknowledgement, or miss."""

    __tablename__ = "acknowledgements"

    reminder_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("reminders.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    patient_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("patients.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    scheduled_for: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        default=OccurrenceStatus.DUE.value,
        index=True,
        nullable=False,
    )
    snoozed_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    snooze_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acknowledged_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)

    reminder: Mapped["Reminder"] = relationship("Reminder", back_populates="acknowledgements")


class CaregiverNotification(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Alert generated for caregivers (for example when a reminder is missed)."""

    __tablename__ = "caregiver_notifications"

    patient_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("patients.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    reminder_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("reminders.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    acknowledgement_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("acknowledgements.id", ondelete="SET NULL"),
        nullable=True,
    )
    recipient_user_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    notification_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    delivery_channel: Mapped[str] = mapped_column(String(32), default="in_app", nullable=False)
    delivery_status: Mapped[str] = mapped_column(
        String(32),
        default=NotificationStatus.SENT.value,
        index=True,
        nullable=False,
    )
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class VoiceRecording(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Metadata for familiar family voice messages stored in object storage."""

    __tablename__ = "voice_recordings"

    patient_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("patients.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    memory_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("memories.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    recorded_by_user_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    transcript: Mapped[str | None] = mapped_column(Text, nullable=True)
    storage_key: Mapped[str] = mapped_column(String(512), unique=True, nullable=False)
    original_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    consent_status: Mapped[str] = mapped_column(
        String(32),
        default=ConsentStatus.GRANTED.value,
        index=True,
        nullable=False,
    )

    # Phase 08 — Familiar Voice Messages management fields
    family_member_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("family_members.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    is_available: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False, index=True
    )
    scheduled_playback_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Explicit consent acknowledgement checkbox at upload time
    consent_acknowledged: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    consent_revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    consent_revoked_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    patient: Mapped["Patient"] = relationship("Patient", back_populates="voice_recordings")
    memory: Mapped["Memory | None"] = relationship("Memory", back_populates="voice_messages")
