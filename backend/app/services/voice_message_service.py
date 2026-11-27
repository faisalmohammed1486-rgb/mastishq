"""Phase 08 — Familiar Voice Messages service.

Provides upload, retrieval, management (availability, scheduling,
memory/family-member association), consent revocation, and secure deletion.

Design constraints
------------------
- Audio is served only to users with an active caregiver-patient relationship
  or as a patient-owner.
- Consent must be explicitly acknowledged at upload time.
- Revoked recordings are retained until explicitly deleted by an authorised
  caregiver (audit trail is preserved).
- Patients may play back only available, non-revoked recordings.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import AppError
from app.models.caregiver import FamilyMember
from app.models.companion import VoiceRecording
from app.models.enums import ConsentStatus
from app.models.memory import Memory
from app.models.user import User
from app.repositories.storage import LocalObjectStorage
from app.schemas.voice_messages import (
    FamilyMemberSummary,
    VoiceMessageRead,
    VoiceMessageUpdate,
)
from app.services.audit_service import AuditService
from app.services.authorization_service import AuthorizationService, PatientContext


class FamiliarVoiceService:
    """Manage voluntary family voice message recordings for a patient."""

    def __init__(self, *, db: Session, storage: LocalObjectStorage) -> None:
        self._db = db
        self._storage = storage
        self._auth_svc = AuthorizationService(db=db)

    # ------------------------------------------------------------------
    # Upload
    # ------------------------------------------------------------------

    def upload(
        self,
        *,
        user: User,
        patient_id: UUID,
        audio_bytes: bytes,
        mime_type: str,
        filename: str,
        title: str,
        description: str | None,
        consent_acknowledged: bool,
        memory_id: UUID | None,
        family_member_id: UUID | None,
        scheduled_playback_at: datetime | None,
    ) -> VoiceMessageRead:
        """Validate consent, store audio, and persist metadata."""
        if not consent_acknowledged:
            raise AppError(
                message=(
                    "You must acknowledge consent before uploading a voice recording. "
                    "Please check the consent box and try again."
                ),
                code="consent_not_acknowledged",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )

        ctx = self._auth_svc.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="manage_memories"
        )
        _ = ctx  # access check performed inside resolve_patient_access

        # Validate optional family_member_id and memory_id belong to this patient
        if family_member_id is not None:
            self._verify_family_member(patient_id, family_member_id)
        if memory_id is not None:
            self._verify_memory(patient_id, memory_id)

        target_id = uuid4()
        storage_key, _checksum, byte_size = self._storage.save_voice_message(
            patient_id=patient_id,
            target_id=target_id,
            content=audio_bytes,
            mime_type=mime_type,
        )

        recording = VoiceRecording(
            id=target_id,
            patient_id=patient_id,
            recorded_by_user_id=user.id,
            family_member_id=family_member_id,
            memory_id=memory_id,
            title=title.strip(),
            description=(description or "").strip() or None,
            transcript=None,
            storage_key=storage_key,
            original_filename=filename[:255],
            mime_type=mime_type.split(";")[0].strip().lower(),
            file_size_bytes=byte_size,
            consent_status=ConsentStatus.GRANTED.value,
            consent_acknowledged=True,
            is_available=True,
            scheduled_playback_at=scheduled_playback_at,
        )
        self._db.add(recording)
        self._db.flush()
        self._audit(
            user=user,
            patient_id=patient_id,
            action="voice_message.upload",
            resource_type="voice_recording",
            resource_id=recording.id,
            detail={"title": recording.title, "mime_type": recording.mime_type},
        )
        self._db.commit()
        self._db.refresh(recording)
        return self._to_read(recording, recorded_by_name=user.full_name)

    # ------------------------------------------------------------------
    # List
    # ------------------------------------------------------------------

    def list_messages(
        self,
        *,
        user: User,
        patient_id: UUID,
        available_only: bool = False,
    ) -> list[VoiceMessageRead]:
        """Return all voice messages the caller is authorised to see."""
        ctx = self._auth_svc.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="view"
        )

        q = (
            select(VoiceRecording)
            .options(
                joinedload(VoiceRecording.patient),
            )
            .where(VoiceRecording.patient_id == patient_id)
            .order_by(VoiceRecording.created_at.desc())
        )

        # Patients only see available, non-revoked recordings
        if ctx.is_patient_owner or available_only:
            q = q.where(
                VoiceRecording.is_available == True,  # noqa: E712
                VoiceRecording.consent_status == ConsentStatus.GRANTED.value,
            )

        rows = list(self._db.scalars(q).all())
        contributor_ids = {r.recorded_by_user_id for r in rows}
        name_map = self._fetch_names(contributor_ids)
        fm_map = self._fetch_family_members(patient_id)

        return [
            self._to_read(
                r,
                recorded_by_name=name_map.get(r.recorded_by_user_id),
                family_member=fm_map.get(r.family_member_id) if r.family_member_id else None,
            )
            for r in rows
        ]

    # ------------------------------------------------------------------
    # Get single
    # ------------------------------------------------------------------

    def get_message(
        self,
        *,
        user: User,
        patient_id: UUID,
        voice_id: UUID,
    ) -> VoiceMessageRead:
        """Return metadata for a single recording."""
        ctx = self._auth_svc.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="view"
        )
        recording = self._load(patient_id, voice_id)
        self._check_access(ctx, recording)
        name_map = self._fetch_names({recording.recorded_by_user_id})
        fm_map = self._fetch_family_members(patient_id)
        return self._to_read(
            recording,
            recorded_by_name=name_map.get(recording.recorded_by_user_id),
            family_member=(
                fm_map.get(recording.family_member_id)
                if recording.family_member_id
                else None
            ),
        )

    # ------------------------------------------------------------------
    # Stream audio
    # ------------------------------------------------------------------

    def get_audio_bytes(
        self,
        *,
        user: User,
        patient_id: UUID,
        voice_id: UUID,
    ) -> tuple[VoiceRecording, bytes]:
        """Authorise and return audio bytes for playback."""
        ctx = self._auth_svc.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="view"
        )
        recording = self._load(patient_id, voice_id)
        self._check_access(ctx, recording)
        self._audit(
            user=user,
            patient_id=patient_id,
            action="voice_message.play",
            resource_type="voice_recording",
            resource_id=recording.id,
            detail={"title": recording.title},
        )
        self._db.commit()
        data = self._storage.read_bytes(recording.storage_key)
        return recording, data

    # ------------------------------------------------------------------
    # Update
    # ------------------------------------------------------------------

    def update_message(
        self,
        *,
        user: User,
        patient_id: UUID,
        voice_id: UUID,
        payload: VoiceMessageUpdate,
    ) -> VoiceMessageRead:
        """Update metadata fields (caregivers / admins only)."""
        ctx = self._auth_svc.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="manage_memories"
        )
        _ = ctx  # access check performed inside resolve_patient_access
        if ctx.is_patient_owner:
            raise AppError(
                message="Patients may not modify voice message metadata.",
                code="forbidden",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        recording = self._load(patient_id, voice_id)

        if payload.title is not None:
            recording.title = payload.title.strip()
        if payload.description is not None:
            recording.description = payload.description.strip() or None
        if payload.memory_id is not None:
            self._verify_memory(patient_id, payload.memory_id)
            recording.memory_id = payload.memory_id
        if payload.family_member_id is not None:
            self._verify_family_member(patient_id, payload.family_member_id)
            recording.family_member_id = payload.family_member_id
        if payload.is_available is not None:
            recording.is_available = payload.is_available
        if payload.scheduled_playback_at is not None:
            recording.scheduled_playback_at = payload.scheduled_playback_at

        self._audit(
            user=user,
            patient_id=patient_id,
            action="voice_message.update",
            resource_type="voice_recording",
            resource_id=recording.id,
            detail=payload.model_dump(mode="json", exclude_none=True),
        )
        self._db.commit()
        self._db.refresh(recording)
        name_map = self._fetch_names({recording.recorded_by_user_id})
        fm_map = self._fetch_family_members(patient_id)
        return self._to_read(
            recording,
            recorded_by_name=name_map.get(recording.recorded_by_user_id),
            family_member=(
                fm_map.get(recording.family_member_id)
                if recording.family_member_id
                else None
            ),
        )

    # ------------------------------------------------------------------
    # Revoke consent
    # ------------------------------------------------------------------

    def revoke_consent(
        self,
        *,
        user: User,
        patient_id: UUID,
        voice_id: UUID,
    ) -> VoiceMessageRead:
        """Revoke consent for a voice recording; makes it unavailable for playback."""
        ctx = self._auth_svc.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="manage_consents"
        )
        _ = ctx  # access check performed inside resolve_patient_access
        if ctx.is_patient_owner:
            raise AppError(
                message="Patients may not revoke recording consent directly.",
                code="forbidden",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        recording = self._load(patient_id, voice_id)
        if recording.consent_status == ConsentStatus.REVOKED.value:
            raise AppError(
                message="Consent for this recording has already been revoked.",
                code="consent_already_revoked",
                status_code=status.HTTP_409_CONFLICT,
            )
        recording.consent_status = ConsentStatus.REVOKED.value
        recording.is_available = False
        recording.consent_revoked_at = datetime.now(tz=UTC)
        recording.consent_revoked_by_user_id = user.id

        self._audit(
            user=user,
            patient_id=patient_id,
            action="voice_message.consent_revoked",
            resource_type="voice_recording",
            resource_id=recording.id,
            detail={"title": recording.title},
        )
        self._db.commit()
        self._db.refresh(recording)
        return self._to_read(recording, recorded_by_name=None)

    # ------------------------------------------------------------------
    # Delete
    # ------------------------------------------------------------------

    def delete_message(
        self,
        *,
        user: User,
        patient_id: UUID,
        voice_id: UUID,
    ) -> None:
        """Permanently delete the recording and its stored audio file."""
        ctx = self._auth_svc.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="manage_memories"
        )
        _ = ctx  # access check performed inside resolve_patient_access
        if ctx.is_patient_owner:
            raise AppError(
                message="Patients may not delete voice recordings.",
                code="forbidden",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        recording = self._load(patient_id, voice_id)
        self._audit(
            user=user,
            patient_id=patient_id,
            action="voice_message.delete",
            resource_type="voice_recording",
            resource_id=recording.id,
            detail={"title": recording.title, "storage_key": recording.storage_key},
        )
        self._storage.delete_object(recording.storage_key)
        self._db.delete(recording)
        self._db.commit()

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _load(self, patient_id: UUID, voice_id: UUID) -> VoiceRecording:
        row = self._db.scalar(
            select(VoiceRecording).where(
                VoiceRecording.id == voice_id,
                VoiceRecording.patient_id == patient_id,
            )
        )
        if row is None:
            raise AppError(
                message="Voice recording not found.",
                code="voice_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return row

    def _check_access(
        self, ctx: PatientContext, recording: VoiceRecording
    ) -> None:
        """Patients may only access available, consented recordings."""
        if ctx.is_patient_owner and (
            not recording.is_available
            or recording.consent_status != ConsentStatus.GRANTED.value
        ):
            raise AppError(
                message="This voice recording is not currently available.",
                code="voice_not_accessible",
                status_code=status.HTTP_403_FORBIDDEN,
            )

    def _verify_family_member(
        self, patient_id: UUID, family_member_id: UUID
    ) -> FamilyMember:
        fm = self._db.scalar(
            select(FamilyMember).where(
                FamilyMember.id == family_member_id,
                FamilyMember.patient_id == patient_id,
            )
        )
        if fm is None:
            raise AppError(
                message="Family member not found for this patient.",
                code="family_member_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return fm

    def _verify_memory(self, patient_id: UUID, memory_id: UUID) -> Memory:
        mem = self._db.scalar(
            select(Memory).where(
                Memory.id == memory_id,
                Memory.patient_id == patient_id,
            )
        )
        if mem is None:
            raise AppError(
                message="Memory not found for this patient.",
                code="memory_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return mem

    def _fetch_names(self, user_ids: set[UUID]) -> dict[UUID, str]:
        if not user_ids:
            return {}
        from app.models.user import User as UserModel

        rows = self._db.scalars(
            select(UserModel).where(UserModel.id.in_(user_ids))
        ).all()
        return {u.id: u.full_name for u in rows}

    def _fetch_family_members(
        self, patient_id: UUID
    ) -> dict[UUID, FamilyMemberSummary]:
        rows = self._db.scalars(
            select(FamilyMember).where(FamilyMember.patient_id == patient_id)
        ).all()
        return {
            fm.id: FamilyMemberSummary(
                id=fm.id,
                name=fm.full_name,
                relationship=fm.relationship_to_patient,
            )
            for fm in rows
        }

    def _to_read(
        self,
        recording: VoiceRecording,
        *,
        recorded_by_name: str | None,
        family_member: FamilyMemberSummary | None = None,
    ) -> VoiceMessageRead:
        return VoiceMessageRead(
            id=recording.id,
            patient_id=recording.patient_id,
            recorded_by_user_id=recording.recorded_by_user_id,
            recorded_by_name=recorded_by_name,
            family_member_id=recording.family_member_id,
            family_member=family_member,
            memory_id=recording.memory_id,
            title=recording.title,
            description=getattr(recording, "description", None),
            transcript=recording.transcript,
            mime_type=recording.mime_type,
            file_size_bytes=recording.file_size_bytes,
            duration_seconds=recording.duration_seconds,
            consent_status=recording.consent_status,
            consent_acknowledged=getattr(recording, "consent_acknowledged", False),
            consent_revoked_at=getattr(recording, "consent_revoked_at", None),
            is_available=getattr(recording, "is_available", True),
            scheduled_playback_at=getattr(recording, "scheduled_playback_at", None),
            created_at=recording.created_at,
            updated_at=recording.updated_at,
        )

    def _audit(
        self,
        *,
        user: User,
        patient_id: UUID,
        action: str,
        resource_type: str,
        resource_id: UUID,
        detail: dict,
    ) -> None:
        AuditService(self._db).record(
            patient_id=patient_id,
            actor_user_id=user.id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=detail,
            commit=False,
        )
