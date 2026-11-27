"""Tests for Phase 04 AI Environmental Awareness object detection, safety, and fallback."""

from pathlib import Path

import cv2
import numpy as np
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

from app.core.config import Settings
from app.main import create_app
from app.repositories.init_db import init_database
from app.services.object_detector_service import (
    DetectorUnavailableError,
    RawObjectDetection,
)


class StubYoloDetector:
    """Controllable YOLO detector stub for testing confidence, classes, and fallback."""

    def __init__(self) -> None:
        self.model_name = "yolov8n.pt"
        self.next_detections: list[RawObjectDetection] = []
        self.unavailable = False

    def detect(
        self,
        image_bgr: np.ndarray,
        *,
        confidence_threshold: float,
        max_detections: int,
    ) -> list[RawObjectDetection]:
        _ = image_bgr
        if self.unavailable:
            raise DetectorUnavailableError("YOLO weights missing in offline environment")
        filtered = [d for d in self.next_detections if d.confidence >= confidence_threshold]
        return filtered[:max_detections]


def _make_sample_frame() -> bytes:
    img = np.full((240, 320, 3), 128, dtype=np.uint8)
    cv2.rectangle(img, (40, 40), (160, 180), (200, 140, 80), 3)
    _, buf = cv2.imencode(".jpg", img)
    return buf.tobytes()


def _build_awareness_app(tmp_path: Path, detector: StubYoloDetector):
    settings = Settings(
        app_name="Masthishq",
        app_env="test",
        log_level="WARNING",
        database_url=f"sqlite+pysqlite:///{tmp_path / 'awareness.db'}",
        qdrant_url=":memory:",
        local_storage_path=str(tmp_path / "storage"),
        jwt_secret_key="test-secret-key-at-least-thirty-two-bytes-long",
        yolo_confidence_threshold=0.45,
        yolo_max_detections=10,
    )
    app = create_app(
        settings=settings,
        qdrant_client=QdrantClient(location=":memory:"),
        object_detector=detector,
    )
    init_database(app.state.db_engine, app.state.session_factory)
    return app


def _setup_patient_with_object_consent(
    client: TestClient,
    email: str,
    patient_name: str,
) -> tuple[dict[str, str], str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "Password123!",
            "full_name": "Caregiver Lead",
            "role": "caregiver",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['tokens']['access_token']}"}
    patient = client.post(
        "/api/v1/patients",
        headers=headers,
        json={"display_name": patient_name},
    )
    assert patient.status_code == 201
    patient_id = patient.json()["id"]

    consent = client.put(
        f"/api/v1/patients/{patient_id}/consents/object_recognition",
        headers=headers,
        json={"status": "granted"},
    )
    assert consent.status_code == 200
    return headers, patient_id


def test_object_detection_contextual_retrieval_and_medicine_safety(tmp_path: Path) -> None:
    detector = StubYoloDetector()
    app = _build_awareness_app(tmp_path, detector)

    with TestClient(app) as client:
        headers, patient_id = _setup_patient_with_object_consent(
            client, "aware.owner@example.com", "Raghavendra Rao"
        )

        # Add an approved memory with an attached photograph
        mem_resp = client.post(
            f"/api/v1/patients/{patient_id}/memories",
            headers=headers,
            json={
                "title": "Framed Family Portrait",
                "description": "Taken on the verandah with Meera and Rahul.",
                "category_slug": "family",
            },
        )
        assert mem_resp.status_code == 201
        photo_memory_id = mem_resp.json()["id"]

        png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRfake-png"
        upload_img = client.post(
            f"/api/v1/patients/{patient_id}/memories/{photo_memory_id}/images",
            headers=headers,
            files={"file": ("portrait.png", png_bytes, "image/png")},
        )
        assert upload_img.status_code == 201

        # Add another verified memory mentioning a favorite blue cup
        cup_mem = client.post(
            f"/api/v1/patients/{patient_id}/memories",
            headers=headers,
            json={
                "title": "Morning Tea Cup",
                "description": "Your favorite ceramic cup for ginger tea.",
                "category_slug": "daily_life",
            },
        )
        assert cup_mem.status_code == 201

        detector.next_detections = [
            RawObjectDetection(raw_label="photograph", confidence=0.91, bbox=(20, 20, 140, 160)),
            RawObjectDetection(raw_label="cup", confidence=0.83, bbox=(170, 50, 250, 150)),
            RawObjectDetection(
                raw_label="medicine_packaging", confidence=0.77, bbox=(260, 80, 310, 180)
            ),
            # Below threshold (0.45) -> must be excluded
            RawObjectDetection(raw_label="chair", confidence=0.22, bbox=(10, 10, 50, 50)),
        ]

        frame = _make_sample_frame()
        resp = client.post(
            f"/api/v1/patients/{patient_id}/awareness/analyze",
            headers=headers,
            files={"frame": ("room.jpg", frame, "image/jpeg")},
            data={"include_crops": "true"},
        )
        assert resp.status_code == 200
        payload = resp.json()
        assert payload["frame_retained"] is False
        assert payload["model_available"] is True
        assert payload["degraded"] is False
        assert len(payload["detections"]) == 3

        by_class = {d["object_class"]: d for d in payload["detections"]}
        assert "chair" not in by_class

        photo_det = by_class["photograph"]
        assert photo_det["crop_base64"] is not None
        assert photo_memory_id in photo_det["source_memory_ids"]
        assert "family photographs" in photo_det["contextual_description"]

        cup_det = by_class["cup"]
        assert len(cup_det["source_memory_ids"]) >= 1

        med_det = by_class["medicine_packaging"]
        assert med_det["is_safety_notice"] is True
        assert med_det["related_memories"] == []
        assert "cannot identify medications" in med_det["contextual_description"]


def test_awareness_permissions_camera_failure_and_model_fallback(tmp_path: Path) -> None:
    detector = StubYoloDetector()
    app = _build_awareness_app(tmp_path, detector)

    with TestClient(app) as client:
        headers_a, patient_a = _setup_patient_with_object_consent(
            client, "aware.a@example.com", "Patient A"
        )
        headers_b, _patient_b = _setup_patient_with_object_consent(
            client, "aware.b@example.com", "Patient B"
        )

        frame = _make_sample_frame()

        # Cross-patient access denied (403)
        cross = client.post(
            f"/api/v1/patients/{patient_a}/awareness/analyze",
            headers=headers_b,
            files={"frame": ("room.jpg", frame, "image/jpeg")},
        )
        assert cross.status_code == 403

        # Corrupt / invalid camera image payload returns 400
        corrupt = client.post(
            f"/api/v1/patients/{patient_a}/awareness/analyze",
            headers=headers_a,
            files={"frame": ("broken.jpg", b"not-an-image", "image/jpeg")},
        )
        assert corrupt.status_code == 400

        # Unavailable YOLO model degrades gracefully (200 degraded=True)
        detector.unavailable = True
        degraded = client.post(
            f"/api/v1/patients/{patient_a}/awareness/analyze",
            headers=headers_a,
            files={"frame": ("room.jpg", frame, "image/jpeg")},
        )
        assert degraded.status_code == 200
        assert degraded.json()["degraded"] is True
        assert degraded.json()["model_available"] is False
        assert degraded.json()["detections"] == []

        # Revoking object_recognition consent blocks analysis (403)
        revoke = client.put(
            f"/api/v1/patients/{patient_a}/consents/object_recognition",
            headers=headers_a,
            json={"status": "revoked"},
        )
        assert revoke.status_code == 200
        blocked = client.post(
            f"/api/v1/patients/{patient_a}/awareness/analyze",
            headers=headers_a,
            files={"frame": ("room.jpg", frame, "image/jpeg")},
        )
        assert blocked.status_code == 403
