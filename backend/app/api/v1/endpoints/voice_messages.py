"""Phase 08 — Familiar Voice Messages API endpoints.

All audio is served through authorized endpoints only;
raw storage paths are never exposed.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db, get_storage
from app.models.user import User
from app.repositories.storage import LocalObjectStorage
from app.schemas.voice_messages import (
    VoiceMessageListResponse,
    VoiceMessageRead,
    VoiceMessageUpdate,
)
from app.services.voice_message_service import FamiliarVoiceService

router = APIRouter(tags=["Familiar Voice Messages"])


# ---------------------------------------------------------------------------
# Dependency
# ---------------------------------------------------------------------------


def _voice_svc(
    db: Annotated[Session, Depends(get_db)],
    storage: Annotated[LocalObjectStorage, Depends(get_storage)],
) -> FamiliarVoiceService:
    return FamiliarVoiceService(db=db, storage=storage)


# ---------------------------------------------------------------------------
# Upload
# ---------------------------------------------------------------------------


@router.post(
    "/patients/{patient_id}/voice-messages",
    response_model=VoiceMessageRead,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a familiar voice message",
    description=(
        "An authorized caregiver or family member records and uploads a voluntary "
        "voice message for the patient. Consent must be explicitly acknowledged."
    ),
)
async def upload_voice_message(
    patient_id: UUID,
    audio: Annotated[UploadFile, File(description="Audio file (WAV, WebM, MP3, OGG, M4A)")],
    title: Annotated[str, Form(min_length=1, max_length=255)],
    consent_acknowledged: Annotated[
        bool,
        Form(
            description=(
                "Must be true. Confirms voluntary contribution and consent "
                "to store and play this recording for the named patient."
            )
        ),
    ],
    description: Annotated[str | None, Form(max_length=2000)] = None,
    memory_id: Annotated[UUID | None, Form()] = None,
    family_member_id: Annotated[UUID | None, Form()] = None,
    scheduled_playback_at: Annotated[str | None, Form()] = None,
    current_user: Annotated[User, Depends(get_current_user)] = ...,
    service: Annotated[FamiliarVoiceService, Depends(_voice_svc)] = ...,
) -> VoiceMessageRead:
    from datetime import datetime

    audio_bytes = await audio.read()
    mime = audio.content_type or "application/octet-stream"
    sched = None
    if scheduled_playback_at:
        sched = datetime.fromisoformat(scheduled_playback_at)

    return service.upload(
        user=current_user,
        patient_id=patient_id,
        audio_bytes=audio_bytes,
        mime_type=mime,
        filename=audio.filename or "voice.webm",
        title=title,
        description=description,
        consent_acknowledged=consent_acknowledged,
        memory_id=memory_id,
        family_member_id=family_member_id,
        scheduled_playback_at=sched,
    )


# ---------------------------------------------------------------------------
# List
# ---------------------------------------------------------------------------


@router.get(
    "/patients/{patient_id}/voice-messages",
    response_model=VoiceMessageListResponse,
    summary="List familiar voice messages",
)
def list_voice_messages(
    patient_id: UUID,
    available_only: bool = False,
    current_user: Annotated[User, Depends(get_current_user)] = ...,
    service: Annotated[FamiliarVoiceService, Depends(_voice_svc)] = ...,
) -> VoiceMessageListResponse:
    items = service.list_messages(
        user=current_user,
        patient_id=patient_id,
        available_only=available_only,
    )
    return VoiceMessageListResponse(items=items, total=len(items))


# ---------------------------------------------------------------------------
# Get single
# ---------------------------------------------------------------------------


@router.get(
    "/patients/{patient_id}/voice-messages/{voice_id}",
    response_model=VoiceMessageRead,
    summary="Get metadata for a single voice message",
)
def get_voice_message(
    patient_id: UUID,
    voice_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)] = ...,
    service: Annotated[FamiliarVoiceService, Depends(_voice_svc)] = ...,
) -> VoiceMessageRead:
    return service.get_message(
        user=current_user, patient_id=patient_id, voice_id=voice_id
    )


# ---------------------------------------------------------------------------
# Stream audio
# ---------------------------------------------------------------------------


@router.get(
    "/patients/{patient_id}/voice-messages/{voice_id}/audio",
    summary="Stream authorized voice message audio",
    responses={
        200: {"content": {"audio/*": {}}},
        403: {"description": "Not authorized or consent revoked"},
        404: {"description": "Voice message not found"},
    },
)
def get_voice_audio(
    patient_id: UUID,
    voice_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)] = ...,
    service: Annotated[FamiliarVoiceService, Depends(_voice_svc)] = ...,
) -> Response:
    recording, data = service.get_audio_bytes(
        user=current_user, patient_id=patient_id, voice_id=voice_id
    )
    return Response(
        content=data,
        media_type=recording.mime_type,
        headers={
            "Content-Disposition": (
                f'inline; filename="{recording.title}'
                f'.{recording.mime_type.split("/")[-1]}"'
            ),
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


# ---------------------------------------------------------------------------
# Update
# ---------------------------------------------------------------------------


@router.patch(
    "/patients/{patient_id}/voice-messages/{voice_id}",
    response_model=VoiceMessageRead,
    summary="Update voice message metadata",
)
def update_voice_message(
    patient_id: UUID,
    voice_id: UUID,
    payload: VoiceMessageUpdate,
    current_user: Annotated[User, Depends(get_current_user)] = ...,
    service: Annotated[FamiliarVoiceService, Depends(_voice_svc)] = ...,
) -> VoiceMessageRead:
    return service.update_message(
        user=current_user,
        patient_id=patient_id,
        voice_id=voice_id,
        payload=payload,
    )


# ---------------------------------------------------------------------------
# Revoke consent
# ---------------------------------------------------------------------------


@router.post(
    "/patients/{patient_id}/voice-messages/{voice_id}/revoke-consent",
    response_model=VoiceMessageRead,
    summary="Revoke consent for a voice recording",
    description=(
        "Marks the recording as consent-revoked and immediately makes it "
        "unavailable for patient playback. The audio file is retained until "
        "an explicit delete request is made."
    ),
)
def revoke_consent(
    patient_id: UUID,
    voice_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)] = ...,
    service: Annotated[FamiliarVoiceService, Depends(_voice_svc)] = ...,
) -> VoiceMessageRead:
    return service.revoke_consent(
        user=current_user, patient_id=patient_id, voice_id=voice_id
    )


# ---------------------------------------------------------------------------
# Delete
# ---------------------------------------------------------------------------


@router.delete(
    "/patients/{patient_id}/voice-messages/{voice_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Permanently delete a voice message",
    description=(
        "Removes the recording metadata and deletes the audio file from storage. "
        "This action is irreversible. Only caregivers and administrators may delete."
    ),
)
def delete_voice_message(
    patient_id: UUID,
    voice_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)] = ...,
    service: Annotated[FamiliarVoiceService, Depends(_voice_svc)] = ...,
) -> None:
    service.delete_message(
        user=current_user, patient_id=patient_id, voice_id=voice_id
    )
