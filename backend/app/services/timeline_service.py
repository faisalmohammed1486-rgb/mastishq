"""Chronological Memory Lane timeline service reusing Phase 01 retrieval and models."""

from collections import defaultdict
from datetime import date
from typing import Literal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models import Memory, MemoryCategory, MemoryImage, User
from app.models.enums import ConsentStatus, VerificationStatus
from app.schemas.memory import MemoryRead, TimelineGroup, TimelineResponse
from app.services.authorization_service import AuthorizationService
from app.services.retrieval_service import MemoryRetrievalService


class TimelineService:
    """Builds year-grouped, event-grouped, and chronological patient timelines."""

    def __init__(self, *, db: Session, retrieval: MemoryRetrievalService) -> None:
        self._db = db
        self._retrieval = retrieval
        self._authz = AuthorizationService(db)

    def get_timeline(
        self,
        *,
        user: User,
        patient_id: UUID,
        group_by: Literal["year", "event", "chronological"] = "year",
        order: Literal["desc", "asc"] = "desc",
        query: str | None = None,
        category_slug: str | None = None,
        person: str | None = None,
        year: int | None = None,
        include_unknown_dates: bool = True,
        include_unverified: bool = False,
    ) -> TimelineResponse:
        """Build a patient's chronological Memory Lane timeline."""
        ctx = self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="view"
        )
        only_verified = True if ctx.is_patient_owner else not include_unverified
        degraded_semantic = False

        if query and query.strip():
            search_res = self._retrieval.search(
                user=user,
                patient_id=patient_id,
                query=query.strip(),
                mode="hybrid",
                category_slug=category_slug,
                person=person,
                include_unverified=not only_verified,
                limit=100,
            )
            degraded_semantic = search_res.degraded_semantic
            memories = [hit.memory for hit in search_res.results]
        else:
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
                    Memory.consent_status == ConsentStatus.GRANTED.value,
                )
            if category_slug:
                stmt = stmt.join(MemoryCategory, Memory.category_id == MemoryCategory.id).where(
                    MemoryCategory.slug == category_slug.lower().strip()
                )
            rows = list(self._db.scalars(stmt).unique().all())
            person_norm = person.strip().lower() if person and person.strip() else None
            if person_norm:
                rows = [m for m in rows if self._matches_person(m, person_norm)]
            memories = [MemoryRead.model_validate(m, from_attributes=True) for m in rows]

        if year is not None:
            memories = [m for m in memories if self._effective_year(m) == year]
        if not include_unknown_dates:
            memories = [m for m in memories if self._effective_year(m) is not None]

        sorted_memories = self._sort_memories(memories, order=order)

        if group_by == "chronological":
            groups = (
                [
                    TimelineGroup(
                        group_key="all",
                        label="Chronological Timeline",
                        memories=sorted_memories,
                    )
                ]
                if sorted_memories
                else []
            )
        elif group_by == "event":
            groups = self._group_by_event(sorted_memories)
        else:
            groups = self._group_by_year(sorted_memories, order=order)

        return TimelineResponse(
            patient_id=patient_id,
            group_by=group_by,
            order=order,
            total_memories=len(sorted_memories),
            degraded_semantic=degraded_semantic,
            groups=groups,
        )

    @staticmethod
    def _effective_year(memory: MemoryRead) -> int | None:
        if memory.event_year is not None:
            return memory.event_year
        if memory.event_date is not None:
            return memory.event_date.year
        return None

    @classmethod
    def _sort_memories(
        cls,
        memories: list[MemoryRead],
        *,
        order: Literal["desc", "asc"],
    ) -> list[MemoryRead]:
        dated: list[MemoryRead] = []
        unknown: list[MemoryRead] = []
        for mem in memories:
            if cls._effective_year(mem) is None and mem.event_date is None:
                unknown.append(mem)
            else:
                dated.append(mem)

        def dated_key(mem: MemoryRead) -> tuple[int, int, float]:
            yr = cls._effective_year(mem) or 0
            ordinal = (
                mem.event_date.toordinal()
                if mem.event_date is not None
                else date(yr, 1, 1).toordinal()
            )
            return (yr, ordinal, mem.created_at.timestamp())

        dated.sort(key=dated_key, reverse=(order == "desc"))
        unknown.sort(key=lambda m: m.created_at.timestamp(), reverse=(order == "desc"))
        return dated + unknown

    @classmethod
    def _group_by_year(
        cls,
        memories: list[MemoryRead],
        *,
        order: Literal["desc", "asc"],
    ) -> list[TimelineGroup]:
        buckets: dict[str, list[MemoryRead]] = defaultdict(list)
        for mem in memories:
            yr = cls._effective_year(mem)
            key = str(yr) if yr is not None else "unknown"
            buckets[key].append(mem)

        numeric_keys = sorted(
            [k for k in buckets if k != "unknown"],
            key=int,
            reverse=(order == "desc"),
        )
        ordered_keys = numeric_keys + (["unknown"] if "unknown" in buckets else [])

        return [
            TimelineGroup(
                group_key=key,
                label="Date Unknown / Approximate" if key == "unknown" else key,
                memories=buckets[key],
            )
            for key in ordered_keys
        ]

    @staticmethod
    def _group_by_event(memories: list[MemoryRead]) -> list[TimelineGroup]:
        buckets: dict[str, list[MemoryRead]] = defaultdict(list)
        for mem in memories:
            label = mem.event_group.strip() if mem.event_group else "Life Moments"
            buckets[label].append(mem)

        return [
            TimelineGroup(
                group_key=label.lower().replace(" ", "_"),
                label=label,
                memories=items,
            )
            for label, items in buckets.items()
        ]

    @staticmethod
    def _matches_person(memory: Memory, person_norm: str) -> bool:
        for name in memory.related_people_names or []:
            if person_norm in name.lower():
                return True
        return any(person_norm in m.full_name.lower() for m in memory.related_family_members)
