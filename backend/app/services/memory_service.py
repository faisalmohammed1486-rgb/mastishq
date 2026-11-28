"""Memory CRUD, photograph management, verification, and Qdrant synchronization service."""

from datetime import UTC, date, datetime
from uuid import UUID

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import AppError
from app.models import FamilyMember, Memory, MemoryCategory, MemoryImage, User
from app.models.enums import (
    ConsentScope,
    ConsentStatus,
    ContributionStage,
    SyncStatus,
    UserRole,
    VerificationStatus,
)
from app.repositories.storage import LocalObjectStorage
from app.schemas.memory import (
    MemoryCreate,
    MemoryUpdate,
    MemoryVerifyRequest,
    PhotographUpdateRequest,
)
from app.services.audit_service import AuditService
from app.services.authorization_service import AuthorizationService
from app.services.qdrant_service import QdrantMemoryStore


class MemoryService:
    """Manages patient-scoped memories, photographs, verification, and vector sync."""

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

    def list_categories(self) -> list[MemoryCategory]:
        """Return all available memory categories."""
        return list(
            self._db.scalars(select(MemoryCategory).order_by(MemoryCategory.name)).all()
        )

    def list_memories(
        self,
        *,
        user: User,
        patient_id: UUID,
        category_slug: str | None = None,
        verification_status: VerificationStatus | None = None,
    ) -> list[Memory]:
        """List memories for an authorized patient with role-appropriate filtering."""
        ctx = self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="view"
        )

        stmt = (
            select(Memory)
            .options(
                joinedload(Memory.category),
                joinedload(Memory.images).joinedload(MemoryImage.tagged_family_members),
                joinedload(Memory.related_family_members),
            )
            .where(Memory.patient_id == patient_id)
            .order_by(
                Memory.event_date.desc().nullslast(),
                Memory.event_year.desc().nullslast(),
                Memory.created_at.desc(),
            )
        )

        if ctx.is_patient_owner:
            stmt = stmt.where(
                Memory.verification_status == VerificationStatus.VERIFIED.value,
                Memory.consent_status == ConsentStatus.GRANTED.value,
            )
        elif verification_status is not None:
            stmt = stmt.where(Memory.verification_status == verification_status.value)

        if category_slug:
            stmt = stmt.join(MemoryCategory, Memory.category_id == MemoryCategory.id).where(
                MemoryCategory.slug == category_slug
            )

        return list(self._db.scalars(stmt).unique().all())

    def get_memory(self, *, user: User, patient_id: UUID, memory_id: UUID) -> Memory:
        """Fetch a single patient-scoped memory."""
        ctx = self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="view"
        )
        memory = self._load_memory(patient_id, memory_id)
        if ctx.is_patient_owner and (
            memory.verification_status != VerificationStatus.VERIFIED.value
            or memory.consent_status != ConsentStatus.GRANTED.value
        ):
            raise AppError(
                message="Memory is not available for patient viewing.",
                code="memory_not_accessible",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        return memory

    def create_memory(
        self,
        *,
        user: User,
        patient_id: UUID,
        payload: MemoryCreate,
    ) -> Memory:
        """Create a new memory for a patient and synchronize with Qdrant if consented."""
        ctx = self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="manage_memories"
        )
        self._authz.require_consent(patient_id, ConsentScope.MEMORY_STORAGE)

        category = self._resolve_category(payload.category_slug)
        family_members = self._resolve_family_members(patient_id, payload.family_member_ids)

        auto_verify = ctx.can_verify_memories or user.role == UserRole.ADMINISTRATOR.value
        verification = (
            VerificationStatus.VERIFIED.value
            if auto_verify
            else VerificationStatus.PENDING.value
        )

        event_year, date_precision = self._resolve_date_metadata(
            event_date=payload.event_date,
            event_year=payload.event_year,
            date_precision=payload.date_precision,
            approximate_date_label=payload.approximate_date_label,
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
            related_people_names=[
                name.strip() for name in payload.related_people_names if name.strip()
            ],
            verification_status=verification,
            verified_by_user_id=user.id if auto_verify else None,
            verified_at=datetime.now(UTC) if auto_verify else None,
            workflow_stage=(
                ContributionStage.APPROVED.value
                if auto_verify
                else ContributionStage.PENDING_REVIEW.value
            ),
            submitted_by_user_id=user.id,
            submitted_at=datetime.now(UTC),
            reviewed_by_user_id=user.id if auto_verify else None,
            reviewed_at=datetime.now(UTC) if auto_verify else None,
            consent_status=payload.consent_status.value,
            sync_status=SyncStatus.PENDING.value,
        )
        memory.related_family_members = family_members

        self._db.add(memory)
        self._db.flush()
        self._audit.record(
            action="memory.create",
            resource_type="memory",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=memory.id,
            details={"category": category.slug, "verification_status": verification},
            commit=False,
        )
        self._db.commit()

        loaded = self._load_memory(patient_id, memory.id)
        self._sync_single_memory(loaded)
        return self._load_memory(patient_id, memory.id)

    def update_memory(
        self,
        *,
        user: User,
        patient_id: UUID,
        memory_id: UUID,
        payload: MemoryUpdate,
    ) -> Memory:
        """Update memory fields and re-synchronize Qdrant."""
        ctx = self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="manage_memories"
        )
        memory = self._load_memory(patient_id, memory_id)

        if (
            not ctx.can_verify_memories
            and memory.contributor_id != user.id
            and user.role != UserRole.ADMINISTRATOR.value
        ):
            raise AppError(
                message="Contributors can only edit memories they submitted.",
                code="forbidden_memory_edit",
                status_code=status.HTTP_403_FORBIDDEN,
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
                name.strip() for name in payload.related_people_names if name.strip()
            ]
        if payload.family_member_ids is not None:
            memory.related_family_members = self._resolve_family_members(
                patient_id, payload.family_member_ids
            )
        if payload.consent_status is not None:
            memory.consent_status = payload.consent_status.value

        self._db.add(memory)
        self._audit.record(
            action="memory.update",
            resource_type="memory",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=memory.id,
            commit=False,
        )
        self._db.commit()

        loaded = self._load_memory(patient_id, memory.id)
        self._sync_single_memory(loaded)
        return self._load_memory(patient_id, memory.id)

    def verify_memory(
        self,
        *,
        user: User,
        patient_id: UUID,
        memory_id: UUID,
        payload: MemoryVerifyRequest,
    ) -> Memory:
        """Approve or reject a submitted memory (primary caregiver or admin)."""
        self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="verify_memories"
        )
        memory = self._load_memory(patient_id, memory_id)
        now = datetime.now(UTC)
        memory.verification_status = payload.verification_status.value
        memory.verified_by_user_id = user.id
        memory.verified_at = now
        memory.reviewed_by_user_id = user.id
        memory.reviewed_at = now
        if payload.verification_status == VerificationStatus.VERIFIED:
            memory.workflow_stage = ContributionStage.APPROVED.value
        elif payload.verification_status == VerificationStatus.REJECTED:
            memory.workflow_stage = ContributionStage.REJECTED.value
        else:
            memory.workflow_stage = ContributionStage.PENDING_REVIEW.value

        self._db.add(memory)
        self._audit.record(
            action="memory.verify",
            resource_type="memory",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=memory.id,
            details={"verification_status": payload.verification_status.value},
            commit=False,
        )
        self._db.commit()

        loaded = self._load_memory(patient_id, memory.id)
        self._sync_single_memory(loaded)
        return self._load_memory(patient_id, memory.id)

    def delete_memory(self, *, user: User, patient_id: UUID, memory_id: UUID) -> None:
        """Delete a memory from PostgreSQL, local object storage, and Qdrant."""
        ctx = self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="manage_memories"
        )
        memory = self._load_memory(patient_id, memory_id)
        if not ctx.can_verify_memories and memory.contributor_id != user.id:
            raise AppError(
                message="Only primary caregivers or the original contributor can delete a memory.",
                code="forbidden_memory_delete",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        storage_keys = [img.storage_key for img in memory.images]
        self._db.delete(memory)
        self._audit.record(
            action="memory.delete",
            resource_type="memory",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=memory_id,
            commit=False,
        )
        self._db.commit()

        self._qdrant.delete_memory(patient_id, memory_id)
        for key in storage_keys:
            self._storage.delete_object(key)

    def list_photographs(self, *, user: User, patient_id: UUID) -> list[MemoryImage]:
        """List all photographs for a patient, respecting patient visibility rules."""
        ctx = self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="view"
        )
        stmt = (
            select(MemoryImage)
            .options(joinedload(MemoryImage.tagged_family_members))
            .where(MemoryImage.patient_id == patient_id)
            .order_by(MemoryImage.taken_date.desc().nullslast(), MemoryImage.created_at.desc())
        )
        if ctx.is_patient_owner:
            stmt = stmt.join(Memory, MemoryImage.memory_id == Memory.id).where(
                Memory.verification_status == VerificationStatus.VERIFIED.value,
                Memory.consent_status == ConsentStatus.GRANTED.value,
            )
        return list(self._db.scalars(stmt).unique().all())

    def attach_image(
        self,
        *,
        user: User,
        patient_id: UUID,
        memory_id: UUID | None,
        filename: str,
        content: bytes,
        mime_type: str,
        caption: str | None = None,
        description: str | None = None,
        taken_date: date | None = None,
        taken_date_label: str | None = None,
        family_member_ids: list[UUID] | None = None,
    ) -> MemoryImage:
        """Persist a validated photograph and attach caregiver-supplied metadata."""
        self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="manage_memories"
        )
        self._authz.require_consent(patient_id, ConsentScope.MEDIA_STORAGE)
        if memory_id is not None:
            self._load_memory(patient_id, memory_id)

        tagged_members = self._resolve_family_members(patient_id, family_member_ids or [])
        target_bucket = memory_id or patient_id
        storage_key, checksum, byte_size = self._storage.save_memory_image(
            patient_id=patient_id,
            memory_id=target_bucket,
            content=content,
            mime_type=mime_type,
        )

        image = MemoryImage(
            memory_id=memory_id,
            patient_id=patient_id,
            uploaded_by_user_id=user.id,
            storage_key=storage_key,
            original_filename=filename[:255] or "upload",
            mime_type=mime_type,
            file_size_bytes=byte_size,
            checksum_sha256=checksum,
            caption=caption.strip() if caption else None,
            description=description.strip() if description else None,
            taken_date=taken_date,
            taken_date_label=taken_date_label.strip() if taken_date_label else None,
        )
        image.tagged_family_members = tagged_members

        self._db.add(image)
        self._db.flush()
        self._audit.record(
            action="memory.image_upload",
            resource_type="memory_image",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=image.id,
            details={
                "memory_id": str(memory_id) if memory_id else None,
                "mime_type": mime_type,
                "bytes": byte_size,
            },
            commit=False,
        )
        self._db.commit()
        if memory_id is not None:
            self._sync_single_memory(self._load_memory(patient_id, memory_id))
        return self._load_image(patient_id, image.id)

    def update_photograph(
        self,
        *,
        user: User,
        patient_id: UUID,
        image_id: UUID,
        payload: PhotographUpdateRequest,
    ) -> MemoryImage:
        """Update caregiver-entered caption, date, description, and family member tags."""
        self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="manage_memories"
        )
        image = self._load_image(patient_id, image_id)

        if "caption" in payload.model_fields_set:
            image.caption = payload.caption.strip() if payload.caption else None
        if "description" in payload.model_fields_set:
            image.description = payload.description.strip() if payload.description else None
        if "taken_date" in payload.model_fields_set:
            image.taken_date = payload.taken_date
        if "taken_date_label" in payload.model_fields_set:
            image.taken_date_label = (
                payload.taken_date_label.strip() if payload.taken_date_label else None
            )
        if payload.family_member_ids is not None:
            image.tagged_family_members = self._resolve_family_members(
                patient_id, payload.family_member_ids
            )

        self._db.add(image)
        self._audit.record(
            action="memory.image_update",
            resource_type="memory_image",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=image.id,
            commit=False,
        )
        self._db.commit()
        if image.memory_id is not None:
            self._sync_single_memory(self._load_memory(patient_id, image.memory_id))
        return self._load_image(patient_id, image.id)

    def link_photograph_to_memory(
        self,
        *,
        user: User,
        patient_id: UUID,
        image_id: UUID,
        memory_id: UUID,
    ) -> MemoryImage:
        """Link an existing patient photograph to a memory owned by the same patient."""
        self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="manage_memories"
        )
        image = self._load_image(patient_id, image_id)
        self._load_memory(patient_id, memory_id)
        image.memory_id = memory_id

        self._db.add(image)
        self._audit.record(
            action="memory.image_link",
            resource_type="memory_image",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=image.id,
            details={"memory_id": str(memory_id)},
            commit=False,
        )
        self._db.commit()
        if memory_id is not None:
            self._sync_single_memory(self._load_memory(patient_id, memory_id))
        return self._load_image(patient_id, image.id)

    def get_image_content(
        self,
        *,
        user: User,
        patient_id: UUID,
        image_id: UUID,
        memory_id: UUID | None = None,
    ) -> tuple[MemoryImage, bytes]:
        """Authorize patient access and return stored image metadata + raw bytes."""
        ctx = self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="view"
        )
        stmt = select(MemoryImage).where(
            MemoryImage.id == image_id,
            MemoryImage.patient_id == patient_id,
        )
        if memory_id is not None:
            stmt = stmt.where(MemoryImage.memory_id == memory_id)

        image = self._db.scalar(stmt)
        if image is None:
            raise AppError(
                message="Image not found for this patient.",
                code="image_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        if ctx.is_patient_owner:
            if image.memory_id is None:
                raise AppError(
                    message="Unlinked photograph is not available in Patient Mode.",
                    code="image_not_accessible",
                    status_code=status.HTTP_403_FORBIDDEN,
                )
            self.get_memory(user=user, patient_id=patient_id, memory_id=image.memory_id)

        data = self._storage.read_bytes(image.storage_key)
        return image, data

    def _sync_single_memory(self, memory: Memory) -> None:
        semantic_allowed = self._authz.is_consent_granted(
            memory.patient_id, ConsentScope.SEMANTIC_INDEXING
        )
        should_index = (
            semantic_allowed
            and memory.consent_status == ConsentStatus.GRANTED.value
            and memory.verification_status != VerificationStatus.REJECTED.value
            and memory.workflow_stage
            not in {ContributionStage.DRAFT.value, ContributionStage.REJECTED.value}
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

    def _load_memory(self, patient_id: UUID, memory_id: UUID) -> Memory:
        memory = self._db.scalar(
            select(Memory)
            .options(
                joinedload(Memory.category),
                joinedload(Memory.images).joinedload(MemoryImage.tagged_family_members),
                joinedload(Memory.related_family_members),
            )
            .where(Memory.id == memory_id, Memory.patient_id == patient_id)
        )
        if memory is None:
            raise AppError(
                message="Memory not found.",
                code="memory_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return memory

    def _load_image(self, patient_id: UUID, image_id: UUID) -> MemoryImage:
        image = self._db.scalar(
            select(MemoryImage)
            .options(joinedload(MemoryImage.tagged_family_members))
            .where(MemoryImage.id == image_id, MemoryImage.patient_id == patient_id)
        )
        if image is None:
            raise AppError(
                message="Photograph not found.",
                code="image_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return image

    def _resolve_category(self, slug: str) -> MemoryCategory:
        category = self._db.scalar(
            select(MemoryCategory).where(MemoryCategory.slug == slug.lower().strip())
        )
        if category is None:
            raise AppError(
                message=f"Unknown memory category '{slug}'.",
                code="invalid_category",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        return category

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
        event_date: date | None,
        event_year: int | None,
        date_precision: str | None,
        approximate_date_label: str | None,
    ) -> tuple[int | None, str]:
        if event_date is not None:
            return event_year or event_date.year, date_precision or "exact"
        if event_year is not None or (approximate_date_label and approximate_date_label.strip()):
            return event_year, date_precision or "approximate"
        return None, date_precision or "unknown"
