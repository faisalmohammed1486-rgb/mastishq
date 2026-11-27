"""Environmental awareness service linking YOLO detections to verified memories safely."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings
from app.models import Memory, MemoryImage, User
from app.models.enums import ConsentScope, ConsentStatus, VerificationStatus
from app.schemas.awareness import (
    BoundingBox,
    DetectedObjectItem,
    EnvironmentalAwarenessResponse,
)
from app.schemas.memory import MemoryRead
from app.services.audit_service import AuditService
from app.services.authorization_service import AuthorizationService
from app.services.face_pipeline_service import FacePipelineService
from app.services.object_detector_service import (
    DetectorUnavailableError,
    ObjectDetectorProtocol,
    encode_temporary_crop_base64,
    normalize_object_class,
)
from app.services.retrieval_service import MemoryRetrievalService

OBJECT_SEARCH_HINTS: dict[str, str] = {
    "cup": "cup mug tea coffee",
    "chair": "chair seat armchair",
    "table": "table dining desk",
    "book": "book reading",
    "television": "television tv",
    "remote_control": "remote control television",
    "photograph": "photograph photo picture album",
    "door": "door entrance",
    "bag": "bag handbag backpack",
}


class EnvironmentalAwarenessService:
    """Processes camera frames in memory and links detected objects to verified memories."""

    def __init__(
        self,
        *,
        db: Session,
        settings: Settings,
        pipeline: FacePipelineService,
        detector: ObjectDetectorProtocol,
        retrieval: MemoryRetrievalService,
    ) -> None:
        self._db = db
        self._settings = settings
        self._pipeline = pipeline
        self._detector = detector
        self._retrieval = retrieval
        self._authz = AuthorizationService(db)
        self._audit = AuditService(db)

    def authorize_frame_analysis(self, *, user: User, patient_id: UUID) -> None:
        """Enforce patient-level access and explicit object_recognition consent."""
        self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="view"
        )
        self._authz.require_consent(patient_id, ConsentScope.OBJECT_RECOGNITION)

    def analyze_frame(
        self,
        *,
        user: User,
        patient_id: UUID,
        frame_bytes: bytes,
        include_crops: bool = False,
    ) -> EnvironmentalAwarenessResponse:
        """Detect everyday objects and pair them with approved memories without speculation."""
        self.authorize_frame_analysis(user=user, patient_id=patient_id)
        now = datetime.now(UTC)

        image_bgr = self._pipeline.decode_camera_image(frame_bytes)
        frame_height, frame_width = image_bgr.shape[:2]

        try:
            raw_detections = self._detector.detect(
                image_bgr,
                confidence_threshold=self._settings.yolo_confidence_threshold,
                max_detections=self._settings.yolo_max_detections,
            )
        except DetectorUnavailableError as exc:
            self._audit.record(
                action="awareness.analyze",
                resource_type="patient",
                actor_user_id=user.id,
                patient_id=patient_id,
                status="degraded",
                details={"reason": str(exc)},
            )
            return EnvironmentalAwarenessResponse(
                patient_id=patient_id,
                frame_width=frame_width,
                frame_height=frame_height,
                analyzed_at=now,
                model_name=self._detector.model_name,
                model_available=False,
                degraded=True,
                message=(
                    "Object detection model is currently unavailable. "
                    "You can continue browsing Memory Lane directly."
                ),
                frame_retained=False,
                detections=[],
            )

        items: list[DetectedObjectItem] = []
        for det in raw_detections:
            if det.confidence < self._settings.yolo_confidence_threshold:
                continue

            obj_class = normalize_object_class(det.raw_label)
            x1 = max(0, min(frame_width - 1, det.bbox[0]))
            y1 = max(0, min(frame_height - 1, det.bbox[1]))
            x2 = max(x1 + 1, min(frame_width, det.bbox[2]))
            y2 = max(y1 + 1, min(frame_height, det.bbox[3]))

            bbox = BoundingBox(
                x1=x1,
                y1=y1,
                x2=x2,
                y2=y2,
                norm_x1=round(x1 / max(1, frame_width), 4),
                norm_y1=round(y1 / max(1, frame_height), 4),
                norm_x2=round(x2 / max(1, frame_width), 4),
                norm_y2=round(y2 / max(1, frame_height), 4),
            )
            crop_b64 = (
                encode_temporary_crop_base64(image_bgr, (x1, y1, x2, y2))
                if include_crops
                else None
            )

            description, is_safety, memories = self._build_contextual_result(
                user=user,
                patient_id=patient_id,
                object_class=obj_class,
            )

            items.append(
                DetectedObjectItem(
                    object_class=obj_class,
                    raw_label=det.raw_label,
                    confidence=round(det.confidence, 4),
                    bbox=bbox,
                    detected_at=now,
                    crop_base64=crop_b64,
                    contextual_description=description,
                    is_safety_notice=is_safety,
                    related_memories=memories,
                    source_memory_ids=[m.id for m in memories],
                )
            )

        self._audit.record(
            action="awareness.analyze",
            resource_type="patient",
            actor_user_id=user.id,
            patient_id=patient_id,
            details={
                "detection_count": len(items),
                "classes": [item.object_class for item in items],
            },
        )

        return EnvironmentalAwarenessResponse(
            patient_id=patient_id,
            frame_width=frame_width,
            frame_height=frame_height,
            analyzed_at=now,
            model_name=self._detector.model_name,
            model_available=True,
            degraded=False,
            message=(
                f"Detected {len(items)} item(s)."
                if items
                else "No familiar everyday objects met the confidence threshold in this view."
            ),
            frame_retained=False,
            detections=items,
        )

    def _build_contextual_result(
        self,
        *,
        user: User,
        patient_id: UUID,
        object_class: str,
    ) -> tuple[str, bool, list[MemoryRead]]:
        if object_class == "medicine_packaging":
            # Safety invariant: never identify medicines or give medical instructions.
            return (
                "This looks like medicine packaging. Masthishq cannot identify medications or "
                "provide dosage instructions—please check with your caregiver or medication label.",
                True,
                [],
            )

        memories: list[MemoryRead] = []
        if object_class == "photograph":
            memories = self._retrieve_verified_photo_memories(patient_id=patient_id)

        if not memories and object_class in OBJECT_SEARCH_HINTS:
            search_res = self._retrieval.search(
                user=user,
                patient_id=patient_id,
                query=OBJECT_SEARCH_HINTS[object_class],
                mode="hybrid",
                include_unverified=False,
                limit=3,
            )
            memories = [hit.memory for hit in search_res.results]

        if object_class == "photograph":
            if memories:
                return (
                    "This looks like one of your family photographs. Your family added "
                    f"{len(memories)} approved memory record(s) linked to photographs.",
                    False,
                    memories,
                )
            return ("This looks like a photograph.", False, [])

        readable = object_class.replace("_", " ")
        if memories:
            return (
                f"Detected a {readable}. Your family added {len(memories)} approved "
                f"memory record(s) referencing this item.",
                False,
                memories,
            )
        return (f"Detected a {readable}.", False, [])

    def _retrieve_verified_photo_memories(self, *, patient_id: UUID) -> list[MemoryRead]:
        """Return caregiver-approved, consented memories that have attached photographs."""
        rows = list(
            self._db.scalars(
                select(Memory)
                .options(
                    joinedload(Memory.category),
                    joinedload(Memory.images).joinedload(MemoryImage.tagged_family_members),
                    joinedload(Memory.related_family_members),
                )
                .join(MemoryImage, MemoryImage.memory_id == Memory.id)
                .where(
                    Memory.patient_id == patient_id,
                    Memory.verification_status == VerificationStatus.VERIFIED.value,
                    Memory.consent_status == ConsentStatus.GRANTED.value,
                )
                .order_by(Memory.created_at.desc())
                .limit(3)
            )
            .unique()
            .all()
        )
        return [MemoryRead.model_validate(m, from_attributes=True) for m in rows]
