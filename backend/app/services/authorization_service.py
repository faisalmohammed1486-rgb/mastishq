"""Centralized role-based and patient-level authorization checks."""

from dataclasses import dataclass
from uuid import UUID

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models import Caregiver, CaregiverPatientRelationship, ConsentRecord, Patient, User
from app.models.enums import (
    ConsentScope,
    ConsentStatus,
    PermissionLevel,
    RelationshipStatus,
    UserRole,
)
from app.services.audit_service import AuditService


@dataclass(frozen=True)
class PatientAccessContext:
    """Resolved authorization context for an authenticated actor accessing a patient."""

    user: User
    patient: Patient
    relationship: CaregiverPatientRelationship | None
    is_admin: bool
    is_patient_owner: bool

    @property
    def can_view(self) -> bool:
        return self.is_admin or self.is_patient_owner or self.relationship is not None

    @property
    def can_manage_memories(self) -> bool:
        if self.is_admin:
            return True
        if self.relationship is None:
            return False
        return (
            self.relationship.permission_level
            in {PermissionLevel.PRIMARY.value, PermissionLevel.CONTRIBUTOR.value}
            and self.relationship.can_manage_memories
        )

    @property
    def can_verify_memories(self) -> bool:
        if self.is_admin:
            return True
        if self.relationship is None:
            return False
        return self.relationship.permission_level == PermissionLevel.PRIMARY.value

    @property
    def can_review_contributions(self) -> bool:
        if self.is_admin:
            return True
        if self.relationship is None:
            return False
        return self.relationship.permission_level in {
            PermissionLevel.PRIMARY.value,
            PermissionLevel.CONTRIBUTOR.value,
        }

    @property
    def can_manage_consents(self) -> bool:
        if self.is_admin or self.is_patient_owner:
            return True
        if self.relationship is None:
            return False
        return (
            self.relationship.permission_level == PermissionLevel.PRIMARY.value
            or self.relationship.can_manage_consents
        )

    @property
    def can_manage_caregivers(self) -> bool:
        if self.is_admin:
            return True
        if self.relationship is None:
            return False
        return self.relationship.permission_level == PermissionLevel.PRIMARY.value


class AuthorizationService:
    """Enforces patient-level tenant isolation and explicit consent policies."""

    def __init__(self, db: Session) -> None:
        self._db = db
        self._audit = AuditService(db)

    def resolve_patient_access(
        self,
        *,
        user: User,
        patient_id: UUID,
        requirement: str = "view",
    ) -> PatientAccessContext:
        """Verify that user is authorized to access patient_id for the requested action."""
        patient = self._db.scalar(select(Patient).where(Patient.id == patient_id))
        if patient is None:
            raise AppError(
                message="Patient record not found.",
                code="patient_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        is_admin = user.role == UserRole.ADMINISTRATOR.value
        is_patient_owner = user.role == UserRole.PATIENT.value and patient.user_id == user.id

        relationship: CaregiverPatientRelationship | None = None
        if user.role == UserRole.CAREGIVER.value:
            caregiver = self._db.scalar(select(Caregiver).where(Caregiver.user_id == user.id))
            if caregiver is not None:
                relationship = self._db.scalar(
                    select(CaregiverPatientRelationship).where(
                        CaregiverPatientRelationship.caregiver_id == caregiver.id,
                        CaregiverPatientRelationship.patient_id == patient.id,
                        CaregiverPatientRelationship.status == RelationshipStatus.ACTIVE.value,
                    )
                )

        ctx = PatientAccessContext(
            user=user,
            patient=patient,
            relationship=relationship,
            is_admin=is_admin,
            is_patient_owner=is_patient_owner,
        )

        allowed = {
            "view": ctx.can_view,
            "manage_memories": ctx.can_manage_memories,
            "verify_memories": ctx.can_verify_memories,
            "review_contributions": ctx.can_review_contributions,
            "manage_consents": ctx.can_manage_consents,
            "manage_caregivers": ctx.can_manage_caregivers,
        }.get(requirement, False)

        if not allowed:
            self._audit.record(
                action="authz.patient_access_denied",
                resource_type="patient",
                actor_user_id=user.id,
                patient_id=patient.id,
                resource_id=patient.id,
                status="denied",
                details={"requirement": requirement, "role": user.role},
            )
            raise AppError(
                message="You do not have permission to access this patient resource.",
                code="patient_access_denied",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        return ctx

    def is_consent_granted(self, patient_id: UUID, scope: ConsentScope) -> bool:
        """Return True when the patient has an active granted consent for scope."""
        record = self._db.scalar(
            select(ConsentRecord).where(
                ConsentRecord.patient_id == patient_id,
                ConsentRecord.scope == scope.value,
            )
        )
        return record is not None and record.status == ConsentStatus.GRANTED.value

    def require_consent(self, patient_id: UUID, scope: ConsentScope) -> None:
        """Raise 403 Forbidden if explicit consent for scope is not granted."""
        if not self.is_consent_granted(patient_id, scope):
            raise AppError(
                message=f"Active patient consent for '{scope.value}' is required.",
                code="consent_required",
                status_code=status.HTTP_403_FORBIDDEN,
                details={"scope": scope.value},
            )


# Backward-compatibility alias used by voice_message_service and other Phase 08 modules.
PatientContext = PatientAccessContext
