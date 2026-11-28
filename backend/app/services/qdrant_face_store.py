"""Patient-isolated Qdrant store for family member face embeddings."""

import logging
from dataclasses import dataclass
from uuid import UUID

from qdrant_client import QdrantClient, models

from app.core.config import Settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class FaceMatchCandidate:
    """Single enrolled embedding similarity match returned from Qdrant."""

    family_member_id: UUID
    embedding_id: UUID
    score: float


class QdrantFaceStore:
    """Manages Qdrant face embedding collection with strict patient-level isolation."""

    def __init__(
        self,
        *,
        settings: Settings,
        client: QdrantClient | None = None,
    ) -> None:
        self._settings = settings
        self._collection = settings.qdrant_faces_collection_name
        self._dimension = settings.face_embedding_dimension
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

    def ensure_collection(self, vector_dimension: int | None = None) -> bool:
        """Create Qdrant face collection and keyword payload indexes if missing."""
        dim = vector_dimension or self._dimension
        try:
            client = self._get_client()
            if not client.collection_exists(self._collection):
                client.create_collection(
                    collection_name=self._collection,
                    vectors_config=models.VectorParams(
                        size=dim,
                        distance=models.Distance.COSINE,
                    ),
                )
                for field_name in (
                    "patient_id",
                    "family_member_id",
                    "enrollment_consent_status",
                    "verification_status",
                    "is_active",
                ):
                    client.create_payload_index(
                        collection_name=self._collection,
                        field_name=field_name,
                        field_schema=models.PayloadSchemaType.KEYWORD,
                    )
            return True
        except Exception as exc:
            logger.warning("Qdrant face ensure_collection unavailable: %s", exc)
            return False

    def upsert_face_embedding(
        self,
        *,
        embedding_id: UUID,
        patient_id: UUID,
        family_member_id: UUID,
        photo_id: UUID,
        vector: list[float],
        enrollment_consent_status: str,
        verification_status: str,
        is_active: bool,
    ) -> bool:
        """Upsert a patient-scoped face embedding into Qdrant."""
        if not self.ensure_collection(vector_dimension=len(vector)):
            return False

        payload = {
            "patient_id": str(patient_id),
            "family_member_id": str(family_member_id),
            "embedding_id": str(embedding_id),
            "photo_id": str(photo_id),
            "enrollment_consent_status": enrollment_consent_status,
            "verification_status": verification_status,
            "is_active": "true" if is_active else "false",
        }
        try:
            client = self._get_client()
            client.upsert(
                collection_name=self._collection,
                points=[
                    models.PointStruct(
                        id=str(embedding_id),
                        vector=vector,
                        payload=payload,
                    )
                ],
            )
            return True
        except Exception as exc:
            logger.warning("Failed to upsert face embedding %s: %s", embedding_id, exc)
            return False

    def search_faces(
        self,
        *,
        patient_id: UUID,
        query_vector: list[float],
        limit: int = 20,
        include_pending: bool = False,
    ) -> tuple[list[FaceMatchCandidate], bool]:
        """Search active faces for a patient, optionally including local demo enrollments."""
        if not self.ensure_collection(vector_dimension=len(query_vector)):
            return [], True

        must = [
            models.FieldCondition(
                key="patient_id",
                match=models.MatchValue(value=str(patient_id)),
            ),
            models.FieldCondition(
                key="is_active",
                match=models.MatchValue(value="true"),
            ),
        ]
        must_not = []
        if include_pending:
            must_not.append(
                models.FieldCondition(
                    key="enrollment_consent_status",
                    match=models.MatchValue(value="revoked"),
                )
            )
        else:
            must.append(
                models.FieldCondition(
                    key="enrollment_consent_status",
                    match=models.MatchValue(value="granted"),
                )
            )

        query_filter = models.Filter(
            must=must,
            must_not=must_not,
        )

        try:
            client = self._get_client()
            response = client.query_points(
                collection_name=self._collection,
                query=query_vector,
                query_filter=query_filter,
                limit=limit,
                with_payload=True,
            )
            matches: list[FaceMatchCandidate] = []
            for point in response.points:
                payload = point.payload or {}
                if payload.get("patient_id") != str(patient_id):
                    continue
                matches.append(
                    FaceMatchCandidate(
                        family_member_id=UUID(str(payload["family_member_id"])),
                        embedding_id=UUID(str(payload.get("embedding_id", point.id))),
                        score=float(point.score),
                    )
                )
            return matches, False
        except Exception as exc:
            logger.warning("Qdrant face search failed, using DB fallback: %s", exc)
            return [], True

    def delete_family_member_embeddings(self, patient_id: UUID, family_member_id: UUID) -> bool:
        """Delete all face embeddings for a specific family member."""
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
                                key="family_member_id",
                                match=models.MatchValue(value=str(family_member_id)),
                            ),
                        ]
                    )
                ),
            )
            return True
        except Exception as exc:
            logger.warning(
                "Failed to delete Qdrant face embeddings for member %s: %s", family_member_id, exc
            )
            return False

    def delete_patient_embeddings(self, patient_id: UUID) -> bool:
        """Purge all biometric face embeddings belonging to patient_id."""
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
            logger.warning("Failed to purge Qdrant face embeddings for %s: %s", patient_id, exc)
            return False
