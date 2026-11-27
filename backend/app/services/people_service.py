"""Consent-based People Memory enrollment, recognition, and embedding lifecycle service."""

from collections import defaultdict
from datetime import UTC, datetime
from uuid import UUID

import numpy as np
from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings
from app.core.exceptions import AppError
from app.models import (
    FaceEmbeddingRecord,
    FamilyMember,
    FamilyMemberPhoto,
    User,
)
from app.models.enums import ConsentScope, ConsentStatus, VerificationStatus
from app.repositories.storage import LocalObjectStorage
from app.schemas.memory import MemoryRead
from app.schemas.people import (
    FaceQualityReport,
    PersonEnrollmentConsentUpdate,
    PersonProfileRead,
    PersonVerifyRequest,
    RecognitionResponse,
)
from app.services.audit_service import AuditService
from app.services.authorization_service import AuthorizationService
from app.services.face_pipeline_service import FacePipelineService
from app.services.qdrant_face_store import QdrantFaceStore
from app.services.retrieval_service import MemoryRetrievalService


class PeopleMemoryService:
    """Manages family member enrollment, recognition, consent revocation, and introductions."""

    def __init__(
        self,
        *,
        db: Session,
        settings: Settings,
        storage: LocalObjectStorage,
        pipeline: FacePipelineService,
        face_store: QdrantFaceStore,
        retrieval: MemoryRetrievalService,
    ) -> None:
        self._db = db
        self._settings = settings
        self._storage = storage
        self._pipeline = pipeline
        self._face_store = face_store
        self._retrieval = retrieval
        self._authz = AuthorizationService(db)
        self._audit = AuditService(db)

    def list_people(self, *, user: User, patient_id: UUID) -> list[FamilyMember]:
        """List enrolled family members for an authorized patient."""
        ctx = self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="view"
        )
        stmt = (
            select(FamilyMember)
            .options(joinedload(FamilyMember.enrollment_photos))
            .where(FamilyMember.patient_id == patient_id)
            .order_by(FamilyMember.full_name)
        )
        if ctx.is_patient_owner:
            stmt = stmt.where(
                FamilyMember.verification_status == VerificationStatus.VERIFIED.value,
                FamilyMember.enrollment_consent_status == ConsentStatus.GRANTED.value,
            )
        return list(self._db.scalars(stmt).unique().all())

    def get_person(
        self, *, user: User, patient_id: UUID, family_member_id: UUID
    ) -> FamilyMember:
        """Fetch a single patient-scoped family member profile."""
        ctx = self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="view"
        )
        person = self._load_person(patient_id, family_member_id)
        if ctx.is_patient_owner and (
            person.verification_status != VerificationStatus.VERIFIED.value
            or person.enrollment_consent_status != ConsentStatus.GRANTED.value
        ):
            raise AppError(
                message="Person profile is not available in Patient Mode.",
                code="person_not_accessible",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        return person

    def update_enrollment_consent(
        self,
        *,
        user: User,
        patient_id: UUID,
        family_member_id: UUID,
        payload: PersonEnrollmentConsentUpdate,
    ) -> FamilyMember:
        """Grant or revoke per-person biometric enrollment consent.

        Revoking immediately deletes that person's face embeddings from Qdrant and PostgreSQL.
        """
        self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="manage_consents"
        )
        person = self._load_person(patient_id, family_member_id)
        now = datetime.now(UTC)

        person.enrollment_consent_status = payload.status.value
        if payload.status == ConsentStatus.GRANTED:
            person.enrollment_consent_at = now
        elif payload.status == ConsentStatus.REVOKED:
            self._purge_person_embeddings(person)

        self._db.add(person)
        self._audit.record(
            action="person.consent_update",
            resource_type="family_member",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=person.id,
            details={"status": payload.status.value, "notes": payload.notes},
            commit=False,
        )
        self._db.commit()
        return self._load_person(patient_id, family_member_id)

    def verify_person(
        self,
        *,
        user: User,
        patient_id: UUID,
        family_member_id: UUID,
        payload: PersonVerifyRequest,
    ) -> FamilyMember:
        """Verify or reject a family member profile and sync Qdrant active flags."""
        self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="verify_memories"
        )
        person = self._load_person(patient_id, family_member_id)
        person.verification_status = payload.verification_status.value
        person.verified_by_user_id = user.id
        person.verified_at = datetime.now(UTC)

        if payload.verification_status == VerificationStatus.REJECTED:
            self._purge_person_embeddings(person)
        else:
            embeddings = list(
                self._db.scalars(
                    select(FaceEmbeddingRecord).where(
                        FaceEmbeddingRecord.family_member_id == person.id,
                        FaceEmbeddingRecord.is_active.is_(True),
                    )
                ).all()
            )
            for emb in embeddings:
                self._face_store.upsert_face_embedding(
                    embedding_id=emb.id,
                    patient_id=patient_id,
                    family_member_id=person.id,
                    photo_id=emb.photo_id,
                    vector=emb.embedding_vector,
                    enrollment_consent_status=person.enrollment_consent_status,
                    verification_status=person.verification_status,
                    is_active=True,
                )

        self._db.add(person)
        self._audit.record(
            action="person.verify",
            resource_type="family_member",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=person.id,
            details={"verification_status": payload.verification_status.value},
            commit=False,
        )
        self._db.commit()
        return self._load_person(patient_id, family_member_id)

    def enroll_photos(
        self,
        *,
        user: User,
        patient_id: UUID,
        family_member_id: UUID,
        files: list[tuple[str, bytes, str]],
    ) -> FamilyMember:
        """Enroll one or more photographs for a consented family member."""
        ctx = self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="manage_memories"
        )
        self._authz.require_consent(patient_id, ConsentScope.FACE_RECOGNITION)

        person = self._load_person(patient_id, family_member_id)
        if person.enrollment_consent_status != ConsentStatus.GRANTED.value:
            raise AppError(
                message=(
                    "Biometric enrollment consent for this family member must be granted first."
                ),
                code="person_enrollment_consent_required",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        if not files:
            raise AppError(
                message="At least one enrollment photograph is required.",
                code="no_photos_provided",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        now = datetime.now(UTC)
        if (
            ctx.can_verify_memories
            and person.verification_status == VerificationStatus.PENDING.value
        ):
            person.verification_status = VerificationStatus.VERIFIED.value
            person.verified_by_user_id = user.id
            person.verified_at = now

        enrolled_now = 0
        for filename, content, mime_type in files:
            extraction = self._pipeline.process_frame(content)
            if not extraction.quality.passed or extraction.embedding is None:
                raise AppError(
                    message=(
                        f"Photograph '{filename}' did not pass face quality checks: "
                        f"{', '.join(extraction.quality.issues) or 'no valid face'}"
                    ),
                    code="enrollment_photo_rejected",
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    details={"issues": extraction.quality.issues},
                )

            storage_key, checksum, byte_size = self._storage.save_person_photo(
                patient_id=patient_id,
                family_member_id=person.id,
                content=content,
                mime_type=mime_type,
            )

            photo = FamilyMemberPhoto(
                family_member_id=person.id,
                patient_id=patient_id,
                uploaded_by_user_id=user.id,
                storage_key=storage_key,
                original_filename=filename[:255] or "enrollment.jpg",
                mime_type=mime_type,
                file_size_bytes=byte_size,
                checksum_sha256=checksum,
                is_approved=True,
                quality_score=extraction.quality.quality_score,
                quality_notes="Passed quality checks",
            )
            self._db.add(photo)
            self._db.flush()

            emb = FaceEmbeddingRecord(
                family_member_id=person.id,
                patient_id=patient_id,
                photo_id=photo.id,
                embedding_vector=extraction.embedding,
                model_name=self._pipeline.model_name,
                det_score=extraction.det_score,
                quality_score=extraction.quality.quality_score,
                is_active=True,
            )
            self._db.add(emb)
            self._db.flush()

            if self._face_store.upsert_face_embedding(
                embedding_id=emb.id,
                patient_id=patient_id,
                family_member_id=person.id,
                photo_id=photo.id,
                vector=extraction.embedding,
                enrollment_consent_status=person.enrollment_consent_status,
                verification_status=person.verification_status,
                is_active=True,
            ):
                emb.qdrant_point_id = emb.id

            enrolled_now += 1

        person.enrolled_at = person.enrolled_at or now
        person.embedding_count = len(
            self._db.scalars(
                select(FaceEmbeddingRecord.id).where(
                    FaceEmbeddingRecord.family_member_id == person.id,
                    FaceEmbeddingRecord.is_active.is_(True),
                )
            ).all()
        )
        self._db.add(person)
        self._audit.record(
            action="person.enroll_photos",
            resource_type="family_member",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=person.id,
            details={"photos_enrolled": enrolled_now, "total_embeddings": person.embedding_count},
            commit=False,
        )
        self._db.commit()
        return self._load_person(patient_id, family_member_id)

    def get_enrollment_photo_content(
        self,
        *,
        user: User,
        patient_id: UUID,
        family_member_id: UUID,
        photo_id: UUID,
    ) -> tuple[FamilyMemberPhoto, bytes]:
        """Serve a stored enrollment photograph after enforcing patient isolation."""
        self.get_person(user=user, patient_id=patient_id, family_member_id=family_member_id)
        photo = self._db.scalar(
            select(FamilyMemberPhoto).where(
                FamilyMemberPhoto.id == photo_id,
                FamilyMemberPhoto.family_member_id == family_member_id,
                FamilyMemberPhoto.patient_id == patient_id,
            )
        )
        if photo is None:
            raise AppError(
                message="Enrollment photograph not found.",
                code="photo_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return photo, self._storage.read_bytes(photo.storage_key)

    def delete_person_biometrics(
        self,
        *,
        user: User,
        patient_id: UUID,
        family_member_id: UUID,
    ) -> FamilyMember:
        """Delete all biometric embeddings and enrollment photos for a family member."""
        self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="manage_consents"
        )
        person = self._load_person(patient_id, family_member_id)
        storage_keys = [p.storage_key for p in person.enrollment_photos]

        self._purge_person_embeddings(person)
        for photo in list(person.enrollment_photos):
            self._db.delete(photo)

        person.enrollment_consent_status = ConsentStatus.REVOKED.value
        self._db.add(person)
        self._audit.record(
            action="person.delete_biometrics",
            resource_type="family_member",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=person.id,
            commit=False,
        )
        self._db.commit()

        for key in storage_keys:
            self._storage.delete_object(key)

        return self._load_person(patient_id, family_member_id)

    def purge_patient_biometrics(self, patient_id: UUID) -> None:
        """Delete Qdrant face vectors and wipe DB vectors when patient consent is revoked."""
        self._face_store.delete_patient_embeddings(patient_id)
        records = list(
            self._db.scalars(
                select(FaceEmbeddingRecord).where(FaceEmbeddingRecord.patient_id == patient_id)
            ).all()
        )
        for rec in records:
            rec.is_active = False
            rec.embedding_vector = []
            rec.qdrant_point_id = None

        members = list(
            self._db.scalars(
                select(FamilyMember).where(FamilyMember.patient_id == patient_id)
            ).all()
        )
        for member in members:
            member.embedding_count = 0

        self._db.commit()

    def recognize_frame(
        self,
        *,
        user: User,
        patient_id: UUID,
        frame_bytes: bytes,
    ) -> RecognitionResponse:
        """Run the 9-step recognition pipeline in memory without retaining the camera frame."""
        self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="view"
        )
        self._authz.require_consent(patient_id, ConsentScope.FACE_RECOGNITION)

        threshold = self._settings.face_recognition_threshold
        extraction = self._pipeline.process_frame(frame_bytes)
        quality_report = FaceQualityReport(
            passed=extraction.quality.passed,
            face_count=extraction.quality.face_count,
            quality_score=extraction.quality.quality_score,
            brightness=extraction.quality.brightness,
            sharpness=extraction.quality.sharpness,
            face_size_px=extraction.quality.face_size_px,
            issues=extraction.quality.issues,
        )

        if extraction.quality.face_count > 1:
            self._audit.record(
                action="person.recognize",
                resource_type="patient",
                actor_user_id=user.id,
                patient_id=patient_id,
                details={"status": "multiple_faces", "face_count": extraction.quality.face_count},
            )
            return RecognitionResponse(
                status="multiple_faces",
                patient_id=patient_id,
                threshold_used=threshold,
                introduction=(
                    "More than one person appears in view. Please capture one person at a time."
                ),
                quality=quality_report,
                frame_retained=False,
            )

        if not extraction.quality.passed or extraction.embedding is None:
            self._audit.record(
                action="person.recognize",
                resource_type="patient",
                actor_user_id=user.id,
                patient_id=patient_id,
                details={"status": "poor_quality", "issues": extraction.quality.issues},
            )
            return RecognitionResponse(
                status="poor_quality",
                patient_id=patient_id,
                threshold_used=threshold,
                introduction=(
                    "I could not get a clear view of the face. Please check lighting and hold "
                    "still, or ask a caregiver for help."
                ),
                quality=quality_report,
                frame_retained=False,
            )

        scores_by_member = self._compare_enrolled_embeddings(
            patient_id=patient_id,
            query_vector=extraction.embedding,
        )
        if not scores_by_member:
            self._audit.record(
                action="person.recognize",
                resource_type="patient",
                actor_user_id=user.id,
                patient_id=patient_id,
                details={"status": "unknown", "reason": "no_enrolled_candidates"},
            )
            return RecognitionResponse(
                status="unknown",
                patient_id=patient_id,
                threshold_used=threshold,
                introduction=(
                    "I do not recognize this person from your enrolled family directory."
                ),
                quality=quality_report,
                frame_retained=False,
            )

        ranked = sorted(scores_by_member.items(), key=lambda item: item[1], reverse=True)
        best_member_id, best_score = ranked[0]
        second_score = ranked[1][1] if len(ranked) > 1 else -1.0

        if best_score < threshold:
            self._audit.record(
                action="person.recognize",
                resource_type="patient",
                actor_user_id=user.id,
                patient_id=patient_id,
                details={"status": "unknown", "best_score": round(best_score, 4)},
            )
            return RecognitionResponse(
                status="unknown",
                patient_id=patient_id,
                confidence=round(best_score, 4),
                threshold_used=threshold,
                introduction=(
                    "I do not recognize this person from your enrolled family directory."
                ),
                quality=quality_report,
                frame_retained=False,
            )

        if len(ranked) > 1 and (best_score - second_score) < self._settings.face_ambiguity_margin:
            self._audit.record(
                action="person.recognize",
                resource_type="patient",
                actor_user_id=user.id,
                patient_id=patient_id,
                details={
                    "status": "uncertain",
                    "best_score": round(best_score, 4),
                    "second_score": round(second_score, 4),
                },
            )
            return RecognitionResponse(
                status="uncertain",
                patient_id=patient_id,
                confidence=round(best_score, 4),
                threshold_used=threshold,
                introduction=(
                    "The match is too close between multiple people to be sure. Please ask a "
                    "caregiver to confirm."
                ),
                quality=quality_report,
                frame_retained=False,
            )

        person = self._load_person(patient_id, best_member_id)
        if (
            person.verification_status != VerificationStatus.VERIFIED.value
            or person.enrollment_consent_status != ConsentStatus.GRANTED.value
        ):
            return RecognitionResponse(
                status="unknown",
                patient_id=patient_id,
                threshold_used=threshold,
                introduction=(
                    "I do not recognize this person from your enrolled family directory."
                ),
                quality=quality_report,
                frame_retained=False,
            )

        # Step 9: Retrieve verified memories associated with this person using Phase 01 retrieval
        search_res = self._retrieval.search(
            user=user,
            patient_id=patient_id,
            person=person.full_name,
            mode="keyword",
            include_unverified=False,
            limit=5,
        )
        relevant_memories: list[MemoryRead] = [hit.memory for hit in search_res.results]
        source_memory_ids = [m.id for m in relevant_memories]

        introduction = self._build_verified_introduction(
            person=person,
            relevant_memories=relevant_memories,
        )

        self._audit.record(
            action="person.recognize",
            resource_type="family_member",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=person.id,
            details={"status": "recognized", "confidence": round(best_score, 4)},
        )

        return RecognitionResponse(
            status="recognized",
            patient_id=patient_id,
            person=PersonProfileRead.model_validate(person, from_attributes=True),
            confidence=round(best_score, 4),
            threshold_used=threshold,
            introduction=introduction,
            quality=quality_report,
            relevant_memories=relevant_memories,
            source_memory_ids=source_memory_ids,
            frame_retained=False,
        )

    def _compare_enrolled_embeddings(
        self,
        *,
        patient_id: UUID,
        query_vector: list[float],
    ) -> dict[UUID, float]:
        q_matches, degraded = self._face_store.search_faces(
            patient_id=patient_id,
            query_vector=query_vector,
            limit=30,
        )
        scores_by_member: dict[UUID, list[float]] = defaultdict(list)

        if not degraded and q_matches:
            for match in q_matches:
                scores_by_member[match.family_member_id].append(match.score)
        else:
            # Deterministic DB cosine fallback strictly filtered by patient, consent, and verified
            rows = list(
                self._db.scalars(
                    select(FaceEmbeddingRecord)
                    .join(
                        FamilyMember,
                        FaceEmbeddingRecord.family_member_id == FamilyMember.id,
                    )
                    .where(
                        FaceEmbeddingRecord.patient_id == patient_id,
                        FaceEmbeddingRecord.is_active.is_(True),
                        FamilyMember.enrollment_consent_status == ConsentStatus.GRANTED.value,
                        FamilyMember.verification_status == VerificationStatus.VERIFIED.value,
                    )
                ).all()
            )
            q_arr = np.asarray(query_vector, dtype=np.float32)
            q_norm = float(np.linalg.norm(q_arr))
            if q_norm == 0:
                return {}
            q_unit = q_arr / q_norm
            for rec in rows:
                if not rec.embedding_vector or len(rec.embedding_vector) != len(query_vector):
                    continue
                v_arr = np.asarray(rec.embedding_vector, dtype=np.float32)
                v_norm = float(np.linalg.norm(v_arr))
                if v_norm == 0:
                    continue
                cosine = float(np.dot(q_unit, v_arr / v_norm))
                scores_by_member[rec.family_member_id].append(cosine)

        return {
            member_id: max(score_list)
            for member_id, score_list in scores_by_member.items()
            if score_list
        }

    def _purge_person_embeddings(self, person: FamilyMember) -> None:
        self._face_store.delete_family_member_embeddings(person.patient_id, person.id)
        records = list(
            self._db.scalars(
                select(FaceEmbeddingRecord).where(
                    FaceEmbeddingRecord.family_member_id == person.id
                )
            ).all()
        )
        for rec in records:
            rec.is_active = False
            rec.embedding_vector = []
            rec.qdrant_point_id = None
        person.embedding_count = 0

    def _load_person(self, patient_id: UUID, family_member_id: UUID) -> FamilyMember:
        person = self._db.scalar(
            select(FamilyMember)
            .options(joinedload(FamilyMember.enrollment_photos))
            .where(
                FamilyMember.id == family_member_id,
                FamilyMember.patient_id == patient_id,
            )
        )
        if person is None:
            raise AppError(
                message="Family member profile not found.",
                code="person_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return person

    @staticmethod
    def _build_verified_introduction(
        *,
        person: FamilyMember,
        relevant_memories: list[MemoryRead],
    ) -> str:
        base = (
            f"Hello! This is {person.full_name}, your {person.relationship_to_patient.lower()}."
        )
        if relevant_memories:
            categories = {m.category.slug for m in relevant_memories}
            if "family" in categories:
                return f"{base} You both have some lovely family memories together."
            return f"{base} You both share {len(relevant_memories)} verified memories together."
        return base
