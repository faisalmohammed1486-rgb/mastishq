"""Patient, caregiver-relationship, family-member, and consent management service."""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import AppError
from app.models import (
    AuditLog,
    Caregiver,
    CaregiverPatientRelationship,
    ConsentRecord,
    FamilyMember,
    Patient,
    PatientAccessRequest,
    User,
)
from app.models.enums import (
    ConsentScope,
    ConsentStatus,
    PatientAccessRequestStatus,
    PermissionLevel,
    RelationshipStatus,
    UserRole,
)
from app.schemas.patient import (
    CaregiverRelationshipCreate,
    CaregiverRelationshipRead,
    CaregiverRelationshipUpdate,
    ConsentUpdate,
    FamilyMemberCreate,
    PatientAccessRequestCreate,
    PatientAccessRequestRead,
    PatientAccessRequestReview,
    PatientCreate,
    PatientSharingInfo,
    PatientUpdate,
)
from app.services.audit_service import AuditService
from app.services.authorization_service import AuthorizationService

DEFAULT_PATIENT_CONSENT_SCOPES: tuple[ConsentScope, ...] = (
    ConsentScope.MEMORY_STORAGE,
    ConsentScope.SEMANTIC_INDEXING,
    ConsentScope.MEDIA_STORAGE,
    ConsentScope.CAREGIVER_SHARING,
    ConsentScope.AI_STORYTELLING,
    ConsentScope.VOICE_PLAYBACK,
)


def seed_default_consents(db: Session, patient_id: UUID, granted_by_user_id: UUID) -> None:
    """Create initial consent records for a newly created patient."""
    now = datetime.now(UTC)
    for scope in DEFAULT_PATIENT_CONSENT_SCOPES:
        db.add(
            ConsentRecord(
                patient_id=patient_id,
                scope=scope.value,
                status=ConsentStatus.GRANTED.value,
                granted_by_user_id=granted_by_user_id,
                granted_at=now,
                notes="Initialized on patient profile creation.",
            )
        )


class PatientService:
    """Manages patient profiles, caregiver links, family members, consents, and audits."""

    def __init__(self, db: Session) -> None:
        self._db = db
        self._authz = AuthorizationService(db)
        self._audit = AuditService(db)

    def list_accessible_patients(self, user: User) -> list[Patient]:
        """Return only patients the authenticated user is authorized to access."""
        if user.role == UserRole.ADMINISTRATOR.value:
            return list(self._db.scalars(select(Patient).order_by(Patient.display_name)).all())

        if user.role == UserRole.PATIENT.value:
            return list(
                self._db.scalars(
                    select(Patient).where(Patient.user_id == user.id).order_by(Patient.display_name)
                ).all()
            )

        caregiver = self._db.scalar(select(Caregiver).where(Caregiver.user_id == user.id))
        if caregiver is None:
            return []

        return list(
            self._db.scalars(
                select(Patient)
                .join(
                    CaregiverPatientRelationship,
                    CaregiverPatientRelationship.patient_id == Patient.id,
                )
                .where(
                    CaregiverPatientRelationship.caregiver_id == caregiver.id,
                    CaregiverPatientRelationship.status == RelationshipStatus.ACTIVE.value,
                )
                .order_by(Patient.display_name)
            ).all()
        )

    def create_patient(self, user: User, payload: PatientCreate) -> Patient:
        """Create a patient profile and assign creating caregiver as primary caregiver."""
        if user.role not in {UserRole.CAREGIVER.value, UserRole.ADMINISTRATOR.value}:
            raise AppError(
                message="Only caregivers or administrators can create patient profiles.",
                code="forbidden_patient_creation",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        # Optionally link this patient record to an existing patient-role user
        linked_user_id: UUID | None = None
        if getattr(payload, "patient_user_email", None):
            pt_email = payload.patient_user_email.lower().strip()
            pt_user = self._db.scalar(select(User).where(User.email == pt_email))
            if pt_user is None or pt_user.role != UserRole.PATIENT.value:
                raise AppError(
                    message="No patient-role account found for that email address.",
                    code="patient_user_not_found",
                    status_code=status.HTTP_404_NOT_FOUND,
                )
            # Ensure they don't already have a patient record linked
            existing_pt = self._db.scalar(
                select(Patient).where(Patient.user_id == pt_user.id)
            )
            if existing_pt is not None:
                raise AppError(
                    message="That patient user is already linked to another patient record.",
                    code="patient_user_already_linked",
                    status_code=status.HTTP_409_CONFLICT,
                )
            linked_user_id = pt_user.id

        patient = Patient(
            user_id=linked_user_id,
            created_by_user_id=user.id,
            display_name=payload.display_name.strip(),
            preferred_name=payload.preferred_name.strip() if payload.preferred_name else None,
            date_of_birth=payload.date_of_birth,
            language_preference=payload.language_preference,
            notes=payload.notes,
        )
        self._db.add(patient)
        self._db.flush()

        if user.role == UserRole.CAREGIVER.value:
            caregiver = self._db.scalar(select(Caregiver).where(Caregiver.user_id == user.id))
            if caregiver is None:
                caregiver = Caregiver(user_id=user.id)
                self._db.add(caregiver)
                self._db.flush()

            self._db.add(
                CaregiverPatientRelationship(
                    caregiver_id=caregiver.id,
                    patient_id=patient.id,
                    relationship_label=payload.relationship_label,
                    permission_level=PermissionLevel.PRIMARY.value,
                    can_manage_memories=True,
                    can_manage_consents=True,
                    status=RelationshipStatus.ACTIVE.value,
                    granted_by_user_id=user.id,
                )
            )

        seed_default_consents(self._db, patient.id, user.id)
        self._audit.record(
            action="patient.create",
            resource_type="patient",
            actor_user_id=user.id,
            patient_id=patient.id,
            resource_id=patient.id,
            commit=False,
        )
        self._db.commit()
        self._db.refresh(patient)
        return patient

    def get_patient(self, user: User, patient_id: UUID) -> Patient:
        """Retrieve a patient after verifying patient-level access."""
        ctx = self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="view"
        )
        return ctx.patient

    def get_patient_sharing_info(self, user: User, patient_id: UUID) -> PatientSharingInfo:
        """Return the permanent code and access requests to the owner or primary caregiver."""
        ctx = self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="view"
        )
        if not ctx.is_patient_owner and not ctx.can_manage_caregivers:
            raise AppError(
                message="Only the patient or a primary caregiver can view the share code.",
                code="patient_share_code_access_denied",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        requests = self._db.scalars(
            select(PatientAccessRequest)
            .options(
                joinedload(PatientAccessRequest.patient),
                joinedload(PatientAccessRequest.requester),
                joinedload(PatientAccessRequest.reviewer),
            )
            .where(PatientAccessRequest.patient_id == patient_id)
            .order_by(PatientAccessRequest.created_at.desc())
        ).all()
        return PatientSharingInfo(
            patient_id=ctx.patient.id,
            patient_name=ctx.patient.display_name,
            share_code=ctx.patient.share_code,
            access_requests=[self._to_access_request_read(row) for row in requests],
        )

    def request_patient_access(
        self,
        user: User,
        payload: PatientAccessRequestCreate,
    ) -> PatientAccessRequestRead:
        """Create a pending caregiver join request from a permanent patient share code."""
        if user.role != UserRole.CAREGIVER.value:
            raise AppError(
                message="Only caregiver accounts can request access to a patient network.",
                code="forbidden_patient_access_request",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        normalized_code = "".join(
            char for char in payload.share_code.upper() if char.isalnum()
        )
        patient = self._db.scalar(
            select(Patient).where(
                func.replace(func.upper(Patient.share_code), "-", "") == normalized_code
            )
        )
        if patient is None:
            raise AppError(
                message="No patient was found for that sharing code. Check it and try again.",
                code="patient_share_code_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if not self._authz.is_consent_granted(patient.id, ConsentScope.CAREGIVER_SHARING):
            raise AppError(
                message="Caregiver sharing is not currently enabled for this patient.",
                code="patient_sharing_disabled",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        caregiver = self._db.scalar(select(Caregiver).where(Caregiver.user_id == user.id))
        existing_relationship = None
        if caregiver is not None:
            existing_relationship = self._db.scalar(
                select(CaregiverPatientRelationship).where(
                    CaregiverPatientRelationship.patient_id == patient.id,
                    CaregiverPatientRelationship.caregiver_id == caregiver.id,
                    CaregiverPatientRelationship.status == RelationshipStatus.ACTIVE.value,
                )
            )
        if existing_relationship is not None:
            raise AppError(
                message="Your account already has access to this patient.",
                code="patient_access_already_granted",
                status_code=status.HTTP_409_CONFLICT,
            )

        request = self._db.scalar(
            select(PatientAccessRequest)
            .options(
                joinedload(PatientAccessRequest.patient),
                joinedload(PatientAccessRequest.requester),
                joinedload(PatientAccessRequest.reviewer),
            )
            .where(
                PatientAccessRequest.patient_id == patient.id,
                PatientAccessRequest.requester_user_id == user.id,
            )
        )
        if request is None:
            request = PatientAccessRequest(
                patient_id=patient.id,
                requester_user_id=user.id,
                relationship_label=payload.relationship_label.strip(),
                status=PatientAccessRequestStatus.PENDING.value,
            )
            self._db.add(request)
        elif request.status == PatientAccessRequestStatus.PENDING.value:
            return self._to_access_request_read(request)
        else:
            request.relationship_label = payload.relationship_label.strip()
            request.status = PatientAccessRequestStatus.PENDING.value
            request.reviewed_by_user_id = None
            request.reviewed_at = None
            request.review_note = None
            self._db.add(request)

        self._db.flush()
        self._audit.record(
            action="patient_access_request.create",
            resource_type="patient_access_request",
            actor_user_id=user.id,
            patient_id=patient.id,
            resource_id=request.id,
            details={"relationship_label": request.relationship_label},
            commit=False,
        )
        self._db.commit()
        return self._load_access_request_read(request.id)

    def list_my_patient_access_requests(self, user: User) -> list[PatientAccessRequestRead]:
        """List access request statuses belonging to the authenticated caregiver."""
        if user.role != UserRole.CAREGIVER.value:
            raise AppError(
                message="Only caregiver accounts can view caregiver access requests.",
                code="forbidden_patient_access_request",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        rows = self._db.scalars(
            select(PatientAccessRequest)
            .options(
                joinedload(PatientAccessRequest.patient),
                joinedload(PatientAccessRequest.requester),
                joinedload(PatientAccessRequest.reviewer),
            )
            .where(PatientAccessRequest.requester_user_id == user.id)
            .order_by(PatientAccessRequest.created_at.desc())
        ).all()
        return [self._to_access_request_read(row) for row in rows]

    def review_patient_access_request(
        self,
        user: User,
        patient_id: UUID,
        request_id: UUID,
        payload: PatientAccessRequestReview,
    ) -> PatientAccessRequestRead:
        """Approve or reject a request; approval grants contributor-only permissions."""
        ctx = self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="view"
        )
        if not ctx.is_patient_owner and not ctx.can_manage_caregivers:
            raise AppError(
                message="Only the patient or a primary caregiver can review access requests.",
                code="patient_access_review_denied",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        request = self._db.scalar(
            select(PatientAccessRequest)
            .options(
                joinedload(PatientAccessRequest.patient),
                joinedload(PatientAccessRequest.requester),
                joinedload(PatientAccessRequest.reviewer),
            )
            .where(
                PatientAccessRequest.id == request_id,
                PatientAccessRequest.patient_id == patient_id,
            )
        )
        if request is None:
            raise AppError(
                message="Access request not found for this patient.",
                code="patient_access_request_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if request.status != PatientAccessRequestStatus.PENDING.value:
            raise AppError(
                message="This access request has already been reviewed.",
                code="patient_access_request_not_pending",
                status_code=status.HTTP_409_CONFLICT,
            )

        now = datetime.now(UTC)
        if payload.decision == "approved":
            if not self._authz.is_consent_granted(patient_id, ConsentScope.CAREGIVER_SHARING):
                raise AppError(
                    message="Caregiver sharing is not currently enabled for this patient.",
                    code="patient_sharing_disabled",
                    status_code=status.HTTP_403_FORBIDDEN,
                )
            requester = request.requester
            if requester.role != UserRole.CAREGIVER.value or not requester.is_active:
                raise AppError(
                    message="The requesting caregiver account is no longer available.",
                    code="patient_access_request_user_unavailable",
                    status_code=status.HTTP_409_CONFLICT,
                )
            caregiver = self._db.scalar(select(Caregiver).where(Caregiver.user_id == requester.id))
            if caregiver is None:
                caregiver = Caregiver(user_id=requester.id)
                self._db.add(caregiver)
                self._db.flush()

            relationship = self._db.scalar(
                select(CaregiverPatientRelationship).where(
                    CaregiverPatientRelationship.patient_id == patient_id,
                    CaregiverPatientRelationship.caregiver_id == caregiver.id,
                )
            )
            if relationship is None:
                relationship = CaregiverPatientRelationship(
                    caregiver_id=caregiver.id,
                    patient_id=patient_id,
                    relationship_label=request.relationship_label,
                    permission_level=PermissionLevel.CONTRIBUTOR.value,
                    can_manage_memories=True,
                    can_manage_consents=False,
                    status=RelationshipStatus.ACTIVE.value,
                    granted_by_user_id=user.id,
                )
                self._db.add(relationship)
            elif relationship.status != RelationshipStatus.ACTIVE.value:
                relationship.relationship_label = request.relationship_label
                relationship.permission_level = PermissionLevel.CONTRIBUTOR.value
                relationship.can_manage_memories = True
                relationship.can_manage_consents = False
                relationship.status = RelationshipStatus.ACTIVE.value
                relationship.granted_by_user_id = user.id
                self._db.add(relationship)
            request.status = PatientAccessRequestStatus.APPROVED.value
        else:
            request.status = PatientAccessRequestStatus.REJECTED.value

        request.reviewed_by_user_id = user.id
        request.reviewed_at = now
        request.review_note = payload.review_note.strip() if payload.review_note else None
        self._db.add(request)
        self._audit.record(
            action=f"patient_access_request.{payload.decision}",
            resource_type="patient_access_request",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=request.id,
            details={
                "requester_user_id": str(request.requester_user_id),
                "relationship_label": request.relationship_label,
            },
            commit=False,
        )
        self._db.commit()
        return self._load_access_request_read(request.id)

    def update_patient(self, user: User, patient_id: UUID, payload: PatientUpdate) -> Patient:
        """Update patient metadata (requires primary caregiver or admin)."""
        ctx = self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="manage_caregivers"
        )
        patient = ctx.patient
        if payload.display_name is not None:
            patient.display_name = payload.display_name.strip()
        if payload.preferred_name is not None:
            patient.preferred_name = payload.preferred_name.strip()
        if payload.date_of_birth is not None:
            patient.date_of_birth = payload.date_of_birth
        if payload.language_preference is not None:
            patient.language_preference = payload.language_preference
        if payload.notes is not None:
            patient.notes = payload.notes

        self._db.add(patient)
        self._audit.record(
            action="patient.update",
            resource_type="patient",
            actor_user_id=user.id,
            patient_id=patient.id,
            resource_id=patient.id,
            commit=False,
        )
        self._db.commit()
        self._db.refresh(patient)
        return patient

    def link_patient_user(self, user: User, patient_id: UUID, patient_user_email: str) -> Patient:
        """Link a patient-role user account to this patient record.

        Only a primary caregiver or administrator may call this.
        The target user must have role=patient and must not already be linked to a *different* record.
        If the target user has an auto-created patient record from registration, its user_id is
        cleared (orphaned) so the user is now exclusively linked to this caregiver-managed record.
        """
        self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="manage_caregivers"
        )
        patient = self._db.scalar(select(Patient).where(Patient.id == patient_id))

        normalized_email = patient_user_email.lower().strip()
        target_user = self._db.scalar(select(User).where(User.email == normalized_email))
        if target_user is None or target_user.role != UserRole.PATIENT.value:
            raise AppError(
                message="No patient-role account found for that email address.",
                code="patient_user_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        # Check the target user is not already linked to a *different* patient record
        already_linked = self._db.scalar(
            select(Patient).where(
                Patient.user_id == target_user.id,
                Patient.id != patient_id,
            )
        )
        # Orphan the auto-created registration record if it exists (different PID)
        if already_linked is not None:
            already_linked.user_id = None
            self._db.add(already_linked)
            self._db.flush()

        patient.user_id = target_user.id
        self._db.add(patient)
        self._audit.record(
            action="patient.link_user",
            resource_type="patient",
            actor_user_id=user.id,
            patient_id=patient.id,
            resource_id=patient.id,
            details={"linked_user_email": normalized_email},
            commit=False,
        )
        self._db.commit()
        self._db.refresh(patient)
        return patient

    def list_caregivers(self, user: User, patient_id: UUID) -> list[CaregiverRelationshipRead]:
        """List caregivers linked to a patient."""
        self._authz.resolve_patient_access(user=user, patient_id=patient_id, requirement="view")
        rows = self._db.scalars(
            select(CaregiverPatientRelationship)
            .options(joinedload(CaregiverPatientRelationship.caregiver).joinedload(Caregiver.user))
            .where(CaregiverPatientRelationship.patient_id == patient_id)
            .order_by(CaregiverPatientRelationship.created_at)
        ).all()
        return [self._to_relationship_read(row) for row in rows]

    def assign_caregiver(
        self,
        user: User,
        patient_id: UUID,
        payload: CaregiverRelationshipCreate,
    ) -> CaregiverRelationshipRead:
        """Grant a caregiver user access to a patient."""
        self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="manage_caregivers"
        )

        target_email = payload.caregiver_email.lower().strip()
        target_user = self._db.scalar(select(User).where(User.email == target_email))
        if target_user is None or target_user.role != UserRole.CAREGIVER.value:
            raise AppError(
                message="Target caregiver user account was not found.",
                code="caregiver_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        caregiver = self._db.scalar(select(Caregiver).where(Caregiver.user_id == target_user.id))
        if caregiver is None:
            caregiver = Caregiver(user_id=target_user.id)
            self._db.add(caregiver)
            self._db.flush()

        existing = self._db.scalar(
            select(CaregiverPatientRelationship).where(
                CaregiverPatientRelationship.caregiver_id == caregiver.id,
                CaregiverPatientRelationship.patient_id == patient_id,
            )
        )
        if existing is not None:
            existing.relationship_label = payload.relationship_label
            existing.permission_level = payload.permission_level.value
            existing.can_manage_memories = payload.can_manage_memories
            existing.can_manage_consents = payload.can_manage_consents
            existing.status = RelationshipStatus.ACTIVE.value
            existing.granted_by_user_id = user.id
            rel = existing
        else:
            rel = CaregiverPatientRelationship(
                caregiver_id=caregiver.id,
                patient_id=patient_id,
                relationship_label=payload.relationship_label,
                permission_level=payload.permission_level.value,
                can_manage_memories=payload.can_manage_memories,
                can_manage_consents=payload.can_manage_consents,
                status=RelationshipStatus.ACTIVE.value,
                granted_by_user_id=user.id,
            )
            self._db.add(rel)

        self._db.flush()
        self._audit.record(
            action="caregiver.assign",
            resource_type="caregiver_relationship",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=rel.id,
            details={"caregiver_email": target_email, "permission_level": rel.permission_level},
            commit=False,
        )
        self._db.commit()

        loaded = self._db.scalar(
            select(CaregiverPatientRelationship)
            .options(joinedload(CaregiverPatientRelationship.caregiver).joinedload(Caregiver.user))
            .where(CaregiverPatientRelationship.id == rel.id)
        )
        assert loaded is not None
        return self._to_relationship_read(loaded)

    def update_caregiver_relationship(
        self,
        user: User,
        patient_id: UUID,
        relationship_id: UUID,
        payload: CaregiverRelationshipUpdate,
    ) -> CaregiverRelationshipRead:
        """Update permissions or revoke a caregiver relationship."""
        self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="manage_caregivers"
        )
        rel = self._db.scalar(
            select(CaregiverPatientRelationship)
            .options(joinedload(CaregiverPatientRelationship.caregiver).joinedload(Caregiver.user))
            .where(
                CaregiverPatientRelationship.id == relationship_id,
                CaregiverPatientRelationship.patient_id == patient_id,
            )
        )
        if rel is None:
            raise AppError(
                message="Caregiver relationship not found for this patient.",
                code="relationship_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        before_state = {
            "relationship_label": rel.relationship_label,
            "permission_level": rel.permission_level,
            "can_manage_memories": rel.can_manage_memories,
            "can_manage_consents": rel.can_manage_consents,
            "status": rel.status,
        }
        if payload.relationship_label is not None:
            rel.relationship_label = payload.relationship_label
        if payload.permission_level is not None:
            rel.permission_level = payload.permission_level.value
        if payload.can_manage_memories is not None:
            rel.can_manage_memories = payload.can_manage_memories
        if payload.can_manage_consents is not None:
            rel.can_manage_consents = payload.can_manage_consents
        if payload.status is not None:
            rel.status = payload.status.value

        after_state = {
            "relationship_label": rel.relationship_label,
            "permission_level": rel.permission_level,
            "can_manage_memories": rel.can_manage_memories,
            "can_manage_consents": rel.can_manage_consents,
            "status": rel.status,
        }
        self._db.add(rel)
        self._audit.record(
            action=(
                "caregiver.revoke"
                if rel.status == RelationshipStatus.REVOKED.value
                and before_state["status"] != RelationshipStatus.REVOKED.value
                else "caregiver.update_permissions"
            ),
            resource_type="caregiver_relationship",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=rel.id,
            details={"before": before_state, "after": after_state},
            commit=False,
        )
        self._db.commit()
        self._db.refresh(rel)
        return self._to_relationship_read(rel)

    def list_family_members(self, user: User, patient_id: UUID) -> list[FamilyMember]:
        """List family members linked to a patient."""
        self._authz.resolve_patient_access(user=user, patient_id=patient_id, requirement="view")
        return list(
            self._db.scalars(
                select(FamilyMember)
                .where(FamilyMember.patient_id == patient_id)
                .order_by(FamilyMember.full_name)
            ).all()
        )

    def add_family_member(
        self,
        user: User,
        patient_id: UUID,
        payload: FamilyMemberCreate,
    ) -> FamilyMember:
        """Create a family member record for a patient."""
        self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="manage_memories"
        )
        member = FamilyMember(
            patient_id=patient_id,
            created_by_user_id=user.id,
            full_name=payload.full_name.strip(),
            relationship_to_patient=payload.relationship_to_patient.strip(),
            bio=payload.bio,
            birth_year=payload.birth_year,
        )
        self._db.add(member)
        self._db.flush()
        self._audit.record(
            action="family_member.create",
            resource_type="family_member",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=member.id,
            commit=False,
        )
        self._db.commit()
        self._db.refresh(member)
        return member

    def list_consents(self, user: User, patient_id: UUID) -> list[ConsentRecord]:
        """List all consent records for a patient."""
        self._authz.resolve_patient_access(user=user, patient_id=patient_id, requirement="view")
        return list(
            self._db.scalars(
                select(ConsentRecord)
                .where(ConsentRecord.patient_id == patient_id)
                .order_by(ConsentRecord.scope)
            ).all()
        )

    def update_consent(
        self,
        user: User,
        patient_id: UUID,
        scope: ConsentScope,
        payload: ConsentUpdate,
    ) -> ConsentRecord:
        """Grant or revoke an explicit consent scope for a patient."""
        self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="manage_consents"
        )
        now = datetime.now(UTC)
        record = self._db.scalar(
            select(ConsentRecord).where(
                ConsentRecord.patient_id == patient_id,
                ConsentRecord.scope == scope.value,
            )
        )
        if record is None:
            record = ConsentRecord(
                patient_id=patient_id,
                scope=scope.value,
                status=payload.status.value,
                granted_by_user_id=user.id,
                notes=payload.notes,
            )
            self._db.add(record)
        else:
            record.status = payload.status.value
            record.granted_by_user_id = user.id
            if payload.notes is not None:
                record.notes = payload.notes

        if payload.status == ConsentStatus.GRANTED:
            record.granted_at = now
            record.revoked_at = None
        elif payload.status == ConsentStatus.REVOKED:
            record.revoked_at = now

        self._db.flush()
        self._audit.record(
            action="consent.update",
            resource_type="consent_record",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=record.id,
            details={"scope": scope.value, "status": payload.status.value},
            commit=False,
        )
        self._db.commit()
        self._db.refresh(record)
        return record

    def list_audit_logs(self, user: User, patient_id: UUID, limit: int = 50) -> list[AuditLog]:
        """List recent audit logs for a patient."""
        self._authz.resolve_patient_access(user=user, patient_id=patient_id, requirement="view")
        return list(
            self._db.scalars(
                select(AuditLog)
                .where(AuditLog.patient_id == patient_id)
                .order_by(AuditLog.created_at.desc())
                .limit(limit)
            ).all()
        )

    @staticmethod
    def _to_relationship_read(rel: CaregiverPatientRelationship) -> CaregiverRelationshipRead:
        return CaregiverRelationshipRead(
            id=rel.id,
            caregiver_id=rel.caregiver_id,
            caregiver_user_id=rel.caregiver.user_id,
            caregiver_name=rel.caregiver.user.full_name,
            caregiver_email=rel.caregiver.user.email,
            patient_id=rel.patient_id,
            relationship_label=rel.relationship_label,
            permission_level=rel.permission_level,
            can_manage_memories=rel.can_manage_memories,
            can_manage_consents=rel.can_manage_consents,
            status=rel.status,
            created_at=rel.created_at,
            updated_at=rel.updated_at,
        )

    def _load_access_request_read(self, request_id: UUID) -> PatientAccessRequestRead:
        request = self._db.scalar(
            select(PatientAccessRequest)
            .options(
                joinedload(PatientAccessRequest.patient),
                joinedload(PatientAccessRequest.requester),
                joinedload(PatientAccessRequest.reviewer),
            )
            .where(PatientAccessRequest.id == request_id)
        )
        assert request is not None
        return self._to_access_request_read(request)

    @staticmethod
    def _to_access_request_read(request: PatientAccessRequest) -> PatientAccessRequestRead:
        return PatientAccessRequestRead(
            id=request.id,
            patient_id=request.patient_id,
            patient_name=request.patient.display_name,
            requester_user_id=request.requester_user_id,
            requester_name=request.requester.full_name,
            requester_email=request.requester.email,
            relationship_label=request.relationship_label,
            status=request.status,
            reviewed_by_user_id=request.reviewed_by_user_id,
            reviewed_at=request.reviewed_at,
            review_note=request.review_note,
            created_at=request.created_at,
        )
