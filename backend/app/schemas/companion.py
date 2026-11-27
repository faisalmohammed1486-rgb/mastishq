"""Pydantic schemas for Daily Life Companion routines, schedules, reminders, and alerts."""

from datetime import date, datetime, time
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import RecurrenceFrequency, ReminderType


class ScheduleInput(BaseModel):
    """Recurring or one-time schedule specification in the reminder's timezone."""

    frequency: RecurrenceFrequency = RecurrenceFrequency.DAILY
    time_of_day: time
    days_of_week: list[int] = Field(default_factory=list)
    specific_date: date | None = None


class ScheduleRead(BaseModel):
    """Stored schedule metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    frequency: str
    time_of_day: time
    days_of_week: list[int]
    specific_date: date | None = None
    timezone: str
    next_run_at: datetime | None = None
    last_run_at: datetime | None = None


class MedicationDetailInput(BaseModel):
    """Explicit caregiver-entered medication reminder details."""

    medication_name: str = Field(min_length=1, max_length=200)
    caregiver_dosage_note: str | None = Field(default=None, max_length=255)
    caregiver_instructions: str = Field(min_length=3, max_length=2000)


class MedicationDetailRead(BaseModel):
    """Stored caregiver-entered medication reminder details."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    medication_name: str
    caregiver_dosage_note: str | None = None
    caregiver_instructions: str


class AppointmentDetailInput(BaseModel):
    """Appointment details."""

    provider_or_location: str = Field(min_length=2, max_length=255)
    appointment_at: datetime
    notes: str | None = Field(default=None, max_length=1000)


class AppointmentDetailRead(BaseModel):
    """Stored appointment metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    provider_or_location: str
    appointment_at: datetime
    notes: str | None = None


class FamilyVisitDetailInput(BaseModel):
    """Family visit details."""

    visitor_name: str = Field(min_length=1, max_length=200)
    relationship_label: str | None = Field(default=None, max_length=100)
    family_member_id: UUID | None = None
    visit_at: datetime
    notes: str | None = Field(default=None, max_length=1000)


class FamilyVisitDetailRead(BaseModel):
    """Stored family visit metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    visitor_name: str
    relationship_label: str | None = None
    family_member_id: UUID | None = None
    visit_at: datetime
    notes: str | None = None


class ReminderCreate(BaseModel):
    """Caregiver payload for creating a routine, meal, hydration, medication, or visit reminder."""

    title: str = Field(min_length=2, max_length=255)
    instructions: str | None = Field(default=None, max_length=2000)
    reminder_type: ReminderType = ReminderType.ROUTINE
    timezone: str = Field(default="UTC", min_length=1, max_length=64)
    grace_period_minutes: int = Field(default=30, ge=5, le=240)
    start_date: date | None = None
    end_date: date | None = None
    schedule: ScheduleInput
    medication_detail: MedicationDetailInput | None = None
    appointment_detail: AppointmentDetailInput | None = None
    family_visit_detail: FamilyVisitDetailInput | None = None


class ReminderUpdate(BaseModel):
    """Partial update payload to edit, pause, or resume a reminder."""

    title: str | None = Field(default=None, min_length=2, max_length=255)
    instructions: str | None = Field(default=None, max_length=2000)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    grace_period_minutes: int | None = Field(default=None, ge=5, le=240)
    is_active: bool | None = None
    is_paused: bool | None = None
    schedule: ScheduleInput | None = None
    medication_detail: MedicationDetailInput | None = None


class ReminderRead(BaseModel):
    """Complete companion reminder record."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    patient_id: UUID
    title: str
    instructions: str | None = None
    reminder_type: str
    timezone: str
    is_active: bool
    is_paused: bool
    grace_period_minutes: int
    start_date: date | None = None
    end_date: date | None = None
    schedules: list[ScheduleRead] = Field(default_factory=list)
    medication_detail: MedicationDetailRead | None = None
    appointment_detail: AppointmentDetailRead | None = None
    family_visit_detail: FamilyVisitDetailRead | None = None
    created_at: datetime
    updated_at: datetime


class OccurrenceRead(BaseModel):
    """Single reminder occurrence in the patient's daily feed or history."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    reminder_id: UUID
    patient_id: UUID
    scheduled_for: datetime
    status: str
    snoozed_until: datetime | None = None
    snooze_count: int
    acknowledged_at: datetime | None = None
    note: str | None = None
    reminder_title: str = ""
    reminder_type: str = ""
    instructions: str | None = None
    medication_detail: MedicationDetailRead | None = None
    acknowledgement_disclaimer: str = (
        "Acknowledgement records that the reminder was viewed, not proof that an activity "
        "or medication was completed."
    )


class SnoozeRequest(BaseModel):
    """Snooze duration request."""

    minutes: int = Field(default=15, ge=5, le=120)


class AcknowledgeRequest(BaseModel):
    """Optional acknowledgement note."""

    note: str | None = Field(default=None, max_length=500)


class CaregiverNotificationRead(BaseModel):
    """Caregiver notification record."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    patient_id: UUID
    reminder_id: UUID
    acknowledgement_id: UUID | None = None
    notification_type: str
    title: str
    message: str
    delivery_channel: str
    delivery_status: str
    delivered_at: datetime | None = None
    read_at: datetime | None = None
    created_at: datetime


class ProcessRemindersResponse(BaseModel):
    """Summary of a scheduled reminder processing cycle."""

    patient_id: UUID
    processed_at: datetime
    due_created_count: int
    missed_marked_count: int
    notifications_sent_count: int


class CompanionDashboardResponse(BaseModel):
    """Patient-friendly Daily Life Companion dashboard snapshot."""

    patient_id: UUID
    patient_display_name: str
    timezone: str
    current_local_datetime: str
    current_reminder: OccurrenceRead | None = None
    todays_activities: list[ReminderRead] = Field(default_factory=list)
    upcoming_appointments: list[ReminderRead] = Field(default_factory=list)
    upcoming_visits: list[ReminderRead] = Field(default_factory=list)
    unread_notifications_count: int = 0
