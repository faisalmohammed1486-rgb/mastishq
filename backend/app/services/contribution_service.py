"""Phase 7 Caregiver Contribution Network service: invitations, workflow, voice, dashboard."""

import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import AppError
from app.models import (
    AuditLog,
    Caregiver,
    CaregiverInvitation,
    CaregiverPatientRelationship,
    FamilyMember,
    Memory,
    MemoryCategory,
    MemoryImage,
    User,
    VoiceRecording,
)
from app.models.enums import (
    ConsentScope,
    ConsentStatus,
    ContributionStage,
    InvitationStatus,
    RelationshipStatus,
    SyncStatus,
    UserRole,
    VerificationStatus,
)
from app.repositories.storage import LocalObjectStorage
from app.schemas.contribution import (
    CaregiverDashboardResponse,
    CaregiverInvitationCreate,
    CaregiverInvitationRead,
    ContributionCreate,
    ContributionRead,
    ContributionReviewRequest,
    ContributionUpdate,
    VoiceContributionRead,
)
from app.schemas.memory import MemoryImageRead
from app.schemas.patient import (
    AuditLogRead,
    CaregiverRelationshipRead,
    FamilyMemberRead,
)
from app.services.audit_service import AuditService
from app.services.authorization_service import AuthorizationService
from app.services.qdrant_service import QdrantMemoryStore


def _as_utc(dt: datetime) -> datetime:
    """Coerce naive SQLite datetimes into UTC-aware datetimes for safe comparison."""
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


class CaregiverContributionService:
    """Manages multi-caregiver invitations, contribution lifecycle, review, and voice notes."""

    def __init__(
        self,
        *,
        db: Session,
        storage: LocalObjectStorage,
        qdrant: QdrantMemoryStore,
    ) -> None:
        self._db = db
        self._storage = storage
        self._qdrant = qdrant
        self._authz = AuthorizationService(db)
        self._audit = AuditService(db)

    # ------------------------------------------------------------------
    # Invitations & Role / Revocation Management
    # ------------------------------------------------------------------

    def create_invitation(
        self,
        *,
        user: User,
        patient_id: UUID,
        payload: CaregiverInvitationCreate,
    ) -> CaregiverInvitationRead:
        """Create an expiring caregiver invitation (primary caregiver or admin only)."""
        ctx = self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="manage_caregivers"
        )
        normalized_email = str(payload.invitee_email).lower().strip()
        if normalized_email == user.email.lower().strip():
            raise AppError(
                message="You cannot invite yourself to a patient you already manage.",
                code="self_invitation_not_allowed",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        now = datetime.now(UTC)
        # Expire any stale pending invitation for the same email/patient before issuing a new one.
        existing_pending = self._db.scalars(
            select(CaregiverInvitation).where(
                CaregiverInvitation.patient_id == patient_id,
                CaregiverInvitation.invitee_email == normalized_email,
                CaregiverInvitation.status == InvitationStatus.PENDING.value,
            )
        ).all()
        for stale in existing_pending:
            stale.status = (
                InvitationStatus.EXPIRED.value
                if _as_utc(stale.expires_at) <= now
                else InvitationStatus.REVOKED.value
            )
            self._db.add(stale)

        invitation = CaregiverInvitation(
            patient_id=patient_id,
            invited_by_user_id=user.id,
            invitee_email=normalized_email,
            invitee_name=payload.invitee_name.strip() if payload.invitee_name else None,
            relationship_label=payload.relationship_label.strip(),
            permission_level=payload.permission_level.value,
            can_manage_memories=payload.can_manage_memories,
            can_manage_consents=payload.can_manage_consents,
            token=secrets.token_urlsafe(32),
            status=InvitationStatus.PENDING.value,
            expires_at=now + timedelta(hours=payload.expires_in_hours),
            note=payload.note.strip() if payload.note else None,
        )
        self._db.add(invitation)
        self._db.flush()
        self._audit.record(
            action="caregiver_invitation.create",
            resource_type="caregiver_invitation",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=invitation.id,
            details={
                "invitee_email": normalized_email,
                "permission_level": invitation.permission_level,
                "expires_at": invitation.expires_at.isoformat(),
            },
            commit=False,
        )
        self._db.commit()
        loaded = self._load_invitation(invitation.id)
        return self._to_invitation_read(loaded, patient_name=ctx.patient.display_name)

    def list_patient_invitations(
        self,
        *,
        user: User,
        patient_id: UUID,
    ) -> list[CaregiverInvitationRead]:
        """List caregiver invitations for a patient, marking past-due pending ones expired."""
        ctx = self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="view"
        )
        rows = list(
            self._db.scalars(
                select(CaregiverInvitation)
                .options(joinedload(CaregiverInvitation.invited_by))
                .where(CaregiverInvitation.patient_id == patient_id)
                .order_by(CaregiverInvitation.created_at.desc())
            ).all()
        )
        self._expire_overdue(rows)
        return [
            self._to_invitation_read(row, patient_name=ctx.patient.display_name)
            for row in rows
        ]

    def list_my_invitations(self, *, user: User) -> list[CaregiverInvitationRead]:
        """List invitations addressed to the currently signed-in user's email."""
        rows = list(
            self._db.scalars(
                select(CaregiverInvitation)
                .options(
                    joinedload(CaregiverInvitation.invited_by),
                    joinedload(CaregiverInvitation.patient),
                )
                .where(CaregiverInvitation.invitee_email == user.email.lower().strip())
                .order_by(CaregiverInvitation.created_at.desc())
            ).all()
        )
        self._expire_overdue(rows)
        return [
            self._to_invitation_read(
                row,
                patient_name=row.patient.display_name if row.patient else None,
            )
            for row in rows
        ]

    def accept_invitation(
        self,
        *,
        user: User,
        invitation_id: UUID | None = None,
        token: str | None = None,
    ) -> CaregiverInvitationRead:
        """Accept a pending, unexpired invitation and grant CaregiverPatientRelationship."""
        if user.role not in {UserRole.CAREGIVER.value, UserRole.ADMINISTRATOR.value}:
            raise AppError(
                message=(
                    "Only caregiver or administrator accounts can accept"
                    " caregiver invitations."
                ),
                code="forbidden_invitation_role",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        inv = self._find_invitation(invitation_id=invitation_id, token=token)
        self._verify_invitee_identity(user=user, inv=inv)
        self._ensure_pending_and_unexpired(inv)

        caregiver = self._db.scalar(select(Caregiver).where(Caregiver.user_id == user.id))
        if caregiver is None:
            caregiver = Caregiver(user_id=user.id)
            self._db.add(caregiver)
            self._db.flush()

        existing_rel = self._db.scalar(
            select(CaregiverPatientRelationship).where(
                CaregiverPatientRelationship.caregiver_id == caregiver.id,
                CaregiverPatientRelationship.patient_id == inv.patient_id,
            )
        )
        if existing_rel is not None:
            existing_rel.relationship_label = inv.relationship_label
            existing_rel.permission_level = inv.permission_level
            existing_rel.can_manage_memories = inv.can_manage_memories
            existing_rel.can_manage_consents = inv.can_manage_consents
            existing_rel.status = RelationshipStatus.ACTIVE.value
            existing_rel.granted_by_user_id = inv.invited_by_user_id
            rel = existing_rel
        else:
            rel = CaregiverPatientRelationship(
                caregiver_id=caregiver.id,
                patient_id=inv.patient_id,
                relationship_label=inv.relationship_label,
                permission_level=inv.permission_level,
                can_manage_memories=inv.can_manage_memories,
                can_manage_consents=inv.can_manage_consents,
                status=RelationshipStatus.ACTIVE.value,
                granted_by_user_id=inv.invited_by_user_id,
            )
            self._db.add(rel)

        now = datetime.now(UTC)
        inv.status = InvitationStatus.ACCEPTED.value
        inv.responded_at = now
        inv.accepted_by_user_id = user.id
        self._db.add(inv)
        self._db.flush()

        self._audit.record(
            action="caregiver_invitation.accept",
            resource_type="caregiver_invitation",
            actor_user_id=user.id,
            patient_id=inv.patient_id,
            resource_id=inv.id,
            details={
                "relationship_id": str(rel.id),
                "permission_level": inv.permission_level,
            },
            commit=False,
        )
        self._db.commit()
        loaded = self._load_invitation(inv.id)
        return self._to_invitation_read(
            loaded,
            patient_name=loaded.patient.display_name if loaded.patient else None,
        )

    def reject_invitation(
        self,
        *,
        user: User,
        invitation_id: UUID,
    ) -> CaregiverInvitationRead:
        """Decline a pending invitation."""
        inv = self._find_invitation(invitation_id=invitation_id, token=None)
        self._verify_invitee_identity(user=user, inv=inv)
        self._ensure_pending_and_unexpired(inv)

        inv.status = InvitationStatus.REJECTED.value
        inv.responded_at = datetime.now(UTC)
        self._db.add(inv)
        self._audit.record(
            action="caregiver_invitation.reject",
            resource_type="caregiver_invitation",
            actor_user_id=user.id,
            patient_id=inv.patient_id,
            resource_id=inv.id,
            details={"invitee_email": inv.invitee_email},
            commit=False,
        )
        self._db.commit()
        loaded = self._load_invitation(inv.id)
        return self._to_invitation_read(
            loaded,
            patient_name=loaded.patient.display_name if loaded.patient else None,
        )

    def revoke_invitation(
        self,
        *,
        user: User,
        patient_id: UUID,
        invitation_id: UUID,
    ) -> CaregiverInvitationRead:
        """Revoke an outstanding pending invitation (primary caregiver or admin)."""
        ctx = self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="manage_caregivers"
        )
        inv = self._load_invitation(invitation_id)
        if inv.patient_id != patient_id:
            raise AppError(
                message="Invitation not found for this patient.",
                code="invitation_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if inv.status != InvitationStatus.PENDING.value:
            raise AppError(
                message="Only pending invitations can be revoked.",
                code="invitation_not_pending",
                status_code=status.HTTP_409_CONFLICT,
            )
        inv.status = InvitationStatus.REVOKED.value
        inv.responded_at = datetime.now(UTC)
        self._db.add(inv)
        self._audit.record(
            action="caregiver_invitation.revoke",
            resource_type="caregiver_invitation",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=inv.id,
            details={"invitee_email": inv.invitee_email},
            commit=False,
        )
        self._db.commit()
        loaded = self._load_invitation(inv.id)
        return self._to_invitation_read(loaded, patient_name=ctx.patient.display_name)

    def revoke_caregiver_access(
        self,
        *,
        user: User,
        patient_id: UUID,
        relationship_id: UUID,
    ) -> CaregiverRelationshipRead:
        """Immediately revoke an existing caregiver's access to a patient."""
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
        if rel.caregiver.user_id == user.id:
            raise AppError(
                message="Primary caregivers cannot revoke their own access.",
                code="cannot_revoke_self",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        previous_status = rel.status
        rel.status = RelationshipStatus.REVOKED.value
        self._db.add(rel)
        self._audit.record(
            action="caregiver.revoke",
            resource_type="caregiver_relationship",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=rel.id,
            details={
                "caregiver_email": rel.caregiver.user.email,
                "previous_status": previous_status,
                "new_status": rel.status,
            },
            commit=False,
        )
        self._db.commit()
        self._db.refresh(rel)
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

    # ------------------------------------------------------------------
    # Contributions & Draft -> Submitted -> Pending Review -> Approved / Rejected
    # ------------------------------------------------------------------

    def list_contributions(
        self,
        *,
        user: User,
        patient_id: UUID,
        stage: ContributionStage | None = None,
    ) -> list[ContributionRead]:
        """List caregiver memory contributions for a patient (patients only see approved)."""
        ctx = self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="view"
        )
        stmt = (
            select(Memory)
            .options(
                joinedload(Memory.category),
                joinedload(Memory.contributor),
                joinedload(Memory.verified_by),
                joinedload(Memory.images).joinedload(MemoryImage.tagged_family_members),
                joinedload(Memory.voice_messages),
            )
            .where(Memory.patient_id == patient_id)
            .order_by(Memory.updated_at.desc(), Memory.created_at.desc())
        )
        if ctx.is_patient_owner:
            stmt = stmt.where(
                Memory.workflow_stage == ContributionStage.APPROVED.value,
                Memory.verification_status == VerificationStatus.VERIFIED.value,
                Memory.consent_status == ConsentStatus.GRANTED.value,
            )
        elif stage is not None:
            stmt = stmt.where(Memory.workflow_stage == stage.value)

        rows = list(self._db.scalars(stmt).unique().all())
        user_names = self._load_reviewer_names(rows)
        return [self._to_contribution_read(row, user_names) for row in rows]

    def create_contribution(
        self,
        *,
        user: User,
        patient_id: UUID,
        payload: ContributionCreate,
    ) -> ContributionRead:
        """Create a family contribution starting in Draft (or Submitted when requested)."""
        self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="manage_memories"
        )
        self._authz.require_consent(patient_id, ConsentScope.MEMORY_STORAGE)

        category = self._resolve_category(payload.category_slug)
        family_members = self._resolve_family_members(patient_id, payload.family_member_ids)
        event_year, date_precision = self._resolve_date_metadata(
            event_date=payload.event_date,
            event_year=payload.event_year,
            date_precision=payload.date_precision,
            approximate_date_label=payload.approximate_date_label,
        )

        now = datetime.now(UTC)
        stage = (
            ContributionStage.SUBMITTED.value
            if payload.submit_immediately
            else ContributionStage.DRAFT.value
        )

        memory = Memory(
            patient_id=patient_id,
            contributor_id=user.id,
            category_id=category.id,
            title=payload.title.strip(),
            description=payload.description.strip(),
            event_date=payload.event_date,
            event_year=event_year,
            date_precision=date_precision,
            approximate_date_label=(
                payload.approximate_date_label.strip() if payload.approximate_date_label else None
            ),
            event_group=payload.event_group.strip() if payload.event_group else None,
            related_people_names=[n.strip() for n in payload.related_people_names if n.strip()],
            verification_status=VerificationStatus.PENDING.value,
            workflow_stage=stage,
            submitted_by_user_id=user.id if payload.submit_immediately else None,
            submitted_at=now if payload.submit_immediately else None,
            consent_status=ConsentStatus.GRANTED.value,
            sync_status=SyncStatus.DELETED.value,
        )
        memory.related_family_members = family_members

        self._db.add(memory)
        self._db.flush()
        self._audit.record(
            action="contribution.create",
            resource_type="memory",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=memory.id,
            details={
                "workflow_stage": stage,
                "category": category.slug,
                "submitted_immediately": payload.submit_immediately,
            },
            commit=False,
        )
        self._db.commit()
        loaded = self._load_contribution(patient_id, memory.id)
        return self._to_contribution_read(loaded, self._load_reviewer_names([loaded]))

    def update_contribution(
        self,
        *,
        user: User,
        patient_id: UUID,
        memory_id: UUID,
        payload: ContributionUpdate,
    ) -> ContributionRead:
        """Edit a draft or rejected contribution prior to submission."""
        ctx = self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="manage_memories"
        )
        memory = self._load_contribution(patient_id, memory_id)
        if not ctx.can_verify_memories and memory.contributor_id != user.id:
            raise AppError(
                message="You can only edit your own memory contributions.",
                code="forbidden_contribution_edit",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        if memory.workflow_stage not in {
            ContributionStage.DRAFT.value,
            ContributionStage.REJECTED.value,
        }:
            raise AppError(
                message="Only draft or rejected contributions can be edited before review.",
                code="contribution_locked_for_review",
                status_code=status.HTTP_409_CONFLICT,
            )

        if payload.title is not None:
            memory.title = payload.title.strip()
        if payload.description is not None:
            memory.description = payload.description.strip()
        if payload.category_slug is not None:
            memory.category_id = self._resolve_category(payload.category_slug).id
        if "event_date" in payload.model_fields_set:
            memory.event_date = payload.event_date
        if "event_year" in payload.model_fields_set:
            memory.event_year = payload.event_year
        if "approximate_date_label" in payload.model_fields_set:
            memory.approximate_date_label = (
                payload.approximate_date_label.strip() if payload.approximate_date_label else None
            )
        if "event_group" in payload.model_fields_set:
            memory.event_group = payload.event_group.strip() if payload.event_group else None
        if any(
            k in payload.model_fields_set
            for k in ("event_date", "event_year", "date_precision", "approximate_date_label")
        ):
            resolved_year, resolved_precision = self._resolve_date_metadata(
                event_date=memory.event_date,
                event_year=memory.event_year,
                date_precision=payload.date_precision,
                approximate_date_label=memory.approximate_date_label,
            )
            memory.event_year = resolved_year
            memory.date_precision = resolved_precision
        if payload.related_people_names is not None:
            memory.related_people_names = [
                n.strip() for n in payload.related_people_names if n.strip()
            ]
        if payload.family_member_ids is not None:
            memory.related_family_members = self._resolve_family_members(
                patient_id, payload.family_member_ids
            )

        self._db.add(memory)
        self._audit.record(
            action="contribution.update_draft",
            resource_type="memory",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=memory.id,
            details={"workflow_stage": memory.workflow_stage},
            commit=False,
        )
        self._db.commit()
        loaded = self._load_contribution(patient_id, memory.id)
        return self._to_contribution_read(loaded, self._load_reviewer_names([loaded]))

    def submit_contribution(
        self,
        *,
        user: User,
        patient_id: UUID,
        memory_id: UUID,
    ) -> ContributionRead:
        """Transition a contribution from Draft (or Rejected) -> Submitted."""
        ctx = self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="manage_memories"
        )
        memory = self._load_contribution(patient_id, memory_id)
        if not ctx.can_verify_memories and memory.contributor_id != user.id:
            raise AppError(
                message="You can only submit your own memory contributions.",
                code="forbidden_contribution_submit",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        if memory.workflow_stage not in {
            ContributionStage.DRAFT.value,
            ContributionStage.REJECTED.value,
        }:
            raise AppError(
                message=(
                    f"Cannot submit contribution from stage '{memory.workflow_stage}'."
                ),
                code="invalid_workflow_transition",
                status_code=status.HTTP_409_CONFLICT,
            )

        previous_stage = memory.workflow_stage
        memory.workflow_stage = ContributionStage.SUBMITTED.value
        memory.verification_status = VerificationStatus.PENDING.value
        memory.submitted_by_user_id = user.id
        memory.submitted_at = datetime.now(UTC)
        memory.rejection_reason = None
        self._db.add(memory)
        self._audit.record(
            action="contribution.submit",
            resource_type="memory",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=memory.id,
            details={"from_stage": previous_stage, "to_stage": memory.workflow_stage},
            commit=False,
        )
        self._db.commit()
        loaded = self._load_contribution(patient_id, memory.id)
        return self._to_contribution_read(loaded, self._load_reviewer_names([loaded]))

    def begin_review(
        self,
        *,
        user: User,
        patient_id: UUID,
        memory_id: UUID,
    ) -> ContributionRead:
        """Transition Submitted -> Pending Review for an eligible caregiver."""
        self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="review_contributions"
        )
        memory = self._load_contribution(patient_id, memory_id)
        if memory.contributor_id == user.id:
            raise AppError(
                message="You cannot review your own contribution.",
                code="cannot_review_own_contribution",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        if memory.workflow_stage != ContributionStage.SUBMITTED.value:
            raise AppError(
                message="Only submitted contributions can be moved to Pending Review.",
                code="invalid_workflow_transition",
                status_code=status.HTTP_409_CONFLICT,
            )
        memory.workflow_stage = ContributionStage.PENDING_REVIEW.value
        memory.reviewed_by_user_id = user.id
        memory.reviewed_at = datetime.now(UTC)
        self._db.add(memory)
        self._audit.record(
            action="contribution.begin_review",
            resource_type="memory",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=memory.id,
            details={"from_stage": "submitted", "to_stage": "pending_review"},
            commit=False,
        )
        self._db.commit()
        loaded = self._load_contribution(patient_id, memory.id)
        return self._to_contribution_read(loaded, self._load_reviewer_names([loaded]))

    def review_contribution(
        self,
        *,
        user: User,
        patient_id: UUID,
        memory_id: UUID,
        payload: ContributionReviewRequest,
    ) -> ContributionRead:
        """Review a submitted/pending contribution as an eligible caregiver."""
        self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="review_contributions"
        )
        memory = self._load_contribution(patient_id, memory_id)
        if memory.contributor_id == user.id:
            raise AppError(
                message="You cannot review your own contribution.",
                code="cannot_review_own_contribution",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        if memory.workflow_stage not in {
            ContributionStage.SUBMITTED.value,
            ContributionStage.PENDING_REVIEW.value,
        }:
            raise AppError(
                message=(
                    "Contributions must be submitted before review "
                    f"(current stage: '{memory.workflow_stage}')."
                ),
                code="invalid_workflow_transition",
                status_code=status.HTTP_409_CONFLICT,
            )

        previous_stage = memory.workflow_stage
        now = datetime.now(UTC)
        memory.reviewed_by_user_id = user.id
        memory.reviewed_at = now
        if payload.review_notes is not None:
            memory.review_notes = payload.review_notes.strip() or None

        if payload.decision == ContributionStage.PENDING_REVIEW.value:
            memory.workflow_stage = ContributionStage.PENDING_REVIEW.value
            memory.verification_status = VerificationStatus.PENDING.value
            audit_action = "contribution.pending_review"
        elif payload.decision == ContributionStage.APPROVED.value:
            memory.workflow_stage = ContributionStage.APPROVED.value
            memory.verification_status = VerificationStatus.VERIFIED.value
            memory.verified_by_user_id = user.id
            memory.verified_at = now
            memory.rejection_reason = None
            audit_action = "contribution.approve"
        else:
            memory.workflow_stage = ContributionStage.REJECTED.value
            memory.verification_status = VerificationStatus.REJECTED.value
            memory.verified_by_user_id = user.id
            memory.verified_at = now
            memory.rejection_reason = (
                payload.rejection_reason.strip()
                if payload.rejection_reason
                else (payload.review_notes.strip() if payload.review_notes else None)
            )
            audit_action = "contribution.reject"

        self._db.add(memory)
        self._audit.record(
            action=audit_action,
            resource_type="memory",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=memory.id,
            details={
                "from_stage": previous_stage,
                "to_stage": memory.workflow_stage,
                "review_notes": memory.review_notes,
                "rejection_reason": memory.rejection_reason,
            },
            commit=False,
        )
        self._db.commit()

        loaded = self._load_contribution(patient_id, memory.id)
        self._sync_memory_index(loaded)
        loaded = self._load_contribution(patient_id, memory.id)
        return self._to_contribution_read(loaded, self._load_reviewer_names([loaded]))

    # ------------------------------------------------------------------
    # Voluntary Voice Messages
    # ------------------------------------------------------------------

    def upload_voice_message(
        self,
        *,
        user: User,
        patient_id: UUID,
        title: str,
        content: bytes,
        filename: str,
        mime_type: str,
        memory_id: UUID | None = None,
        transcript: str | None = None,
        duration_seconds: int | None = None,
    ) -> VoiceContributionRead:
        """Store a voluntary caregiver/family voice message optionally attached to a memory."""
        self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="manage_memories"
        )
        self._authz.require_consent(patient_id, ConsentScope.MEDIA_STORAGE)
        if memory_id is not None:
            self._load_contribution(patient_id, memory_id)

        storage_key, checksum, byte_size = self._storage.save_voice_message(
            patient_id=patient_id,
            target_id=memory_id or patient_id,
            content=content,
            mime_type=mime_type,
        )

        voice = VoiceRecording(
            patient_id=patient_id,
            memory_id=memory_id,
            recorded_by_user_id=user.id,
            title=title.strip() or "Family Voice Message",
            transcript=transcript.strip() if transcript else None,
            storage_key=storage_key,
            original_filename=(filename or "voice.webm")[:255],
            mime_type=(mime_type or "audio/webm").split(";")[0].strip().lower(),
            file_size_bytes=byte_size,
            duration_seconds=duration_seconds,
            consent_status=ConsentStatus.GRANTED.value,
        )
        self._db.add(voice)
        self._db.flush()
        self._audit.record(
            action="contribution.voice_upload",
            resource_type="voice_recording",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=voice.id,
            details={
                "memory_id": str(memory_id) if memory_id else None,
                "checksum_sha256": checksum,
                "bytes": byte_size,
            },
            commit=False,
        )
        self._db.commit()
        self._db.refresh(voice)
        return self._to_voice_read(voice, recorded_by_name=user.full_name)

    def get_voice_message_content(
        self,
        *,
        user: User,
        patient_id: UUID,
        voice_id: UUID,
    ) -> tuple[VoiceRecording, bytes]:
        """Authorize patient view access and return stored voluntary audio bytes."""
        ctx = self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="view"
        )
        voice = self._db.scalar(
            select(VoiceRecording).where(
                VoiceRecording.id == voice_id,
                VoiceRecording.patient_id == patient_id,
            )
        )
        if voice is None:
            raise AppError(
                message="Voice message not found for this patient.",
                code="voice_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if ctx.is_patient_owner and voice.memory_id is not None:
            mem = self._load_contribution(patient_id, voice.memory_id)
            if (
                mem.workflow_stage != ContributionStage.APPROVED.value
                or mem.verification_status != VerificationStatus.VERIFIED.value
            ):
                raise AppError(
                    message="Voice message linked to an unapproved memory cannot be played yet.",
                    code="voice_not_accessible",
                    status_code=status.HTTP_403_FORBIDDEN,
                )
        data = self._storage.read_bytes(voice.storage_key)
        return voice, data

    # ------------------------------------------------------------------
    # Aggregated Caregiver Network Dashboard
    # ------------------------------------------------------------------

    def get_dashboard(self, *, user: User, patient_id: UUID) -> CaregiverDashboardResponse:
        """Build the unified Caregiver Dashboard across directory, invites, queues, and audits."""
        ctx = self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="view"
        )
        if ctx.is_patient_owner:
            raise AppError(
                message="The Caregiver Contribution Dashboard is restricted to caregivers.",
                code="forbidden_dashboard_access",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        family_members = list(
            self._db.scalars(
                select(FamilyMember)
                .where(FamilyMember.patient_id == patient_id)
                .order_by(FamilyMember.full_name)
            ).all()
        )
        relationships = list(
            self._db.scalars(
                select(CaregiverPatientRelationship)
                .options(
                    joinedload(CaregiverPatientRelationship.caregiver).joinedload(Caregiver.user)
                )
                .where(CaregiverPatientRelationship.patient_id == patient_id)
                .order_by(CaregiverPatientRelationship.created_at)
            ).all()
        )
        invitations = self.list_patient_invitations(user=user, patient_id=patient_id)
        all_contributions = self.list_contributions(user=user, patient_id=patient_id)

        drafts = [c for c in all_contributions if c.workflow_stage == ContributionStage.DRAFT]
        pending = [
            c
            for c in all_contributions
            if c.workflow_stage
            in {ContributionStage.SUBMITTED, ContributionStage.PENDING_REVIEW}
        ]
        approved = [
            c for c in all_contributions if c.workflow_stage == ContributionStage.APPROVED
        ]
        rejected = [
            c for c in all_contributions if c.workflow_stage == ContributionStage.REJECTED
        ]

        voices = list(
            self._db.scalars(
                select(VoiceRecording)
                .where(VoiceRecording.patient_id == patient_id)
                .order_by(VoiceRecording.created_at.desc())
            ).all()
        )
        recorder_ids = {v.recorded_by_user_id for v in voices}
        user_lookup: dict[UUID, str] = {}
        if recorder_ids:
            for u in self._db.scalars(select(User).where(User.id.in_(recorder_ids))).all():
                user_lookup[u.id] = u.full_name

        audit_logs = list(
            self._db.scalars(
                select(AuditLog)
                .where(AuditLog.patient_id == patient_id)
                .order_by(AuditLog.created_at.desc())
                .limit(60)
            ).all()
        )

        return CaregiverDashboardResponse(
            patient_id=patient_id,
            family_members=[FamilyMemberRead.model_validate(m) for m in family_members],
            caregivers=[
                CaregiverRelationshipRead(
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
                for rel in relationships
            ],
            invitations=invitations,
            draft_submissions=drafts,
            pending_submissions=pending,
            approved_submissions=approved,
            rejected_submissions=rejected,
            voice_messages=[
                self._to_voice_read(v, recorded_by_name=user_lookup.get(v.recorded_by_user_id))
                for v in voices
            ],
            contribution_history=[AuditLogRead.model_validate(log) for log in audit_logs],
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _find_invitation(
        self,
        *,
        invitation_id: UUID | None,
        token: str | None,
    ) -> CaregiverInvitation:
        stmt = select(CaregiverInvitation).options(
            joinedload(CaregiverInvitation.invited_by),
            joinedload(CaregiverInvitation.patient),
        )
        if invitation_id is not None:
            stmt = stmt.where(CaregiverInvitation.id == invitation_id)
        elif token is not None:
            stmt = stmt.where(CaregiverInvitation.token == token.strip())
        inv = self._db.scalar(stmt)
        if inv is None:
            raise AppError(
                message="Caregiver invitation not found.",
                code="invitation_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return inv

    def _load_invitation(self, invitation_id: UUID) -> CaregiverInvitation:
        inv = self._db.scalar(
            select(CaregiverInvitation)
            .options(
                joinedload(CaregiverInvitation.invited_by),
                joinedload(CaregiverInvitation.patient),
            )
            .where(CaregiverInvitation.id == invitation_id)
        )
        if inv is None:
            raise AppError(
                message="Caregiver invitation not found.",
                code="invitation_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return inv

    @staticmethod
    def _verify_invitee_identity(*, user: User, inv: CaregiverInvitation) -> None:
        if user.role == UserRole.ADMINISTRATOR.value:
            return
        if user.email.lower().strip() != inv.invitee_email.lower().strip():
            raise AppError(
                message="This invitation is addressed to a different email account.",
                code="forbidden_invitation_recipient",
                status_code=status.HTTP_403_FORBIDDEN,
            )

    def _ensure_pending_and_unexpired(self, inv: CaregiverInvitation) -> None:
        now = datetime.now(UTC)
        if inv.status == InvitationStatus.PENDING.value and _as_utc(inv.expires_at) <= now:
            inv.status = InvitationStatus.EXPIRED.value
            self._db.add(inv)
            self._db.commit()
            raise AppError(
                message="This caregiver invitation has expired.",
                code="invitation_expired",
                status_code=status.HTTP_410_GONE,
            )
        if inv.status == InvitationStatus.EXPIRED.value:
            raise AppError(
                message="This caregiver invitation has expired.",
                code="invitation_expired",
                status_code=status.HTTP_410_GONE,
            )
        if inv.status != InvitationStatus.PENDING.value:
            raise AppError(
                message=f"Invitation is already '{inv.status}'.",
                code="invitation_not_pending",
                status_code=status.HTTP_409_CONFLICT,
            )

    def _expire_overdue(self, rows: list[CaregiverInvitation]) -> None:
        now = datetime.now(UTC)
        changed = False
        for row in rows:
            if row.status == InvitationStatus.PENDING.value and _as_utc(row.expires_at) <= now:
                row.status = InvitationStatus.EXPIRED.value
                self._db.add(row)
                changed = True
        if changed:
            self._db.commit()

    def _sync_memory_index(self, memory: Memory) -> None:
        semantic_allowed = self._authz.is_consent_granted(
            memory.patient_id, ConsentScope.SEMANTIC_INDEXING
        )
        should_index = (
            semantic_allowed
            and memory.consent_status == ConsentStatus.GRANTED.value
            and memory.verification_status == VerificationStatus.VERIFIED.value
            and memory.workflow_stage == ContributionStage.APPROVED.value
        )
        if should_index:
            if self._qdrant.upsert_memory(memory):
                memory.qdrant_point_id = memory.id
                memory.sync_status = SyncStatus.SYNCED.value
            else:
                memory.sync_status = SyncStatus.FAILED.value
        else:
            if self._qdrant.delete_memory(memory.patient_id, memory.id):
                memory.qdrant_point_id = None
                memory.sync_status = SyncStatus.DELETED.value
            else:
                memory.sync_status = SyncStatus.FAILED.value
        self._db.add(memory)
        self._db.commit()

    def _load_contribution(self, patient_id: UUID, memory_id: UUID) -> Memory:
        memory = self._db.scalar(
            select(Memory)
            .options(
                joinedload(Memory.category),
                joinedload(Memory.contributor),
                joinedload(Memory.verified_by),
                joinedload(Memory.images).joinedload(MemoryImage.tagged_family_members),
                joinedload(Memory.related_family_members),
                joinedload(Memory.voice_messages),
            )
            .where(Memory.id == memory_id, Memory.patient_id == patient_id)
        )
        if memory is None:
            raise AppError(
                message="Contribution memory not found for this patient.",
                code="contribution_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return memory

    def _resolve_category(self, slug: str) -> MemoryCategory:
        cat = self._db.scalar(
            select(MemoryCategory).where(MemoryCategory.slug == slug.lower().strip())
        )
        if cat is None:
            raise AppError(
                message=f"Unknown memory category '{slug}'.",
                code="invalid_category",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        return cat

    def _resolve_family_members(
        self,
        patient_id: UUID,
        family_member_ids: list[UUID],
    ) -> list[FamilyMember]:
        if not family_member_ids:
            return []
        members = list(
            self._db.scalars(
                select(FamilyMember).where(
                    FamilyMember.patient_id == patient_id,
                    FamilyMember.id.in_(family_member_ids),
                )
            ).all()
        )
        if len(members) != len(set(family_member_ids)):
            raise AppError(
                message="One or more family_member_ids do not belong to this patient.",
                code="invalid_family_member",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        return members

    @staticmethod
    def _resolve_date_metadata(
        *,
        event_date: object | None,
        event_year: int | None,
        date_precision: str | None,
        approximate_date_label: str | None,
    ) -> tuple[int | None, str]:
        if event_date is not None:
            year = event_year or getattr(event_date, "year", None)
            return year, date_precision or "exact"
        if event_year is not None or (approximate_date_label and approximate_date_label.strip()):
            return event_year, date_precision or "approximate"
        return None, date_precision or "unknown"

    def _load_reviewer_names(self, rows: list[Memory]) -> dict[UUID, str]:
        user_ids: set[UUID] = set()
        for mem in rows:
            if mem.reviewed_by_user_id:
                user_ids.add(mem.reviewed_by_user_id)
            for v in mem.voice_messages or []:
                user_ids.add(v.recorded_by_user_id)
        if not user_ids:
            return {}
        return {
            u.id: u.full_name
            for u in self._db.scalars(select(User).where(User.id.in_(user_ids))).all()
        }

    @staticmethod
    def _to_invitation_read(
        inv: CaregiverInvitation,
        *,
        patient_name: str | None = None,
    ) -> CaregiverInvitationRead:
        return CaregiverInvitationRead(
            id=inv.id,
            patient_id=inv.patient_id,
            patient_name=patient_name,
            invited_by_user_id=inv.invited_by_user_id,
            invited_by_name=inv.invited_by.full_name if inv.invited_by else None,
            invitee_email=inv.invitee_email,
            invitee_name=inv.invitee_name,
            relationship_label=inv.relationship_label,
            permission_level=inv.permission_level,
            can_manage_memories=inv.can_manage_memories,
            can_manage_consents=inv.can_manage_consents,
            token=inv.token,
            status=inv.status,
            expires_at=inv.expires_at,
            responded_at=inv.responded_at,
            accepted_by_user_id=inv.accepted_by_user_id,
            note=inv.note,
            created_at=inv.created_at,
        )

    @staticmethod
    def _to_voice_read(
        voice: VoiceRecording,
        *,
        recorded_by_name: str | None = None,
    ) -> VoiceContributionRead:
        return VoiceContributionRead(
            id=voice.id,
            patient_id=voice.patient_id,
            memory_id=voice.memory_id,
            recorded_by_user_id=voice.recorded_by_user_id,
            recorded_by_name=recorded_by_name,
            title=voice.title,
            transcript=voice.transcript,
            original_filename=voice.original_filename,
            mime_type=voice.mime_type,
            file_size_bytes=voice.file_size_bytes,
            duration_seconds=voice.duration_seconds,
            consent_status=voice.consent_status,
            created_at=voice.created_at,
        )

    def _to_contribution_read(
        self,
        memory: Memory,
        user_names: dict[UUID, str],
    ) -> ContributionRead:
        return ContributionRead(
            id=memory.id,
            patient_id=memory.patient_id,
            contributor_id=memory.contributor_id,
            contributor_name=memory.contributor.full_name if memory.contributor else None,
            contributor_email=memory.contributor.email if memory.contributor else None,
            category_slug=memory.category.slug if memory.category else "family",
            category_name=memory.category.name if memory.category else "Family",
            title=memory.title,
            description=memory.description,
            event_date=memory.event_date,
            event_year=memory.event_year,
            date_precision=memory.date_precision,
            approximate_date_label=memory.approximate_date_label,
            event_group=memory.event_group,
            related_people_names=list(memory.related_people_names or []),
            workflow_stage=ContributionStage(memory.workflow_stage),
            verification_status=memory.verification_status,
            consent_status=memory.consent_status,
            submitted_by_user_id=memory.submitted_by_user_id,
            submitted_at=memory.submitted_at,
            reviewed_by_user_id=memory.reviewed_by_user_id,
            reviewed_by_name=(
                user_names.get(memory.reviewed_by_user_id)
                if memory.reviewed_by_user_id
                else None
            ),
            reviewed_at=memory.reviewed_at,
            review_notes=memory.review_notes,
            rejection_reason=memory.rejection_reason,
            images=[MemoryImageRead.model_validate(img) for img in (memory.images or [])],
            voice_messages=[
                self._to_voice_read(
                    v,
                    recorded_by_name=user_names.get(v.recorded_by_user_id),
                )
                for v in (memory.voice_messages or [])
            ],
            created_at=memory.created_at,
            updated_at=memory.updated_at,
        )
