"""OpenCV + InsightFace 9-step face detection, quality, alignment, and embedding pipeline."""

import logging
from dataclasses import dataclass, field
from typing import Any, Protocol

import cv2
import numpy as np
from fastapi import status

from app.core.config import Settings
from app.core.exceptions import AppError

logger = logging.getLogger(__name__)

# Standard ArcFace 112x112 5-point reference landmarks (left eye, right eye, nose, mouth corners)
ARCFACE_REFERENCE_LANDMARKS = np.array(
    [
        [38.2946, 51.6963],
        [73.5318, 51.5014],
        [56.0252, 71.7366],
        [41.5493, 92.3655],
        [70.7299, 92.2041],
    ],
    dtype=np.float32,
)


@dataclass(frozen=True)
class DetectedFace:
    """Single detected face bounding box, landmarks, detector confidence, and embedding."""

    bbox: tuple[int, int, int, int]
    det_score: float
    landmarks: list[tuple[float, float]] = field(default_factory=list)
    embedding: list[float] | None = None


@dataclass(frozen=True)
class QualityCheckResult:
    """Image and face-crop quality diagnostics."""

    passed: bool
    face_count: int
    quality_score: float
    brightness: float
    sharpness: float
    face_size_px: int
    issues: list[str]


@dataclass(frozen=True)
class PipelineExtractionResult:
    """Output of steps 1-5: acquisition, detection, quality, alignment, and embedding."""

    quality: QualityCheckResult
    embedding: list[float] | None
    det_score: float
    aligned_shape: tuple[int, int] | None


class FaceAnalyzerProtocol(Protocol):
    """Pluggable face detection & InsightFace embedding extractor."""

    @property
    def model_name(self) -> str:
        """Identifier of the active face recognition model."""
        ...

    def analyze(self, image_bgr: np.ndarray) -> list[DetectedFace]:
        """Detect faces and compute normalized embeddings for an OpenCV BGR image."""
        ...


class InsightFaceAnalyzer:
    """Lazy-loading InsightFace FaceAnalysis backend using OpenCV BGR arrays."""

    def __init__(self, model_name: str = "buffalo_l") -> None:
        self._model_name = model_name
        self._app: Any = None
        self._load_error: str | None = None

    @property
    def model_name(self) -> str:
        return self._model_name

    def _ensure_loaded(self) -> Any:
        if self._app is not None:
            return self._app
        if self._load_error is not None:
            raise AppError(
                message=self._load_error,
                code="face_engine_unavailable",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        try:
            from insightface.app import FaceAnalysis

            app = FaceAnalysis(name=self._model_name, providers=["CPUExecutionProvider"])
            app.prepare(ctx_id=-1, det_size=(640, 640))
            self._app = app
            return self._app
        except Exception as exc:
            self._load_error = (
                f"InsightFace model '{self._model_name}' is not installed or unavailable: {exc}"
            )
            logger.warning(self._load_error)
            raise AppError(
                message=self._load_error,
                code="face_engine_unavailable",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            ) from exc

    def analyze(self, image_bgr: np.ndarray) -> list[DetectedFace]:
        app = self._ensure_loaded()
        faces = app.get(image_bgr)
        results: list[DetectedFace] = []
        for face in faces:
            x1, y1, x2, y2 = (int(v) for v in face.bbox[:4])
            kps = (
                [(float(pt[0]), float(pt[1])) for pt in face.kps]
                if getattr(face, "kps", None) is not None
                else []
            )
            raw_emb = getattr(face, "normed_embedding", None)
            if raw_emb is None:
                raw_emb = getattr(face, "embedding", None)
            emb_list: list[float] | None = None
            if raw_emb is not None:
                vec = np.asarray(raw_emb, dtype=np.float32)
                norm = float(np.linalg.norm(vec))
                if norm > 0:
                    vec = vec / norm
                emb_list = vec.tolist()
            results.append(
                DetectedFace(
                    bbox=(x1, y1, x2, y2),
                    det_score=float(getattr(face, "det_score", 0.0)),
                    landmarks=kps,
                    embedding=emb_list,
                )
            )
        return results


class FacePipelineService:
    """Implements acquisition, detection, quality assessment, alignment, and embedding."""

    def __init__(
        self,
        *,
        settings: Settings,
        analyzer: FaceAnalyzerProtocol | None = None,
    ) -> None:
        self._settings = settings
        self._analyzer: FaceAnalyzerProtocol = analyzer or InsightFaceAnalyzer(
            model_name=settings.insightface_model
        )

    @property
    def model_name(self) -> str:
        return self._analyzer.model_name

    def decode_camera_image(self, image_bytes: bytes) -> np.ndarray:
        """Step 1: Decode raw camera/upload bytes into an in-memory BGR image."""
        if not image_bytes:
            raise AppError(
                message="Image payload is empty.",
                code="empty_image",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if len(image_bytes) > self._settings.max_upload_size_bytes:
            raise AppError(
                message="Image exceeds maximum allowed upload size.",
                code="file_too_large",
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            )

        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        image = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if image is None or image.size == 0:
            raise AppError(
                message="Unable to decode image bytes as a valid image.",
                code="invalid_image",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        return image

    @staticmethod
    def align_face(image_bgr: np.ndarray, face: DetectedFace) -> np.ndarray:
        """Step 4: Align a detected face crop to canonical 112x112 coordinates."""
        if len(face.landmarks) == 5:
            src_pts = np.array(face.landmarks, dtype=np.float32)
            matrix, _ = cv2.estimateAffinePartial2D(
                src_pts, ARCFACE_REFERENCE_LANDMARKS, method=cv2.LMEDS
            )
            if matrix is not None:
                return cv2.warpAffine(image_bgr, matrix, (112, 112), borderValue=0.0)

        h, w = image_bgr.shape[:2]
        x1, y1, x2, y2 = face.bbox
        cx1, cy1 = max(0, x1), max(0, y1)
        cx2, cy2 = min(w, x2), min(h, y2)
        if cx2 <= cx1 or cy2 <= cy1:
            return cv2.resize(image_bgr, (112, 112))
        crop = image_bgr[cy1:cy2, cx1:cx2]
        return cv2.resize(crop, (112, 112))

    def assess_quality(
        self,
        image_bgr: np.ndarray,
        faces: list[DetectedFace],
    ) -> QualityCheckResult:
        """Step 3: Evaluate sharpness, lighting brightness, face size, and face count."""
        issues: list[str] = []
        gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
        brightness = float(np.mean(gray))
        sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())

        face_count = len(faces)
        face_size_px = 0

        if face_count == 0:
            issues.append("no_face_detected")
        elif face_count > 1:
            issues.append("multiple_faces_detected")

        if face_count >= 1:
            primary = max(faces, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))
            width = max(0, primary.bbox[2] - primary.bbox[0])
            height = max(0, primary.bbox[3] - primary.bbox[1])
            face_size_px = min(width, height)

            if face_size_px < self._settings.face_min_size_px:
                issues.append("face_too_small")
            if primary.det_score < 0.5:
                issues.append("low_detection_confidence_or_occlusion")

            h, w = gray.shape[:2]
            cx1, cy1 = max(0, primary.bbox[0]), max(0, primary.bbox[1])
            cx2, cy2 = min(w, primary.bbox[2]), min(h, primary.bbox[3])
            if cx2 > cx1 and cy2 > cy1:
                face_roi = gray[cy1:cy2, cx1:cx2]
                brightness = float(np.mean(face_roi))
                sharpness = float(cv2.Laplacian(face_roi, cv2.CV_64F).var())

        if brightness < self._settings.face_min_brightness:
            issues.append("too_dark")
        elif brightness > self._settings.face_max_brightness:
            issues.append("overexposed")

        if sharpness < self._settings.face_min_blur_variance:
            issues.append("too_blurry")

        # Normalize quality score 0..1
        sharp_norm = min(1.0, sharpness / max(1.0, self._settings.face_min_blur_variance * 3.0))
        size_norm = min(1.0, face_size_px / max(1.0, self._settings.face_min_size_px * 2.0))
        bright_penalty = 0.0 if ("too_dark" in issues or "overexposed" in issues) else 1.0
        quality_score = round((0.45 * sharp_norm) + (0.35 * size_norm) + (0.20 * bright_penalty), 4)

        passed = len(issues) == 0
        return QualityCheckResult(
            passed=passed,
            face_count=face_count,
            quality_score=quality_score,
            brightness=round(brightness, 2),
            sharpness=round(sharpness, 2),
            face_size_px=face_size_px,
            issues=issues,
        )

    def process_frame(self, image_bytes: bytes) -> PipelineExtractionResult:
        """Execute steps 1-5: acquire, detect, assess quality, align, and embed."""
        image_bgr = self.decode_camera_image(image_bytes)
        faces = self._analyzer.analyze(image_bgr)
        quality = self.assess_quality(image_bgr, faces)

        if not quality.passed or len(faces) != 1:
            return PipelineExtractionResult(
                quality=quality,
                embedding=None,
                det_score=faces[0].det_score if faces else 0.0,
                aligned_shape=None,
            )

        face = faces[0]
        aligned = self.align_face(image_bgr, face)
        embedding = face.embedding
        if embedding is None:
            raise AppError(
                message="Face embedding could not be extracted from the aligned face.",
                code="embedding_extraction_failed",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )

        return PipelineExtractionResult(
            quality=quality,
            embedding=embedding,
            det_score=face.det_score,
            aligned_shape=(aligned.shape[0], aligned.shape[1]),
        )
