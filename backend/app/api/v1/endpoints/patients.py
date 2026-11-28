"""Patient, caregiver-permission, family-member, consent, and audit endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import (
    get_current_user,
    get_db,
    get_patient_service,
    get_people_service,
    get_qdrant_store,
)
from app.models import User
from app.models.enums import ConsentScope, ConsentStatus
from app.schemas.patient import (
    AuditLogRead,
    CaregiverRelationshipCreate,
    CaregiverRelationshipRead,
    CaregiverRelationshipUpdate,
    ConsentRecordRead,
    ConsentUpdate,
    FamilyMemberCreate,
    FamilyMemberRead,
    PatientAccessRequestCreate,
    PatientAccessRequestRead,
    PatientAccessRequestReview,
    PatientCreate,
    PatientLinkUser,
    PatientRead,
    PatientSharingInfo,
    PatientUpdate,
)
from app.services.patient_service import PatientService
from app.services.people_service import PeopleMemoryService
from app.services.qdrant_service import QdrantMemoryStore

router = APIRouter(prefix="/patients", tags=["Patients & Caregiver Permissions"])


@router.get(
    "/access-requests/mine",
    response_model=list[PatientAccessRequestRead],
    summary="List caregiver access requests created by the current user",
)
async def list_my_access_requests(
    current_user: Annotated[User, Depends(get_current_user)],
    patient_service: Annotated[PatientService, Depends(get_patient_service)],
) -> list[PatientAccessRequestRead]:
    return patient_service.list_my_patient_access_requests(current_user)


@router.post(
    "/access-requests",
    response_model=PatientAccessRequestRead,
    status_code=status.HTTP_201_CREATED,
    summary="Request contributor access using a permanent patient share code",
)
async def request_patient_access(
    payload: PatientAccessRequestCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    patient_service: Annotated[PatientService, Depends(get_patient_service)],
) -> PatientAccessRequestRead:
    return patient_service.request_patient_access(current_user, payload)


@router.get("", response_model=list[PatientRead], summary="List accessible patients")
async def list_patients(
    current_user: Annotated[User, Depends(get_current_user)],
    patient_service: Annotated[PatientService, Depends(get_patient_service)],
) -> list[PatientRead]:
    """Return all patients accessible to the authenticated user."""
    patients = patient_service.list_accessible_patients(current_user)
    return [PatientRead.model_validate(p) for p in patients]


@router.post(
    "",
    response_model=PatientRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a patient profile",
)
async def create_patient(
    payload: PatientCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    patient_service: Annotated[PatientService, Depends(get_patient_service)],
) -> PatientRead:
    """Create a patient profile and grant the creating caregiver primary access."""
    patient = patient_service.create_patient(current_user, payload)
    return PatientRead.model_validate(patient)


@router.get("/{patient_id}", response_model=PatientRead, summary="Get patient profile")
async def get_patient(
    patient_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    patient_service: Annotated[PatientService, Depends(get_patient_service)],
) -> PatientRead:
    """Retrieve a patient profile after enforcing patient-level isolation."""
    return PatientRead.model_validate(patient_service.get_patient(current_user, patient_id))


@router.patch("/{patient_id}", response_model=PatientRead, summary="Update patient profile")
async def update_patient(
    patient_id: UUID,
    payload: PatientUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    patient_service: Annotated[PatientService, Depends(get_patient_service)],
) -> PatientRead:
    """Update patient details (primary caregiver or administrator)."""
    return PatientRead.model_validate(
        patient_service.update_patient(current_user, patient_id, payload)
    )


@router.post(
    "/{patient_id}/link-user",
    response_model=PatientRead,
    summary="Link a patient-role user account to this patient record",
)
async def link_patient_user(
    patient_id: UUID,
    payload: PatientLinkUser,
    current_user: Annotated[User, Depends(get_current_user)],
    patient_service: Annotated[PatientService, Depends(get_patient_service)],
) -> PatientRead:
    """Allow a primary caregiver to link a patient-role user account to this patient record.

    This grants the patient user self-service access to their own data (voice messages,
    memories, etc.) without exposing caregiver management capabilities.
    """
    return PatientRead.model_validate(
        patient_service.link_patient_user(current_user, patient_id, payload.patient_user_email)
    )


@router.get(
    "/{patient_id}/sharing",
    response_model=PatientSharingInfo,
    summary="Get patient sharing code and access requests",
)
async def get_patient_sharing_info(
    patient_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    patient_service: Annotated[PatientService, Depends(get_patient_service)],
) -> PatientSharingInfo:
    return patient_service.get_patient_sharing_info(current_user, patient_id)


@router.post(
    "/{patient_id}/access-requests/{request_id}/review",
    response_model=PatientAccessRequestRead,
    summary="Approve or reject a caregiver access request",
)
async def review_patient_access_request(
    patient_id: UUID,
    request_id: UUID,
    payload: PatientAccessRequestReview,
    current_user: Annotated[User, Depends(get_current_user)],
    patient_service: Annotated[PatientService, Depends(get_patient_service)],
) -> PatientAccessRequestRead:
    return patient_service.review_patient_access_request(
        current_user,
        patient_id,
        request_id,
        payload,
    )


@router.get(
    "/{patient_id}/caregivers",
    response_model=list[CaregiverRelationshipRead],
    summary="List caregivers assigned to a patient",
)
async def list_patient_caregivers(
    patient_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    patient_service: Annotated[PatientService, Depends(get_patient_service)],
) -> list[CaregiverRelationshipRead]:
    """List caregiver permissions for a patient."""
    return patient_service.list_caregivers(current_user, patient_id)


@router.post(
    "/{patient_id}/caregivers",
    response_model=CaregiverRelationshipRead,
    status_code=status.HTTP_201_CREATED,
    summary="Assign a caregiver to a patient",
)
async def assign_caregiver(
    patient_id: UUID,
    payload: CaregiverRelationshipCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    patient_service: Annotated[PatientService, Depends(get_patient_service)],
) -> CaregiverRelationshipRead:
    """Grant a caregiver user permissions for this patient."""
    return patient_service.assign_caregiver(current_user, patient_id, payload)


@router.patch(
    "/{patient_id}/caregivers/{relationship_id}",
    response_model=CaregiverRelationshipRead,
    summary="Update caregiver permissions or revoke access",
)
async def update_caregiver_relationship(
    patient_id: UUID,
    relationship_id: UUID,
    payload: CaregiverRelationshipUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    patient_service: Annotated[PatientService, Depends(get_patient_service)],
) -> CaregiverRelationshipRead:
    """Update a caregiver's permission tier or revoke access."""
    return patient_service.update_caregiver_relationship(
        current_user, patient_id, relationship_id, payload
    )


@router.get(
    "/{patient_id}/family-members",
    response_model=list[FamilyMemberRead],
    summary="List family members linked to a patient",
)
async def list_family_members(
    patient_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    patient_service: Annotated[PatientService, Depends(get_patient_service)],
) -> list[FamilyMemberRead]:
    """List known family members for a patient."""
    return [
        FamilyMemberRead.model_validate(m)
        for m in patient_service.list_family_members(current_user, patient_id)
    ]


@router.post(
    "/{patient_id}/family-members",
    response_model=FamilyMemberRead,
    status_code=status.HTTP_201_CREATED,
    summary="Add a family member for a patient",
)
async def create_family_member(
    patient_id: UUID,
    payload: FamilyMemberCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    patient_service: Annotated[PatientService, Depends(get_patient_service)],
) -> FamilyMemberRead:
    """Create a family member record scoped to a patient."""
    return FamilyMemberRead.model_validate(
        patient_service.add_family_member(current_user, patient_id, payload)
    )


@router.get(
    "/{patient_id}/consents",
    response_model=list[ConsentRecordRead],
    summary="List consent records for a patient",
)
async def list_consents(
    patient_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    patient_service: Annotated[PatientService, Depends(get_patient_service)],
) -> list[ConsentRecordRead]:
    """List explicit consent scopes and states for a patient."""
    return [
        ConsentRecordRead.model_validate(c)
        for c in patient_service.list_consents(current_user, patient_id)
    ]


@router.put(
    "/{patient_id}/consents/{scope}",
    response_model=ConsentRecordRead,
    summary="Grant or revoke a patient consent scope",
)
async def update_consent(
    patient_id: UUID,
    scope: ConsentScope,
    payload: ConsentUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    patient_service: Annotated[PatientService, Depends(get_patient_service)],
    people_service: Annotated[PeopleMemoryService, Depends(get_people_service)],
    db: Annotated[Session, Depends(get_db)],
    qdrant: Annotated[QdrantMemoryStore, Depends(get_qdrant_store)],
) -> ConsentRecordRead:
    """Update a consent record and synchronize Qdrant/biometrics on scope changes."""
    record = patient_service.update_consent(current_user, patient_id, scope, payload)
    if scope == ConsentScope.SEMANTIC_INDEXING:
        qdrant.sync_patient_memories(db, patient_id)
    elif scope == ConsentScope.FACE_RECOGNITION and payload.status == ConsentStatus.REVOKED:
        people_service.purge_patient_biometrics(patient_id)
    return ConsentRecordRead.model_validate(record)


@router.get(
    "/{patient_id}/audit-logs",
    response_model=list[AuditLogRead],
    summary="List recent audit logs for a patient",
)
async def list_audit_logs(
    patient_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    patient_service: Annotated[PatientService, Depends(get_patient_service)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[AuditLogRead]:
    """List recent audit events scoped to a patient."""
    return [
        AuditLogRead.model_validate(log)
        for log in patient_service.list_audit_logs(current_user, patient_id, limit=limit)
    ]
