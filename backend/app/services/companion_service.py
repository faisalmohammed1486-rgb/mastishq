"""Daily Life Companion routine scheduling, timezone recurrence, and reminder engine."""

from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import AppError
from app.models import (
    Acknowledgement,
    Appointment,
    CaregiverNotification,
    FamilyVisit,
    MedicationReminder,
    Reminder,
    Schedule,
    User,
)
from app.models.enums import (
    NotificationStatus,
    OccurrenceStatus,
    RecurrenceFrequency,
    ReminderType,
    UserRole,
)
from app.schemas.companion import (
    CaregiverNotificationRead,
    CompanionDashboardResponse,
    MedicationDetailRead,
    OccurrenceRead,
    ProcessRemindersResponse,
    ReminderCreate,
    ReminderRead,
    ReminderUpdate,
)
from app.services.audit_service import AuditService
from app.services.authorization_service import AuthorizationService
from app.services.notification_service import InAppNotificationDelivery, NotificationDeliveryPort


def validate_timezone(tz_name: str) -> ZoneInfo:
    """Validate an IANA timezone name and return its ZoneInfo."""
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError as exc:
        raise AppError(
            message=f"Unknown IANA timezone '{tz_name}'.",
            code="invalid_timezone",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        ) from exc


def compute_next_run_at(
    *,
    frequency: str,
    time_of_day: time,
    days_of_week: list[int],
    specific_date: date | None,
    timezone_name: str,
    after_utc: datetime,
    start_date: date | None = None,
    end_date: date | None = None,
) -> datetime | None:
    """Compute the next UTC trigger timestamp for a schedule in the patient's timezone."""
    tz = validate_timezone(timezone_name)
    ref_utc = after_utc if after_utc.tzinfo is not None else after_utc.replace(tzinfo=UTC)
    ref_local = ref_utc.astimezone(tz)

    if frequency == RecurrenceFrequency.ONCE.value:
        target_date = specific_date or ref_local.date()
        candidate_local = datetime.combine(target_date, time_of_day, tzinfo=tz)
        candidate_utc = candidate_local.astimezone(UTC)
        if candidate_utc < ref_utc:
            return None
        if start_date and target_date < start_date:
            return None
        if end_date and target_date > end_date:
            return None
        return candidate_utc

    allowed_days: set[int]
    if frequency == RecurrenceFrequency.WEEKDAYS.value:
        allowed_days = {0, 1, 2, 3, 4}
    elif frequency == RecurrenceFrequency.WEEKLY.value:
        allowed_days = {d for d in days_of_week if 0 <= d <= 6} or {ref_local.weekday()}
    else:
        allowed_days = {0, 1, 2, 3, 4, 5, 6}

    start_day = max(ref_local.date(), start_date) if start_date else ref_local.date()
    for offset in range(0, 366):
        day = start_day + timedelta(days=offset)
        if end_date and day > end_date:
            return None
        if day.weekday() not in allowed_days:
            continue
        candidate_local = datetime.combine(day, time_of_day, tzinfo=tz)
        candidate_utc = candidate_local.astimezone(UTC)
        if candidate_utc >= ref_utc:
            return candidate_utc
    return None


class CompanionService:
    """Manages routines, schedules, medication safety, reminder occurrences, and alerts."""

    def __init__(
        self,
        *,
        db: Session,
        notifier: NotificationDeliveryPort | None = None,
    ) -> None:
        self._db = db
        self._notifier: NotificationDeliveryPort = notifier or InAppNotificationDelivery()
        self._authz = AuthorizationService(db)
        self._audit = AuditService(db)

    def list_reminders(
        self,
        *,
        user: User,
        patient_id: UUID,
        reminder_type: ReminderType | None = None,
        include_paused: bool = True,
    ) -> list[Reminder]:
        """List caregiver-configured reminders for an authorized patient."""
        self._authz.resolve_patient_access(user=user, patient_id=patient_id, requirement="view")
        stmt = (
            select(Reminder)
            .options(
                joinedload(Reminder.schedules),
                joinedload(Reminder.medication_detail),
                joinedload(Reminder.appointment_detail),
                joinedload(Reminder.family_visit_detail),
            )
            .where(Reminder.patient_id == patient_id, Reminder.is_active.is_(True))
            .order_by(Reminder.scheduled_time.asc().nullslast(), Reminder.created_at.desc())
        )
        if reminder_type is not None:
            stmt = stmt.where(Reminder.reminder_type == reminder_type.value)
        if not include_paused:
            stmt = stmt.where(Reminder.is_paused.is_(False))
        return list(self._db.scalars(stmt).unique().all())

    def create_reminder(
        self,
        *,
        user: User,
        patient_id: UUID,
        payload: ReminderCreate,
        now_utc: datetime | None = None,
    ) -> Reminder:
        """Create a routine, meal, hydration, appointment, visit, or medication reminder."""
        self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="manage_memories"
        )
        validate_timezone(payload.timezone)

        if payload.reminder_type == ReminderType.MEDICATION and payload.medication_detail is None:
            raise AppError(
                message=(
                    "Medication reminders require explicit caregiver-entered medication_detail "
                    "(medication_name and caregiver_instructions)."
                ),
                code="medication_instructions_required",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )

        ref_now = now_utc or datetime.now(UTC)
        reminder = Reminder(
            patient_id=patient_id,
            created_by_user_id=user.id,
            title=payload.title.strip(),
            instructions=payload.instructions.strip() if payload.instructions else None,
            reminder_type=payload.reminder_type.value,
            scheduled_time=payload.schedule.time_of_day,
            recurrence_rule=payload.schedule.frequency.value,
            timezone=payload.timezone,
            is_active=True,
            is_paused=False,
            grace_period_minutes=payload.grace_period_minutes,
            start_date=payload.start_date,
            end_date=payload.end_date,
        )
        self._db.add(reminder)
        self._db.flush()

        next_run = compute_next_run_at(
            frequency=payload.schedule.frequency.value,
            time_of_day=payload.schedule.time_of_day,
            days_of_week=payload.schedule.days_of_week,
            specific_date=payload.schedule.specific_date,
            timezone_name=payload.timezone,
            after_utc=ref_now,
            start_date=payload.start_date,
            end_date=payload.end_date,
        )
        self._db.add(
            Schedule(
                reminder_id=reminder.id,
                patient_id=patient_id,
                frequency=payload.schedule.frequency.value,
                time_of_day=payload.schedule.time_of_day,
                days_of_week=sorted({d for d in payload.schedule.days_of_week if 0 <= d <= 6}),
                specific_date=payload.schedule.specific_date,
                timezone=payload.timezone,
                next_run_at=next_run,
            )
        )

        if payload.medication_detail is not None:
            self._db.add(
                MedicationReminder(
                    reminder_id=reminder.id,
                    patient_id=patient_id,
                    entered_by_user_id=user.id,
                    medication_name=payload.medication_detail.medication_name.strip(),
                    caregiver_dosage_note=(
                        payload.medication_detail.caregiver_dosage_note.strip()
                        if payload.medication_detail.caregiver_dosage_note
                        else None
                    ),
                    caregiver_instructions=payload.medication_detail.caregiver_instructions.strip(),
                )
            )

        if payload.appointment_detail is not None:
            self._db.add(
                Appointment(
                    reminder_id=reminder.id,
                    patient_id=patient_id,
                    provider_or_location=payload.appointment_detail.provider_or_location.strip(),
                    appointment_at=payload.appointment_detail.appointment_at,
                    notes=payload.appointment_detail.notes,
                )
            )

        if payload.family_visit_detail is not None:
            self._db.add(
                FamilyVisit(
                    reminder_id=reminder.id,
                    patient_id=patient_id,
                    family_member_id=payload.family_visit_detail.family_member_id,
                    visitor_name=payload.family_visit_detail.visitor_name.strip(),
                    relationship_label=payload.family_visit_detail.relationship_label,
                    visit_at=payload.family_visit_detail.visit_at,
                    notes=payload.family_visit_detail.notes,
                )
            )

        self._audit.record(
            action="companion.reminder_create",
            resource_type="reminder",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=reminder.id,
            details={"type": reminder.reminder_type, "timezone": reminder.timezone},
            commit=False,
        )
        self._db.commit()
        return self._load_reminder(patient_id, reminder.id)

    def update_reminder(
        self,
        *,
        user: User,
        patient_id: UUID,
        reminder_id: UUID,
        payload: ReminderUpdate,
        now_utc: datetime | None = None,
    ) -> Reminder:
        """Edit, pause, resume, or reschedule a caregiver-configured reminder."""
        self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="manage_memories"
        )
        reminder = self._load_reminder(patient_id, reminder_id)

        if payload.title is not None:
            reminder.title = payload.title.strip()
        if "instructions" in payload.model_fields_set:
            reminder.instructions = payload.instructions.strip() if payload.instructions else None
        if payload.timezone is not None:
            validate_timezone(payload.timezone)
            reminder.timezone = payload.timezone
        if payload.grace_period_minutes is not None:
            reminder.grace_period_minutes = payload.grace_period_minutes
        if payload.is_active is not None:
            reminder.is_active = payload.is_active
        if payload.is_paused is not None:
            reminder.is_paused = payload.is_paused

        if payload.medication_detail is not None:
            if reminder.medication_detail is None:
                self._db.add(
                    MedicationReminder(
                        reminder_id=reminder.id,
                        patient_id=patient_id,
                        entered_by_user_id=user.id,
                        medication_name=payload.medication_detail.medication_name.strip(),
                        caregiver_dosage_note=payload.medication_detail.caregiver_dosage_note,
                        caregiver_instructions=payload.medication_detail.caregiver_instructions.strip(),
                    )
                )
            else:
                reminder.medication_detail.medication_name = (
                    payload.medication_detail.medication_name.strip()
                )
                reminder.medication_detail.caregiver_dosage_note = (
                    payload.medication_detail.caregiver_dosage_note
                )
                reminder.medication_detail.caregiver_instructions = (
                    payload.medication_detail.caregiver_instructions.strip()
                )

        if payload.schedule is not None:
            reminder.scheduled_time = payload.schedule.time_of_day
            reminder.recurrence_rule = payload.schedule.frequency.value
            ref_now = now_utc or datetime.now(UTC)
            next_run = compute_next_run_at(
                frequency=payload.schedule.frequency.value,
                time_of_day=payload.schedule.time_of_day,
                days_of_week=payload.schedule.days_of_week,
                specific_date=payload.schedule.specific_date,
                timezone_name=reminder.timezone,
                after_utc=ref_now,
                start_date=reminder.start_date,
                end_date=reminder.end_date,
            )
            if reminder.schedules:
                sched = reminder.schedules[0]
                sched.frequency = payload.schedule.frequency.value
                sched.time_of_day = payload.schedule.time_of_day
                sched.days_of_week = payload.schedule.days_of_week
                sched.specific_date = payload.schedule.specific_date
                sched.timezone = reminder.timezone
                sched.next_run_at = next_run
            else:
                self._db.add(
                    Schedule(
                        reminder_id=reminder.id,
                        patient_id=patient_id,
                        frequency=payload.schedule.frequency.value,
                        time_of_day=payload.schedule.time_of_day,
                        days_of_week=payload.schedule.days_of_week,
                        specific_date=payload.schedule.specific_date,
                        timezone=reminder.timezone,
                        next_run_at=next_run,
                    )
                )

        self._db.add(reminder)
        self._audit.record(
            action="companion.reminder_update",
            resource_type="reminder",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=reminder.id,
            details={"is_paused": reminder.is_paused, "is_active": reminder.is_active},
            commit=False,
        )
        self._db.commit()
        return self._load_reminder(patient_id, reminder.id)

    def delete_reminder(self, *, user: User, patient_id: UUID, reminder_id: UUID) -> None:
        """Delete a caregiver-configured reminder."""
        self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="manage_memories"
        )
        reminder = self._load_reminder(patient_id, reminder_id)
        self._db.delete(reminder)
        self._audit.record(
            action="companion.reminder_delete",
            resource_type="reminder",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=reminder_id,
            commit=False,
        )
        self._db.commit()

    def process_due_reminders(
        self,
        *,
        user: User,
        patient_id: UUID,
        as_of: datetime | None = None,
    ) -> ProcessRemindersResponse:
        """Evaluate due schedules, advance next_run_at, mark missed items, and send alerts."""
        self._authz.resolve_patient_access(user=user, patient_id=patient_id, requirement="view")
        now_utc = as_of if as_of is not None else datetime.now(UTC)
        if now_utc.tzinfo is None:
            now_utc = now_utc.replace(tzinfo=UTC)

        due_created = 0
        missed_marked = 0
        notifications_sent = 0

        # 1) Create due occurrences for active, unpaused schedules
        schedules = list(
            self._db.scalars(
                select(Schedule)
                .join(Reminder, Schedule.reminder_id == Reminder.id)
                .where(
                    Schedule.patient_id == patient_id,
                    Reminder.is_active.is_(True),
                    Reminder.is_paused.is_(False),
                    Schedule.next_run_at.is_not(None),
                    Schedule.next_run_at <= now_utc,
                )
            ).all()
        )

        for sched in schedules:
            assert sched.next_run_at is not None
            scheduled_ts = (
                sched.next_run_at
                if sched.next_run_at.tzinfo is not None
                else sched.next_run_at.replace(tzinfo=UTC)
            )
            occ = Acknowledgement(
                reminder_id=sched.reminder_id,
                patient_id=patient_id,
                scheduled_for=scheduled_ts,
                status=OccurrenceStatus.DUE.value,
            )
            self._db.add(occ)
            sched.last_run_at = scheduled_ts

            reminder = self._load_reminder(patient_id, sched.reminder_id)
            if sched.frequency == RecurrenceFrequency.ONCE.value:
                sched.next_run_at = None
            else:
                sched.next_run_at = compute_next_run_at(
                    frequency=sched.frequency,
                    time_of_day=sched.time_of_day,
                    days_of_week=sched.days_of_week,
                    specific_date=sched.specific_date,
                    timezone_name=sched.timezone,
                    after_utc=scheduled_ts + timedelta(seconds=1),
                    start_date=reminder.start_date,
                    end_date=reminder.end_date,
                )
            self._db.add(sched)
            due_created += 1

        self._db.flush()

        # 2) Transition overdue DUE / expired SNOOZED occurrences to MISSED & notify caregiver
        open_occurrences = list(
            self._db.scalars(
                select(Acknowledgement)
                .options(joinedload(Acknowledgement.reminder))
                .where(
                    Acknowledgement.patient_id == patient_id,
                    Acknowledgement.status.in_(
                        [OccurrenceStatus.DUE.value, OccurrenceStatus.SNOOZED.value]
                    ),
                )
            ).all()
        )

        for occ in open_occurrences:
            grace = occ.reminder.grace_period_minutes if occ.reminder else 30
            base_deadline = (
                occ.snoozed_until
                if occ.status == OccurrenceStatus.SNOOZED.value and occ.snoozed_until is not None
                else occ.scheduled_for
            )
            if base_deadline.tzinfo is None:
                base_deadline = base_deadline.replace(tzinfo=UTC)

            if now_utc >= base_deadline + timedelta(minutes=grace):
                occ.status = OccurrenceStatus.MISSED.value
                self._db.add(occ)
                missed_marked += 1

                notif = CaregiverNotification(
                    patient_id=patient_id,
                    reminder_id=occ.reminder_id,
                    acknowledgement_id=occ.id,
                    notification_type="missed_reminder",
                    title=f"Missed Reminder: {occ.reminder.title if occ.reminder else 'Reminder'}",
                    message=(
                        f"Scheduled reminder '{occ.reminder.title if occ.reminder else ''}' "
                        f"was not acknowledged within {grace} minutes."
                    ),
                    delivery_status=NotificationStatus.PENDING.value,
                )
                self._notifier.deliver(notif)
                self._db.add(notif)
                notifications_sent += 1

        self._db.commit()
        return ProcessRemindersResponse(
            patient_id=patient_id,
            processed_at=now_utc,
            due_created_count=due_created,
            missed_marked_count=missed_marked,
            notifications_sent_count=notifications_sent,
        )

    def snooze_occurrence(
        self,
        *,
        user: User,
        patient_id: UUID,
        occurrence_id: UUID,
        minutes: int,
        now_utc: datetime | None = None,
    ) -> OccurrenceRead:
        """Snooze a due or active occurrence for N minutes."""
        self._authz.resolve_patient_access(user=user, patient_id=patient_id, requirement="view")
        occ = self._load_occurrence(patient_id, occurrence_id)
        if occ.status == OccurrenceStatus.ACKNOWLEDGED.value:
            raise AppError(
                message="Acknowledged reminders cannot be snoozed.",
                code="already_acknowledged",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        now = now_utc or datetime.now(UTC)
        occ.status = OccurrenceStatus.SNOOZED.value
        occ.snoozed_until = now + timedelta(minutes=minutes)
        occ.snooze_count += 1
        self._db.add(occ)
        self._audit.record(
            action="companion.occurrence_snooze",
            resource_type="acknowledgement",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=occ.id,
            details={"minutes": minutes, "snooze_count": occ.snooze_count},
            commit=False,
        )
        self._db.commit()
        return self._to_occurrence_read(self._load_occurrence(patient_id, occ.id))

    def acknowledge_occurrence(
        self,
        *,
        user: User,
        patient_id: UUID,
        occurrence_id: UUID,
        note: str | None = None,
        now_utc: datetime | None = None,
    ) -> OccurrenceRead:
        """Record that a patient or caregiver acknowledged viewing a reminder."""
        self._authz.resolve_patient_access(user=user, patient_id=patient_id, requirement="view")
        occ = self._load_occurrence(patient_id, occurrence_id)
        now = now_utc or datetime.now(UTC)
        occ.status = OccurrenceStatus.ACKNOWLEDGED.value
        occ.acknowledged_at = now
        occ.acknowledged_by_user_id = user.id
        occ.note = note.strip() if note else None

        self._db.add(occ)
        self._audit.record(
            action="companion.occurrence_acknowledge",
            resource_type="acknowledgement",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=occ.id,
            commit=False,
        )
        self._db.commit()
        return self._to_occurrence_read(self._load_occurrence(patient_id, occ.id))

    def get_dashboard(
        self,
        *,
        user: User,
        patient_id: UUID,
        as_of: datetime | None = None,
    ) -> CompanionDashboardResponse:
        """Build the patient-facing Daily Life Companion dashboard snapshot."""
        ctx = self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="view"
        )
        now_utc = as_of or datetime.now(UTC)
        reminders = self.list_reminders(
            user=user, patient_id=patient_id, include_paused=False
        )

        tz_name = reminders[0].timezone if reminders else "UTC"
        tz = validate_timezone(tz_name)
        local_now = now_utc.astimezone(tz)

        # Current due (or snoozed-and-ready) reminder
        open_occs = list(
            self._db.scalars(
                select(Acknowledgement)
                .options(
                    joinedload(Acknowledgement.reminder).joinedload(Reminder.medication_detail)
                )
                .where(
                    Acknowledgement.patient_id == patient_id,
                    Acknowledgement.status.in_(
                        [OccurrenceStatus.DUE.value, OccurrenceStatus.SNOOZED.value]
                    ),
                )
                .order_by(Acknowledgement.scheduled_for.asc())
            ).all()
        )
        current_occ: OccurrenceRead | None = None
        for occ in open_occs:
            if occ.status == OccurrenceStatus.DUE.value:
                current_occ = self._to_occurrence_read(occ)
                break
            if occ.snoozed_until is not None:
                su = (
                    occ.snoozed_until
                    if occ.snoozed_until.tzinfo is not None
                    else occ.snoozed_until.replace(tzinfo=UTC)
                )
                if su <= now_utc:
                    current_occ = self._to_occurrence_read(occ)
                    break

        todays_activities = [
            ReminderRead.model_validate(r)
            for r in reminders
            if r.reminder_type
            in {
                ReminderType.ROUTINE.value,
                ReminderType.MEAL.value,
                ReminderType.HYDRATION.value,
                ReminderType.ACTIVITY.value,
                ReminderType.MEDICATION.value,
            }
        ]
        upcoming_appointments = [
            ReminderRead.model_validate(r)
            for r in reminders
            if r.reminder_type == ReminderType.APPOINTMENT.value
        ]
        upcoming_visits = [
            ReminderRead.model_validate(r)
            for r in reminders
            if r.reminder_type == ReminderType.FAMILY_VISIT.value
        ]
        unread_count = len(
            self._db.scalars(
                select(CaregiverNotification.id).where(
                    CaregiverNotification.patient_id == patient_id,
                    CaregiverNotification.delivery_status != NotificationStatus.READ.value,
                )
            ).all()
        )

        return CompanionDashboardResponse(
            patient_id=patient_id,
            patient_display_name=ctx.patient.preferred_name or ctx.patient.display_name,
            timezone=tz_name,
            current_local_datetime=local_now.isoformat(),
            current_reminder=current_occ,
            todays_activities=todays_activities,
            upcoming_appointments=upcoming_appointments,
            upcoming_visits=upcoming_visits,
            unread_notifications_count=unread_count,
        )

    def list_history(
        self,
        *,
        user: User,
        patient_id: UUID,
        limit: int = 50,
    ) -> list[OccurrenceRead]:
        """List recent reminder occurrence history and acknowledgements."""
        self._authz.resolve_patient_access(user=user, patient_id=patient_id, requirement="view")
        rows = list(
            self._db.scalars(
                select(Acknowledgement)
                .options(
                    joinedload(Acknowledgement.reminder).joinedload(Reminder.medication_detail)
                )
                .where(Acknowledgement.patient_id == patient_id)
                .order_by(Acknowledgement.scheduled_for.desc())
                .limit(limit)
            ).all()
        )
        return [self._to_occurrence_read(occ) for occ in rows]

    def list_notifications(
        self,
        *,
        user: User,
        patient_id: UUID,
    ) -> list[CaregiverNotificationRead]:
        """List caregiver notifications for a patient."""
        self._authz.resolve_patient_access(user=user, patient_id=patient_id, requirement="view")
        rows = list(
            self._db.scalars(
                select(CaregiverNotification)
                .where(CaregiverNotification.patient_id == patient_id)
                .order_by(CaregiverNotification.created_at.desc())
                .limit(50)
            ).all()
        )
        return [CaregiverNotificationRead.model_validate(n) for n in rows]

    def mark_notification_read(
        self,
        *,
        user: User,
        patient_id: UUID,
        notification_id: UUID,
    ) -> CaregiverNotificationRead:
        """Mark a caregiver notification as read."""
        if user.role not in {UserRole.CAREGIVER.value, UserRole.ADMINISTRATOR.value}:
            raise AppError(
                message="Only caregivers or administrators can acknowledge caregiver alerts.",
                code="caregiver_role_required",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        self._authz.resolve_patient_access(user=user, patient_id=patient_id, requirement="view")
        notif = self._db.scalar(
            select(CaregiverNotification).where(
                CaregiverNotification.id == notification_id,
                CaregiverNotification.patient_id == patient_id,
            )
        )
        if notif is None:
            raise AppError(
                message="Notification not found.",
                code="notification_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        notif.delivery_status = NotificationStatus.READ.value
        notif.read_at = datetime.now(UTC)
        self._db.add(notif)
        self._db.commit()
        self._db.refresh(notif)
        return CaregiverNotificationRead.model_validate(notif)

    def _load_reminder(self, patient_id: UUID, reminder_id: UUID) -> Reminder:
        reminder = self._db.scalar(
            select(Reminder)
            .options(
                joinedload(Reminder.schedules),
                joinedload(Reminder.medication_detail),
                joinedload(Reminder.appointment_detail),
                joinedload(Reminder.family_visit_detail),
            )
            .where(Reminder.id == reminder_id, Reminder.patient_id == patient_id)
        )
        if reminder is None:
            raise AppError(
                message="Reminder not found.",
                code="reminder_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return reminder

    def _load_occurrence(self, patient_id: UUID, occurrence_id: UUID) -> Acknowledgement:
        occ = self._db.scalar(
            select(Acknowledgement)
            .options(joinedload(Acknowledgement.reminder).joinedload(Reminder.medication_detail))
            .where(Acknowledgement.id == occurrence_id, Acknowledgement.patient_id == patient_id)
        )
        if occ is None:
            raise AppError(
                message="Reminder occurrence not found.",
                code="occurrence_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return occ

    @staticmethod
    def _to_occurrence_read(occ: Acknowledgement) -> OccurrenceRead:
        reminder = occ.reminder
        med = (
            MedicationDetailRead.model_validate(reminder.medication_detail)
            if reminder and reminder.medication_detail
            else None
        )
        return OccurrenceRead(
            id=occ.id,
            reminder_id=occ.reminder_id,
            patient_id=occ.patient_id,
            scheduled_for=occ.scheduled_for,
            status=occ.status,
            snoozed_until=occ.snoozed_until,
            snooze_count=occ.snooze_count,
            acknowledged_at=occ.acknowledged_at,
            note=occ.note,
            reminder_title=reminder.title if reminder else "",
            reminder_type=reminder.reminder_type if reminder else "",
            instructions=reminder.instructions if reminder else None,
            medication_detail=med,
        )
