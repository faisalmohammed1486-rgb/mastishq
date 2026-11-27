"""Modular OpenCV + YOLO object detection service with graceful unavailability handling."""

import base64
import logging
from dataclasses import dataclass
from typing import Any, Protocol

import cv2
import numpy as np

logger = logging.getLogger(__name__)

OBJECT_CLASS_ALIASES: dict[str, str] = {
    "cup": "cup",
    "mug": "cup",
    "chair": "chair",
    "couch": "chair",
    "table": "table",
    "dining table": "table",
    "desk": "table",
    "book": "book",
    "tv": "television",
    "television": "television",
    "tvmonitor": "television",
    "remote": "remote_control",
    "remote control": "remote_control",
    "remote_control": "remote_control",
    "photograph": "photograph",
    "picture frame": "photograph",
    "photo": "photograph",
    "door": "door",
    "bag": "bag",
    "handbag": "bag",
    "backpack": "bag",
    "suitcase": "bag",
    "medicine_packaging": "medicine_packaging",
    "medicine packaging": "medicine_packaging",
    "pill_bottle": "medicine_packaging",
    "medicine": "medicine_packaging",
}

TARGET_AWARENESS_CLASSES: frozenset[str] = frozenset(
    {
        "cup",
        "chair",
        "table",
        "book",
        "television",
        "remote_control",
        "photograph",
        "door",
        "bag",
        "medicine_packaging",
    }
)


class DetectorUnavailableError(RuntimeError):
    """Raised when the YOLO model or runtime library cannot be loaded."""


@dataclass(frozen=True)
class RawObjectDetection:
    """Single raw detection returned by an object detector."""

    raw_label: str
    confidence: float
    bbox: tuple[int, int, int, int]


class ObjectDetectorProtocol(Protocol):
    """Protocol implemented by YOLO and testable detector backends."""

    @property
    def model_name(self) -> str:
        """Identifier of the active object detection model."""
        ...

    def detect(
        self,
        image_bgr: np.ndarray,
        *,
        confidence_threshold: float,
        max_detections: int,
    ) -> list[RawObjectDetection]:
        """Run object detection on an OpenCV BGR image."""
        ...


class YoloObjectDetector:
    """Lazy-loading Ultralytics YOLO detector."""

    def __init__(self, model_path: str = "yolov8n.pt") -> None:
        self._model_path = model_path
        self._model: Any = None
        self._load_error: str | None = None

    @property
    def model_name(self) -> str:
        return self._model_path

    def _ensure_loaded(self) -> Any:
        if self._model is not None:
            return self._model
        if self._load_error is not None:
            raise DetectorUnavailableError(self._load_error)
        try:
            from ultralytics import YOLO

            self._model = YOLO(self._model_path)
            return self._model
        except Exception as exc:
            self._load_error = f"YOLO model '{self._model_path}' is unavailable: {exc}"
            logger.warning(self._load_error)
            raise DetectorUnavailableError(self._load_error) from exc

    def detect(
        self,
        image_bgr: np.ndarray,
        *,
        confidence_threshold: float,
        max_detections: int,
    ) -> list[RawObjectDetection]:
        model = self._ensure_loaded()
        results = model.predict(
            source=image_bgr,
            conf=confidence_threshold,
            max_det=max_detections,
            verbose=False,
        )
        detections: list[RawObjectDetection] = []
        if not results:
            return detections

        res = results[0]
        names = getattr(res, "names", {}) or {}
        boxes = getattr(res, "boxes", None)
        if boxes is None:
            return detections

        for box in boxes:
            conf = float(box.conf[0])
            if conf < confidence_threshold:
                continue
            cls_idx = int(box.cls[0])
            raw_label = str(names.get(cls_idx, cls_idx))
            x1, y1, x2, y2 = (int(v) for v in box.xyxy[0].tolist())
            detections.append(
                RawObjectDetection(
                    raw_label=raw_label,
                    confidence=conf,
                    bbox=(x1, y1, x2, y2),
                )
            )
        return detections[:max_detections]


def normalize_object_class(raw_label: str) -> str:
    """Map raw detector class labels onto canonical Masthishq object classes."""
    cleaned = raw_label.strip().lower()
    if cleaned in OBJECT_CLASS_ALIASES:
        return OBJECT_CLASS_ALIASES[cleaned]
    return cleaned.replace(" ", "_")


def encode_temporary_crop_base64(
    image_bgr: np.ndarray,
    bbox: tuple[int, int, int, int],
) -> str | None:
    """Encode an in-memory JPEG crop for transient UI inspection without disk writes."""
    h, w = image_bgr.shape[:2]
    x1 = max(0, min(w - 1, bbox[0]))
    y1 = max(0, min(h - 1, bbox[1]))
    x2 = max(0, min(w, bbox[2]))
    y2 = max(0, min(h, bbox[3]))
    if x2 <= x1 or y2 <= y1:
        return None
    crop = image_bgr[y1:y2, x1:x2]
    ok, buf = cv2.imencode(".jpg", crop, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
    if not ok:
        return None
    return base64.b64encode(buf.tobytes()).decode("ascii")
