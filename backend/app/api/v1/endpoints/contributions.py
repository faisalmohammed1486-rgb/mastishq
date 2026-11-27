"""Caregiver Contribution Network, Invitations, Approval Workflow, and Voice endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status

from app.api.deps import get_contribution_service, get_current_user
from app.models import User
from app.models.enums import ContributionStage
from app.schemas.contribution import (
    CaregiverDashboardResponse,
    CaregiverInvitationCreate,
    CaregiverInvitationRead,
    ContributionCreate,
    ContributionRead,
    ContributionReviewRequest,
    ContributionUpdate,
    InvitationAcceptByTokenRequest,
    VoiceContributionRead,
)
from app.schemas.patient import CaregiverRelationshipRead
from app.services.contribution_service import CaregiverContributionService

router = APIRouter(tags=["Caregiver Contribution Network"])


@router.get(
    "/invitations/mine",
    response_model=list[CaregiverInvitationRead],
    summary="List invitations addressed to the currently authenticated user",
)
def list_my_invitations(
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CaregiverContributionService, Depends(get_contribution_service)],
) -> list[CaregiverInvitationRead]:
    """List pending and past caregiver invitations sent to the current user's email."""
    return service.list_my_invitations(user=current_user)


@router.post(
    "/invitations/accept-by-token",
    response_model=CaregiverInvitationRead,
    summary="Accept a caregiver invitation using its invitation token",
)
def accept_invitation_by_token(
    payload: InvitationAcceptByTokenRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CaregiverContributionService, Depends(get_contribution_service)],
) -> CaregiverInvitationRead:
    """Accept an invitation by token after verifying identity and expiration."""
    return service.accept_invitation(user=current_user, token=payload.token)


@router.post(
    "/invitations/{invitation_id}/accept",
    response_model=CaregiverInvitationRead,
    summary="Accept a caregiver invitation",
)
def accept_invitation(
    invitation_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CaregiverContributionService, Depends(get_contribution_service)],
) -> CaregiverInvitationRead:
    """Accept a pending, unexpired caregiver invitation by ID."""
    return service.accept_invitation(user=current_user, invitation_id=invitation_id)


@router.post(
    "/invitations/{invitation_id}/reject",
    response_model=CaregiverInvitationRead,
    summary="Reject a caregiver invitation",
)
def reject_invitation(
    invitation_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CaregiverContributionService, Depends(get_contribution_service)],
) -> CaregiverInvitationRead:
    """Decline a pending caregiver invitation."""
    return service.reject_invitation(user=current_user, invitation_id=invitation_id)


@router.get(
    "/patients/{patient_id}/invitations",
    response_model=list[CaregiverInvitationRead],
    summary="List caregiver invitations for a patient",
)
def list_patient_invitations(
    patient_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CaregiverContributionService, Depends(get_contribution_service)],
) -> list[CaregiverInvitationRead]:
    """List invitations issued for a patient."""
    return service.list_patient_invitations(user=current_user, patient_id=patient_id)


@router.post(
    "/patients/{patient_id}/invitations",
    response_model=CaregiverInvitationRead,
    status_code=status.HTTP_201_CREATED,
    summary="Invite a caregiver or family member to contribute to a patient",
)
def create_patient_invitation(
    patient_id: UUID,
    payload: CaregiverInvitationCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CaregiverContributionService, Depends(get_contribution_service)],
) -> CaregiverInvitationRead:
    """Create an expiring caregiver invitation with configured permission tier."""
    return service.create_invitation(
        user=current_user,
        patient_id=patient_id,
        payload=payload,
    )


@router.post(
    "/patients/{patient_id}/invitations/{invitation_id}/revoke",
    response_model=CaregiverInvitationRead,
    summary="Revoke a pending caregiver invitation",
)
def revoke_patient_invitation(
    patient_id: UUID,
    invitation_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CaregiverContributionService, Depends(get_contribution_service)],
) -> CaregiverInvitationRead:
    """Revoke an outstanding pending invitation."""
    return service.revoke_invitation(
        user=current_user,
        patient_id=patient_id,
        invitation_id=invitation_id,
    )


@router.post(
    "/patients/{patient_id}/caregivers/{relationship_id}/revoke",
    response_model=CaregiverRelationshipRead,
    summary="Revoke an active caregiver's access to a patient",
)
def revoke_caregiver_access(
    patient_id: UUID,
    relationship_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CaregiverContributionService, Depends(get_contribution_service)],
) -> CaregiverRelationshipRead:
    """Immediately revoke a caregiver relationship and audit the revocation."""
    return service.revoke_caregiver_access(
        user=current_user,
        patient_id=patient_id,
        relationship_id=relationship_id,
    )


@router.get(
    "/patients/{patient_id}/contributions/dashboard",
    response_model=CaregiverDashboardResponse,
    summary="Get the aggregated Caregiver Network dashboard for a patient",
)
def get_caregiver_dashboard(
    patient_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CaregiverContributionService, Depends(get_contribution_service)],
) -> CaregiverDashboardResponse:
    """Return family directory, caregiver permissions, queues, voice notes, and audit history."""
    return service.get_dashboard(user=current_user, patient_id=patient_id)


@router.get(
    "/patients/{patient_id}/contributions",
    response_model=list[ContributionRead],
    summary="List memory contributions filtered by workflow stage",
)
def list_contributions(
    patient_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CaregiverContributionService, Depends(get_contribution_service)],
    stage: Annotated[ContributionStage | None, Query()] = None,
) -> list[ContributionRead]:
    """List contributions scoped to a patient."""
    return service.list_contributions(user=current_user, patient_id=patient_id, stage=stage)


@router.post(
    "/patients/{patient_id}/contributions",
    response_model=ContributionRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a family memory contribution (Draft or Submitted)",
)
def create_contribution(
    patient_id: UUID,
    payload: ContributionCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CaregiverContributionService, Depends(get_contribution_service)],
) -> ContributionRead:
    """Create a family memory contribution in Draft or Submitted stage."""
    return service.create_contribution(
        user=current_user,
        patient_id=patient_id,
        payload=payload,
    )


@router.patch(
    "/patients/{patient_id}/contributions/{memory_id}",
    response_model=ContributionRead,
    summary="Edit a draft or rejected contribution prior to submission",
)
def update_contribution(
    patient_id: UUID,
    memory_id: UUID,
    payload: ContributionUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CaregiverContributionService, Depends(get_contribution_service)],
) -> ContributionRead:
    """Update draft/rejected contribution details."""
    return service.update_contribution(
        user=current_user,
        patient_id=patient_id,
        memory_id=memory_id,
        payload=payload,
    )


@router.post(
    "/patients/{patient_id}/contributions/{memory_id}/submit",
    response_model=ContributionRead,
    summary="Submit a draft or rejected contribution for review",
)
def submit_contribution(
    patient_id: UUID,
    memory_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CaregiverContributionService, Depends(get_contribution_service)],
) -> ContributionRead:
    """Transition contribution from Draft/Rejected -> Submitted."""
    return service.submit_contribution(
        user=current_user,
        patient_id=patient_id,
        memory_id=memory_id,
    )


@router.post(
    "/patients/{patient_id}/contributions/{memory_id}/begin-review",
    response_model=ContributionRead,
    summary="Move a submitted contribution into Pending Review",
)
def begin_contribution_review(
    patient_id: UUID,
    memory_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CaregiverContributionService, Depends(get_contribution_service)],
) -> ContributionRead:
    """Transition contribution from Submitted -> Pending Review."""
    return service.begin_review(
        user=current_user,
        patient_id=patient_id,
        memory_id=memory_id,
    )


@router.post(
    "/patients/{patient_id}/contributions/{memory_id}/review",
    response_model=ContributionRead,
    summary="Approve, reject, or mark a contribution pending review",
)
def review_contribution(
    patient_id: UUID,
    memory_id: UUID,
    payload: ContributionReviewRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CaregiverContributionService, Depends(get_contribution_service)],
) -> ContributionRead:
    """Approve or reject a submitted/pending-review contribution."""
    return service.review_contribution(
        user=current_user,
        patient_id=patient_id,
        memory_id=memory_id,
        payload=payload,
    )


@router.post(
    "/patients/{patient_id}/contributions/voice-messages",
    response_model=VoiceContributionRead,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a voluntary family voice message",
)
async def upload_voice_message(
    patient_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CaregiverContributionService, Depends(get_contribution_service)],
    audio: Annotated[UploadFile, File(...)],
    title: Annotated[str, Form()] = "Family Voice Message",
    transcript: Annotated[str | None, Form()] = None,
    memory_id: Annotated[UUID | None, Form()] = None,
    duration_seconds: Annotated[int | None, Form()] = None,
) -> VoiceContributionRead:
    """Store a voluntary voice message optionally linked to a memory contribution."""
    content = await audio.read()
    return service.upload_voice_message(
        user=current_user,
        patient_id=patient_id,
        title=title,
        content=content,
        filename=audio.filename or "voice.webm",
        mime_type=audio.content_type or "audio/webm",
        memory_id=memory_id,
        transcript=transcript,
        duration_seconds=duration_seconds,
    )


@router.get(
    "/patients/{patient_id}/contributions/voice-messages/{voice_id}/audio",
    summary="Stream an authorized voluntary family voice message",
)
def get_voice_message_audio(
    patient_id: UUID,
    voice_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[CaregiverContributionService, Depends(get_contribution_service)],
) -> Response:
    """Authorize patient access and return stored voice audio bytes."""
    voice, data = service.get_voice_message_content(
        user=current_user,
        patient_id=patient_id,
        voice_id=voice_id,
    )
    return Response(content=data, media_type=voice.mime_type)
