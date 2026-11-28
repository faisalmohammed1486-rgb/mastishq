"""Qdrant vector store connection management, indexing, and patient-isolated search."""

import logging
from dataclasses import dataclass
from uuid import UUID

from qdrant_client import QdrantClient, models
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings
from app.models import Memory, MemoryImage
from app.models.enums import ConsentScope, ConsentStatus, SyncStatus, VerificationStatus
from app.services.authorization_service import AuthorizationService
from app.services.embedding_service import EmbeddingProvider

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class QdrantSearchMatch:
    """Single vector search match returned by Qdrant."""

    memory_id: UUID
    score: float


class QdrantMemoryStore:
    """Manages Qdrant collections, patient-scoped filtering, and PostgreSQL sync."""

    def __init__(
        self,
        *,
        settings: Settings,
        embedding_provider: EmbeddingProvider,
        client: QdrantClient | None = None,
    ) -> None:
        self._settings = settings
        self._embeddings = embedding_provider
        self._collection = settings.qdrant_collection_name
        self._client = client

    @property
    def collection_name(self) -> str:
        return self._collection

    def _get_client(self) -> QdrantClient:
        if self._client is None:
            if self._settings.qdrant_url == ":memory:":
                self._client = QdrantClient(location=":memory:")
            else:
                self._client = QdrantClient(
                    url=self._settings.qdrant_url,
                    api_key=self._settings.qdrant_api_key or None,
                    timeout=5.0,
                )
        return self._client

    def ensure_collection(self) -> bool:
        """Create the Qdrant memory collection and payload indexes if missing."""
        try:
            client = self._get_client()
            if not client.collection_exists(self._collection):
                client.create_collection(
                    collection_name=self._collection,
                    vectors_config=models.VectorParams(
                        size=self._embeddings.dimension,
                        distance=models.Distance.COSINE,
                    ),
                )
                for field_name in (
                    "patient_id",
                    "category_slug",
                    "verification_status",
                    "consent_status",
                ):
                    client.create_payload_index(
                        collection_name=self._collection,
                        field_name=field_name,
                        field_schema=models.PayloadSchemaType.KEYWORD,
                    )
            return True
        except Exception as exc:
            logger.warning("Qdrant ensure_collection skipped/unavailable: %s", exc)
            return False

    def upsert_memory(self, memory: Memory) -> bool:
        """Embed and upsert a patient-scoped memory into Qdrant."""
        if not self.ensure_collection():
            return False

        people = list(memory.related_people_names or [])
        for member in memory.related_family_members:
            if member.full_name not in people:
                people.append(member.full_name)
        for img in memory.images or []:
            for member in img.tagged_family_members or []:
                if member.full_name not in people:
                    people.append(member.full_name)

        image_notes = [
            " ".join(part for part in (img.caption, img.description) if part)
            for img in (memory.images or [])
        ]
        image_notes = [note for note in image_notes if note]

        text_parts = [
            memory.title,
            memory.description,
            f"Category: {memory.category.name if memory.category else ''}",
            f"People: {', '.join(people)}" if people else "",
            f"Group: {memory.event_group}" if memory.event_group else "",
            f"Date: {memory.event_date.isoformat()}" if memory.event_date else "",
            f"When: {memory.approximate_date_label}" if memory.approximate_date_label else "",
            f"Photos: {'; '.join(image_notes)}" if image_notes else "",
        ]
        document_text = "\n".join(part for part in text_parts if part)
        vector = self._embeddings.embed_text(document_text)

        payload = {
            "patient_id": str(memory.patient_id),
            "memory_id": str(memory.id),
            "category_slug": memory.category.slug if memory.category else "",
            "event_date": memory.event_date.isoformat() if memory.event_date else None,
            "related_people": people,
            "verification_status": memory.verification_status,
            "consent_status": memory.consent_status,
        }

        try:
            client = self._get_client()
            client.upsert(
                collection_name=self._collection,
                points=[
                    models.PointStruct(
                        id=str(memory.id),
                        vector=vector,
                        payload=payload,
                    )
                ],
            )
            return True
        except Exception as exc:
            logger.warning("Failed to upsert memory %s into Qdrant: %s", memory.id, exc)
            return False

    def delete_memory(self, patient_id: UUID, memory_id: UUID) -> bool:
        """Delete a memory point scoped to patient_id from Qdrant."""
        try:
            client = self._get_client()
            if not client.collection_exists(self._collection):
                return True
            client.delete(
                collection_name=self._collection,
                points_selector=models.FilterSelector(
                    filter=models.Filter(
                        must=[
                            models.FieldCondition(
                                key="patient_id",
                                match=models.MatchValue(value=str(patient_id)),
                            ),
                            models.FieldCondition(
                                key="memory_id",
                                match=models.MatchValue(value=str(memory_id)),
                            ),
                        ]
                    )
                ),
            )
            return True
        except Exception as exc:
            logger.warning("Failed to delete memory %s from Qdrant: %s", memory_id, exc)
            return False

    def delete_patient_memories(self, patient_id: UUID) -> bool:
        """Remove all Qdrant points belonging to patient_id (e.g. consent revocation)."""
        try:
            client = self._get_client()
            if not client.collection_exists(self._collection):
                return True
            client.delete(
                collection_name=self._collection,
                points_selector=models.FilterSelector(
                    filter=models.Filter(
                        must=[
                            models.FieldCondition(
                                key="patient_id",
                                match=models.MatchValue(value=str(patient_id)),
                            )
                        ]
                    )
                ),
            )
            return True
        except Exception as exc:
            logger.warning("Failed to purge Qdrant points for patient %s: %s", patient_id, exc)
            return False

    def search_memories(
        self,
        *,
        patient_id: UUID,
        query: str,
        limit: int = 10,
        category_slug: str | None = None,
        only_verified: bool = True,
    ) -> tuple[list[QdrantSearchMatch], bool]:
        """Execute a strictly patient-filtered semantic vector search.

        Returns (matches, degraded) where degraded=True if Qdrant was unreachable.
        """
        if not self.ensure_collection():
            return [], True

        must_conditions: list[models.Condition] = [
            models.FieldCondition(
                key="patient_id",
                match=models.MatchValue(value=str(patient_id)),
            ),
            models.FieldCondition(
                key="consent_status",
                match=models.MatchValue(value=ConsentStatus.GRANTED.value),
            ),
        ]
        if only_verified:
            must_conditions.append(
                models.FieldCondition(
                    key="verification_status",
                    match=models.MatchValue(value=VerificationStatus.VERIFIED.value),
                )
            )
        if category_slug:
            must_conditions.append(
                models.FieldCondition(
                    key="category_slug",
                    match=models.MatchValue(value=category_slug),
                )
            )

        query_vector = self._embeddings.embed_text(query)
        try:
            client = self._get_client()
            response = client.query_points(
                collection_name=self._collection,
                query=query_vector,
                query_filter=models.Filter(must=must_conditions),
                limit=limit,
                with_payload=True,
            )
            matches: list[QdrantSearchMatch] = []
            for point in response.points:
                payload = point.payload or {}
                if payload.get("patient_id") != str(patient_id):
                    # Defense-in-depth guard: reject any cross-patient payload.
                    continue
                matches.append(
                    QdrantSearchMatch(
                        memory_id=UUID(str(payload.get("memory_id", point.id))),
                        score=float(point.score),
                    )
                )
            return matches, False
        except Exception as exc:
            logger.warning("Qdrant search failed, falling back to PostgreSQL: %s", exc)
            return [], True

    def sync_patient_memories(self, db: Session, patient_id: UUID) -> tuple[int, int, int]:
        """Synchronize PostgreSQL memories for a patient into Qdrant.

        Returns (indexed_count, removed_count, failed_count).
        """
        authz = AuthorizationService(db)
        semantic_allowed = authz.is_consent_granted(patient_id, ConsentScope.SEMANTIC_INDEXING)

        memories = list(
            db.scalars(
                select(Memory)
                .options(
                    joinedload(Memory.category),
                    joinedload(Memory.images).joinedload(MemoryImage.tagged_family_members),
                    joinedload(Memory.related_family_members),
                )
                .where(Memory.patient_id == patient_id)
            )
            .unique()
            .all()
        )

        indexed = 0
        removed = 0
        failed = 0

        if not semantic_allowed:
            if self.delete_patient_memories(patient_id):
                for mem in memories:
                    mem.qdrant_point_id = None
                    mem.sync_status = SyncStatus.DELETED.value
                    removed += 1
            else:
                failed = len(memories)
            db.commit()
            return indexed, removed, failed

        for mem in memories:
            eligible = (
                mem.consent_status == ConsentStatus.GRANTED.value
                and mem.verification_status != VerificationStatus.REJECTED.value
            )
            if eligible:
                if self.upsert_memory(mem):
                    mem.qdrant_point_id = mem.id
                    mem.sync_status = SyncStatus.SYNCED.value
                    indexed += 1
                else:
                    mem.sync_status = SyncStatus.FAILED.value
                    failed += 1
            else:
                if self.delete_memory(patient_id, mem.id):
                    mem.qdrant_point_id = None
                    mem.sync_status = SyncStatus.DELETED.value
                    removed += 1
                else:
                    mem.sync_status = SyncStatus.FAILED.value
                    failed += 1

        db.commit()
        return indexed, removed, failed
