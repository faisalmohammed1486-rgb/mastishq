"""Daily Life Companion endpoints for routines, schedules, reminders, and alerts."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import get_companion_service, get_current_user
from app.models import User
from app.models.enums import ReminderType
from app.schemas.companion import (
    AcknowledgeRequest,
    CaregiverNotificationRead,
    CompanionDashboardResponse,
    OccurrenceRead,
    ProcessRemindersResponse,
    ReminderCreate,
    ReminderRead,
    ReminderUpdate,
    SnoozeRequest,
)
from app.services.companion_service import CompanionService

router = APIRouter(prefix="/patients/{patient_id}/companion", tags=["Daily Life Companion"])


@router.get(
    "/dashboard",
    response_model=CompanionDashboardResponse,
    summary="Get patient-friendly Daily Life Companion dashboard",
)
async def get_companion_dashboard(
    patient_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    companion_service: Annotated[CompanionService, Depends(get_companion_service)],
    as_of: Annotated[datetime | None, Query()] = None,
) -> CompanionDashboardResponse:
    """Return local date/time, today's activities, appointments, visits, and active reminder."""
    return companion_service.get_dashboard(
        user=current_user,
        patient_id=patient_id,
        as_of=as_of,
    )


@router.get("/reminders", response_model=list[ReminderRead], summary="List patient reminders")
async def list_reminders(
    patient_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    companion_service: Annotated[CompanionService, Depends(get_companion_service)],
    reminder_type: Annotated[ReminderType | None, Query()] = None,
    include_paused: Annotated[bool, Query()] = True,
) -> list[ReminderRead]:
    """List routines, meals, hydration, appointments, visits, and caregiver medication reminders."""
    rows = companion_service.list_reminders(
        user=current_user,
        patient_id=patient_id,
        reminder_type=reminder_type,
        include_paused=include_paused,
    )
    return [ReminderRead.model_validate(r) for r in rows]


@router.post(
    "/reminders",
    response_model=ReminderRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a routine, meal, hydration, appointment, visit, or medication reminder",
)
async def create_reminder(
    patient_id: UUID,
    payload: ReminderCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    companion_service: Annotated[CompanionService, Depends(get_companion_service)],
) -> ReminderRead:
    """Create a caregiver-authored reminder and schedule."""
    reminder = companion_service.create_reminder(
        user=current_user,
        patient_id=patient_id,
        payload=payload,
    )
    return ReminderRead.model_validate(reminder)


@router.patch(
    "/reminders/{reminder_id}",
    response_model=ReminderRead,
    summary="Update, pause, or resume a reminder",
)
async def update_reminder(
    patient_id: UUID,
    reminder_id: UUID,
    payload: ReminderUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    companion_service: Annotated[CompanionService, Depends(get_companion_service)],
) -> ReminderRead:
    """Edit reminder schedule, instructions, or pause state."""
    reminder = companion_service.update_reminder(
        user=current_user,
        patient_id=patient_id,
        reminder_id=reminder_id,
        payload=payload,
    )
    return ReminderRead.model_validate(reminder)


@router.delete(
    "/reminders/{reminder_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a reminder",
)
async def delete_reminder(
    patient_id: UUID,
    reminder_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    companion_service: Annotated[CompanionService, Depends(get_companion_service)],
) -> None:
    """Delete a reminder and its schedule."""
    companion_service.delete_reminder(
        user=current_user,
        patient_id=patient_id,
        reminder_id=reminder_id,
    )


@router.post(
    "/process",
    response_model=ProcessRemindersResponse,
    summary="Process due schedules and detect missed reminders",
)
async def process_reminders(
    patient_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    companion_service: Annotated[CompanionService, Depends(get_companion_service)],
    as_of: Annotated[datetime | None, Query()] = None,
) -> ProcessRemindersResponse:
    """Trigger reminder processing and caregiver missed-reminder notifications."""
    return companion_service.process_due_reminders(
        user=current_user,
        patient_id=patient_id,
        as_of=as_of,
    )


@router.get("/history", response_model=list[OccurrenceRead], summary="List reminder history")
async def list_reminder_history(
    patient_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    companion_service: Annotated[CompanionService, Depends(get_companion_service)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[OccurrenceRead]:
    """Return chronological reminder occurrence and acknowledgement history."""
    return companion_service.list_history(
        user=current_user,
        patient_id=patient_id,
        limit=limit,
    )


@router.post(
    "/occurrences/{occurrence_id}/snooze",
    response_model=OccurrenceRead,
    summary="Snooze a reminder occurrence",
)
async def snooze_occurrence(
    patient_id: UUID,
    occurrence_id: UUID,
    payload: SnoozeRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    companion_service: Annotated[CompanionService, Depends(get_companion_service)],
) -> OccurrenceRead:
    """Snooze an open reminder occurrence."""
    return companion_service.snooze_occurrence(
        user=current_user,
        patient_id=patient_id,
        occurrence_id=occurrence_id,
        minutes=payload.minutes,
    )


@router.post(
    "/occurrences/{occurrence_id}/acknowledge",
    response_model=OccurrenceRead,
    summary="Acknowledge viewing a reminder occurrence",
)
async def acknowledge_occurrence(
    patient_id: UUID,
    occurrence_id: UUID,
    payload: AcknowledgeRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    companion_service: Annotated[CompanionService, Depends(get_companion_service)],
) -> OccurrenceRead:
    """Record acknowledgement (non-proof that the activity occurred)."""
    return companion_service.acknowledge_occurrence(
        user=current_user,
        patient_id=patient_id,
        occurrence_id=occurrence_id,
        note=payload.note,
    )


@router.get(
    "/notifications",
    response_model=list[CaregiverNotificationRead],
    summary="List caregiver notifications",
)
async def list_notifications(
    patient_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    companion_service: Annotated[CompanionService, Depends(get_companion_service)],
) -> list[CaregiverNotificationRead]:
    """List caregiver alerts for missed or escalated reminders."""
    return companion_service.list_notifications(
        user=current_user,
        patient_id=patient_id,
    )


@router.post(
    "/notifications/{notification_id}/read",
    response_model=CaregiverNotificationRead,
    summary="Mark a caregiver notification as read",
)
async def mark_notification_read(
    patient_id: UUID,
    notification_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    companion_service: Annotated[CompanionService, Depends(get_companion_service)],
) -> CaregiverNotificationRead:
    """Mark a caregiver notification read."""
    return companion_service.mark_notification_read(
        user=current_user,
        patient_id=patient_id,
        notification_id=notification_id,
    )
