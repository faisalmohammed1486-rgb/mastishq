"""Unified memory retrieval service combining SQL filters and Qdrant semantic search."""

import re
from datetime import date
from typing import Literal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models import Memory, MemoryCategory, MemoryImage, User
from app.models.enums import (
    ConsentScope,
    ConsentStatus,
    ContributionStage,
    VerificationStatus,
)
from app.schemas.memory import MemoryRead, MemorySearchHit, MemorySearchResponse
from app.services.authorization_service import AuthorizationService
from app.services.qdrant_service import QdrantMemoryStore


class MemoryRetrievalService:
    """Unified patient-isolated memory search across keyword, semantic, person, date, category."""

    def __init__(self, *, db: Session, qdrant: QdrantMemoryStore) -> None:
        self._db = db
        self._qdrant = qdrant
        self._authz = AuthorizationService(db)

    def search(
        self,
        *,
        user: User,
        patient_id: UUID,
        query: str | None = None,
        mode: Literal["hybrid", "semantic", "keyword"] = "hybrid",
        category_slug: str | None = None,
        person: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        include_unverified: bool = False,
        limit: int = 20,
    ) -> MemorySearchResponse:
        """Retrieve patient memories using unified filters and optional semantic ranking."""
        ctx = self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="view"
        )
        only_verified = True if ctx.is_patient_owner else not include_unverified

        stmt = (
            select(Memory)
            .options(
                joinedload(Memory.category),
                joinedload(Memory.images).joinedload(MemoryImage.tagged_family_members),
                joinedload(Memory.related_family_members),
            )
            .where(Memory.patient_id == patient_id)
        )
        if only_verified:
            stmt = stmt.where(
                Memory.verification_status == VerificationStatus.VERIFIED.value,
                Memory.workflow_stage == ContributionStage.APPROVED.value,
                Memory.consent_status == ConsentStatus.GRANTED.value,
            )
        if category_slug:
            stmt = stmt.join(MemoryCategory, Memory.category_id == MemoryCategory.id).where(
                MemoryCategory.slug == category_slug.lower().strip()
            )
        if date_from is not None:
            stmt = stmt.where(Memory.event_date >= date_from)
        if date_to is not None:
            stmt = stmt.where(Memory.event_date <= date_to)

        candidates = list(self._db.scalars(stmt).unique().all())

        # Person-based filtering across both freeform names and linked FamilyMember rows.
        person_norm = person.strip().lower() if person and person.strip() else None
        if person_norm:
            candidates = [m for m in candidates if self._matches_person(m, person_norm)]

        candidate_by_id = {m.id: m for m in candidates}

        semantic_scores: dict[UUID, float] = {}
        degraded_semantic = False
        cleaned_query = query.strip() if query and query.strip() else None

        if cleaned_query and mode in {"hybrid", "semantic"}:
            semantic_allowed = self._authz.is_consent_granted(
                patient_id, ConsentScope.SEMANTIC_INDEXING
            )
            if semantic_allowed:
                q_matches, degraded_semantic = self._qdrant.search_memories(
                    patient_id=patient_id,
                    query=cleaned_query,
                    limit=max(limit * 2, 20),
                    category_slug=category_slug.lower().strip() if category_slug else None,
                    only_verified=only_verified,
                )
                for match in q_matches:
                    if match.memory_id in candidate_by_id:
                        semantic_scores[match.memory_id] = max(0.0, match.score)
            else:
                degraded_semantic = True

        hits: list[MemorySearchHit] = []
        for memory in candidates:
            reasons: list[str] = []
            if category_slug:
                reasons.append("category")
            if person_norm:
                reasons.append("person")
            if date_from is not None or date_to is not None:
                reasons.append("date_range")

            keyword_score = 0.0
            if cleaned_query:
                keyword_score = self._keyword_score(memory, cleaned_query)
                if keyword_score > 0:
                    reasons.append("keyword")

            sem_score = semantic_scores.get(memory.id, 0.0)
            if sem_score > 0:
                reasons.append("semantic")

            if cleaned_query:
                if mode == "keyword" and keyword_score <= 0:
                    continue
                if mode == "semantic" and not degraded_semantic and sem_score <= 0:
                    continue
                if mode == "hybrid" and keyword_score <= 0 and sem_score <= 0:
                    continue
                combined_score = round((sem_score * 0.65) + (keyword_score * 0.35), 4)
            else:
                combined_score = 1.0

            hits.append(
                MemorySearchHit(
                    source_id=memory.id,
                    score=combined_score,
                    match_reasons=reasons or ["filter"],
                    memory=MemoryRead.model_validate(memory, from_attributes=True),
                )
            )

        hits.sort(
            key=lambda h: (
                h.score,
                h.memory.event_date.toordinal() if h.memory.event_date else 0,
                h.memory.created_at.timestamp(),
            ),
            reverse=True,
        )
        limited_hits = hits[:limit]

        return MemorySearchResponse(
            patient_id=patient_id,
            query=cleaned_query,
            mode=mode,
            total=len(limited_hits),
            degraded_semantic=degraded_semantic,
            results=limited_hits,
        )

    @staticmethod
    def _matches_person(memory: Memory, person_norm: str) -> bool:
        for name in memory.related_people_names or []:
            if person_norm in name.lower():
                return True
        for member in memory.related_family_members:
            if person_norm in member.full_name.lower():
                return True
        return False

    @staticmethod
    def _keyword_score(memory: Memory, query: str) -> float:
        q_lower = query.lower().strip()
        tokens = [tok for tok in re.findall(r"[a-z0-9]+", q_lower) if len(tok) >= 2]
        if not tokens:
            return 0.0

        people_text = (
            " ".join(memory.related_people_names or [])
            + " "
            + " ".join(
                f"{m.full_name} {m.relationship_to_patient}" for m in memory.related_family_members
            )
            + " "
            + " ".join(
                f"{m.full_name} {m.relationship_to_patient}"
                for img in (memory.images or [])
                for m in (img.tagged_family_members or [])
            )
        )
        image_text = " ".join(
            f"{img.caption or ''} {img.description or ''}" for img in (memory.images or [])
        )
        year_text = str(memory.event_year or "")
        if memory.event_date:
            year_text = f"{year_text} {memory.event_date.isoformat()}"
        haystack = (
            f"{memory.title} {memory.description} {people_text} {image_text} "
            f"{memory.event_group or ''} {memory.approximate_date_label or ''} {year_text}"
        ).lower()
        haystack_tokens = set(re.findall(r"[a-z0-9]+", haystack))

        if q_lower in haystack:
            return 1.0

        matched = sum(1 for tok in tokens if tok in haystack_tokens)
        return matched / len(tokens)
