"""People Memory, face enrollment, recognition, consent, and calibration endpoints."""

from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, File, Response, UploadFile, status

from app.api.deps import get_current_user, get_memory_service, get_people_service
from app.core.exceptions import AppError
from app.models import User
from app.schemas.people import (
    PersonEnrollmentConsentUpdate,
    PersonProfileRead,
    RecognitionResponse,
    ThresholdEvaluationRequest,
    ThresholdEvaluationResponse,
)
from app.services.authorization_service import AuthorizationService
from app.services.face_calibration import evaluate_threshold_calibration
from app.services.memory_service import MemoryService
from app.services.people_service import PeopleMemoryService
from sqlalchemy.orm import Session

router = APIRouter(prefix="/patients/{patient_id}/people", tags=["People Memory"])


@router.get("", response_model=list[PersonProfileRead], summary="List family directory")
async def list_people(
    patient_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    people_service: Annotated[PeopleMemoryService, Depends(get_people_service)],
) -> list[PersonProfileRead]:
    """List family members and biometric enrollment status for a patient."""
    people = people_service.list_people(user=current_user, patient_id=patient_id)
    return [PersonProfileRead.model_validate(p, from_attributes=True) for p in people]


@router.get("/{person_id}", response_model=PersonProfileRead, summary="Get enrolled person profile")
async def get_person(
    patient_id: UUID,
    person_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    people_service: Annotated[PeopleMemoryService, Depends(get_people_service)],
) -> PersonProfileRead:
    """Retrieve a patient-scoped family member profile."""
    person = people_service.get_person(
        user=current_user, patient_id=patient_id, family_member_id=person_id
    )
    return PersonProfileRead.model_validate(person, from_attributes=True)


@router.put(
    "/{person_id}/consent",
    response_model=PersonProfileRead,
    summary="Grant or revoke per-person biometric enrollment consent",
)
async def update_person_enrollment_consent(
    patient_id: UUID,
    person_id: UUID,
    payload: PersonEnrollmentConsentUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    people_service: Annotated[PeopleMemoryService, Depends(get_people_service)],
) -> PersonProfileRead:
    """Update enrollment consent; revoking immediately purges biometric embeddings."""
    person = people_service.update_enrollment_consent(
        user=current_user,
        patient_id=patient_id,
        family_member_id=person_id,
        payload=payload,
    )
    return PersonProfileRead.model_validate(person, from_attributes=True)



@router.post(
    "/{person_id}/enroll",
    response_model=PersonProfileRead,
    status_code=status.HTTP_201_CREATED,
    summary="Enroll one or more photographs for a family member",
)
async def enroll_person_photos(
    patient_id: UUID,
    person_id: UUID,
    files: Annotated[list[UploadFile], File(...)],
    current_user: Annotated[User, Depends(get_current_user)],
    people_service: Annotated[PeopleMemoryService, Depends(get_people_service)],
) -> PersonProfileRead:
    """Validate photo quality, store approved images, and index face embeddings."""
    loaded_files: list[tuple[str, bytes, str]] = []
    for upload in files:
        content = await upload.read()
        loaded_files.append(
            (
                upload.filename or "enrollment.jpg",
                content,
                upload.content_type or "application/octet-stream",
            )
        )
    person = people_service.enroll_photos(
        user=current_user,
        patient_id=patient_id,
        family_member_id=person_id,
        files=loaded_files,
    )
    return PersonProfileRead.model_validate(person, from_attributes=True)


@router.post(
    "/{person_id}/enroll-from-photograph/{image_id}",
    response_model=PersonProfileRead,
    status_code=status.HTTP_201_CREATED,
    summary="Enroll a tagged Memory Lane photograph for a family member",
)
async def enroll_memory_lane_photograph(
    patient_id: UUID,
    person_id: UUID,
    image_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    memory_service: Annotated[MemoryService, Depends(get_memory_service)],
    people_service: Annotated[PeopleMemoryService, Depends(get_people_service)],
) -> PersonProfileRead:
    """Create a face embedding from an explicitly tagged patient photograph."""
    image, content = memory_service.get_image_content(
        user=current_user,
        patient_id=patient_id,
        image_id=image_id,
    )
    if person_id not in {member.id for member in image.tagged_family_members}:
        raise AppError(
            message="Tag this family member on the photograph before face enrollment.",
            code="person_not_tagged_on_photograph",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    person = people_service.enroll_memory_lane_photograph(
        user=current_user,
        patient_id=patient_id,
        family_member_id=person_id,
        filename=image.original_filename,
        content=content,
        mime_type=image.mime_type,
    )
    return PersonProfileRead.model_validate(person, from_attributes=True)


@router.get(
    "/{person_id}/photos/{photo_id}",
    summary="Download a patient-authorized enrollment photograph",
)
async def download_enrollment_photo(
    patient_id: UUID,
    person_id: UUID,
    photo_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    people_service: Annotated[PeopleMemoryService, Depends(get_people_service)],
) -> Response:
    """Serve an enrollment photograph after checking patient isolation."""
    photo, content = people_service.get_enrollment_photo_content(
        user=current_user,
        patient_id=patient_id,
        family_member_id=person_id,
        photo_id=photo_id,
    )
    return Response(
        content=content,
        media_type=photo.mime_type,
        headers={
            "Content-Disposition": (
                f"inline; filename*=UTF-8''{quote(photo.original_filename, safe='')}"
            ),
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete(
    "/{person_id}/biometrics",
    response_model=PersonProfileRead,
    summary="Delete all face embeddings and enrollment photographs for a person",
)
async def delete_person_biometrics(
    patient_id: UUID,
    person_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    people_service: Annotated[PeopleMemoryService, Depends(get_people_service)],
) -> PersonProfileRead:
    """Permanently remove biometric data and revoke enrollment consent for a person."""
    person = people_service.delete_person_biometrics(
        user=current_user,
        patient_id=patient_id,
        family_member_id=person_id,
    )
    return PersonProfileRead.model_validate(person, from_attributes=True)


@router.post(
    "/recognize",
    response_model=RecognitionResponse,
    summary="Recognize an enrolled person from an in-memory camera frame",
)
async def recognize_person(
    patient_id: UUID,
    frame: Annotated[UploadFile, File(...)],
    current_user: Annotated[User, Depends(get_current_user)],
    people_service: Annotated[PeopleMemoryService, Depends(get_people_service)],
) -> RecognitionResponse:
    """Run face recognition without retaining the camera frame."""
    frame_bytes = await frame.read()
    return people_service.recognize_frame(
        user=current_user,
        patient_id=patient_id,
        frame_bytes=frame_bytes,
    )


@router.post(
    "/calibrate-threshold",
    response_model=ThresholdEvaluationResponse,
    summary="Evaluate confidence threshold on genuine and impostor score samples",
)
async def calibrate_threshold(
    patient_id: UUID,
    payload: ThresholdEvaluationRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    people_service: Annotated[PeopleMemoryService, Depends(get_people_service)],
) -> ThresholdEvaluationResponse:
    """Evaluate FAR, FRR, accuracy, and F1 across thresholds for genuine vs impostor pairs."""
    AuthorizationService(db).resolve_patient_access(
        user=current_user, patient_id=patient_id, requirement="manage_caregivers"
    )
    return evaluate_threshold_calibration(
        genuine_scores=payload.genuine_scores,
        impostor_scores=payload.impostor_scores,
        candidate_thresholds=payload.candidate_thresholds,
    )
