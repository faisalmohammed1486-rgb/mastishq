"""Tests for Phase 03 People Memory enrollment, recognition pipeline, isolation, and consent."""

from pathlib import Path

import cv2
import numpy as np
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

from app.core.config import Settings
from app.main import create_app
from app.repositories.init_db import init_database
from app.services.face_pipeline_service import DetectedFace


class StubInsightFaceAnalyzer:
    """Controllable InsightFace stub paired with real OpenCV decoding, quality, and alignment."""

    def __init__(self) -> None:
        self.model_name = "buffalo_l"
        self.next_faces: list[DetectedFace] = []

    def analyze(self, image_bgr: np.ndarray) -> list[DetectedFace]:
        _ = image_bgr
        return self.next_faces


def _make_jpeg_bytes(
    *,
    width: int = 320,
    height: int = 320,
    brightness: int = 130,
    blur: bool = False,
) -> bytes:
    """Create a synthetic high-contrast or degraded OpenCV image encoded as JPEG."""
    img = np.full((height, width, 3), brightness, dtype=np.uint8)
    if not blur:
        # Draw textured facial-region edges so Laplacian sharpness passes realistic thresholds
        line1_color = (
            (max(0, brightness - 12), max(0, brightness - 12), min(255, brightness + 18))
            if brightness < 45
            else (max(0, brightness - 70), 80, 200)
        )
        line2_color = (
            (min(255, brightness + 18), min(255, brightness + 12), max(0, brightness - 10))
            if brightness < 45
            else (min(255, brightness + 70), 190, 90)
        )
        for step in range(40, 260, 14):
            cv2.line(img, (step, 40), (step, 260), line1_color, 2)
            cv2.line(img, (40, step), (260, step), line2_color, 2)
    _, buf = cv2.imencode(".jpg", img)
    return buf.tobytes()


def _unit_vector(dim: int, seed_index: int, secondary_weight: float = 0.0) -> list[float]:
    vec = np.zeros(dim, dtype=np.float32)
    vec[seed_index] = 1.0
    if secondary_weight != 0.0:
        vec[(seed_index + 1) % dim] = secondary_weight
    vec = vec / np.linalg.norm(vec)
    return vec.tolist()


def _build_face(
    embedding: list[float],
    *,
    det_score: float = 0.96,
    size: int = 160,
    angled: bool = False,
) -> DetectedFace:
    offset = 10.0 if angled else 0.0
    landmarks = [
        (110.0 + offset, 110.0),
        (180.0 + offset, 112.0),
        (145.0 + offset, 150.0),
        (120.0 + offset, 190.0),
        (170.0 + offset, 190.0),
    ]
    return DetectedFace(
        bbox=(70, 70, 70 + size, 70 + size),
        det_score=det_score,
        landmarks=landmarks,
        embedding=embedding,
    )


def _create_app_with_analyzer(
    tmp_path: Path,
    analyzer: StubInsightFaceAnalyzer,
    *,
    face_recognition_demo_mode: bool = False,
):
    settings = Settings(
        app_name="Masthishq",
        app_env="test",
        log_level="WARNING",
        database_url=f"sqlite+pysqlite:///{tmp_path / 'people.db'}",
        qdrant_url=":memory:",
        local_storage_path=str(tmp_path / "storage"),
        jwt_secret_key="test-secret-key-at-least-thirty-two-bytes-long",
        face_recognition_threshold=0.55,
        face_ambiguity_margin=0.06,
        face_recognition_demo_mode=face_recognition_demo_mode,
    )
    app = create_app(
        settings=settings,
        qdrant_client=QdrantClient(location=":memory:"),
        face_analyzer=analyzer,
    )
    init_database(app.state.db_engine, app.state.session_factory)
    return app


def _register_patient_and_enable_face_consent(
    client: TestClient,
    email: str,
    patient_name: str,
) -> tuple[dict[str, str], str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "Password123!",
            "full_name": "Primary Caregiver",
            "role": "caregiver",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['tokens']['access_token']}"}
    patient = client.post(
        "/api/v1/patients",
        headers=headers,
        json={"display_name": patient_name, "preferred_name": "Appa"},
    )
    assert patient.status_code == 201
    patient_id = patient.json()["id"]

    consent = client.put(
        f"/api/v1/patients/{patient_id}/consents/face_recognition",
        headers=headers,
        json={"status": "granted"},
    )
    assert consent.status_code == 200
    return headers, patient_id


def test_enrollment_recognition_conditions_and_personalized_introduction(tmp_path: Path) -> None:
    analyzer = StubInsightFaceAnalyzer()
    app = _create_app_with_analyzer(tmp_path, analyzer)

    with TestClient(app) as client:
        headers, patient_id = _register_patient_and_enable_face_consent(
            client, "caregiver.people@example.com", "Raghavendra Rao"
        )

        # Create family member & verified memory together
        fm = client.post(
            f"/api/v1/patients/{patient_id}/family-members",
            headers=headers,
            json={"full_name": "Rahul", "relationship_to_patient": "Son"},
        )
        assert fm.status_code == 201
        rahul_id = fm.json()["id"]

        mem = client.post(
            f"/api/v1/patients/{patient_id}/memories",
            headers=headers,
            json={
                "title": "Family trip to Mysore",
                "description": "Walking through Mysore Palace gardens with Rahul.",
                "category_slug": "family",
                "event_year": 2018,
                "family_member_ids": [rahul_id],
            },
        )
        assert mem.status_code == 201
        memory_id = mem.json()["id"]

        # Enrollment blocked before per-person consent
        rahul_emb_1 = _unit_vector(512, 10)
        rahul_emb_2 = _unit_vector(512, 10, secondary_weight=0.05)
        analyzer.next_faces = [_build_face(rahul_emb_1)]
        frame_ok = _make_jpeg_bytes()

        rec_without_enrollment = client.post(
            f"/api/v1/patients/{patient_id}/people/recognize",
            headers=headers,
            files={"frame": ("cam.jpg", frame_ok, "image/jpeg")},
        )
        assert rec_without_enrollment.status_code == 200
        assert rec_without_enrollment.json()["status"] == "unknown"
        assert rec_without_enrollment.json()["confidence"] is None
        assert "No family face photos are enrolled" in rec_without_enrollment.json()["introduction"]

        blocked_enroll = client.post(
            f"/api/v1/patients/{patient_id}/people/{rahul_id}/enroll",
            headers=headers,
            files=[("files", ("rahul1.jpg", frame_ok, "image/jpeg"))],
        )
        assert blocked_enroll.status_code == 403

        # Grant per-person enrollment consent and enroll multiple photos (front + angled)
        consent_person = client.put(
            f"/api/v1/patients/{patient_id}/people/{rahul_id}/consent",
            headers=headers,
            json={"status": "granted"},
        )
        assert consent_person.status_code == 200

        analyzer.next_faces = [_build_face(rahul_emb_1, angled=False)]
        enroll = client.post(
            f"/api/v1/patients/{patient_id}/people/{rahul_id}/enroll",
            headers=headers,
            files=[
                ("files", ("rahul_front.jpg", frame_ok, "image/jpeg")),
                ("files", ("rahul_angle.jpg", frame_ok, "image/jpeg")),
            ],
        )
        assert enroll.status_code == 201
        assert enroll.json()["embedding_count"] == 2
        assert enroll.json()["verification_status"] == "verified"
        verify_profile = client.post(
            f"/api/v1/patients/{patient_id}/people/{rahul_id}/verify",
            headers=headers,
            json={"verification_status": "verified"},
        )
        assert verify_profile.status_code == 404

        # 1) The consented, enrolled profile is recognized without a verification endpoint.
        analyzer.next_faces = [_build_face(rahul_emb_2, angled=True)]
        rec_known = client.post(
            f"/api/v1/patients/{patient_id}/people/recognize",
            headers=headers,
            files={"frame": ("cam.jpg", frame_ok, "image/jpeg")},
        )
        assert rec_known.status_code == 200
        body = rec_known.json()
        assert body["status"] == "recognized"
        assert body["frame_retained"] is False
        assert "Hello! This is Rahul, your son." in body["introduction"]
        assert "lovely family memories together" in body["introduction"]
        assert memory_id in body["source_memory_ids"]

        # 2) Unknown person rejected
        stranger_emb = _unit_vector(512, 200)
        analyzer.next_faces = [_build_face(stranger_emb)]
        rec_unknown = client.post(
            f"/api/v1/patients/{patient_id}/people/recognize",
            headers=headers,
            files={"frame": ("stranger.jpg", frame_ok, "image/jpeg")},
        )
        assert rec_unknown.status_code == 200
        assert rec_unknown.json()["status"] == "unknown"
        assert rec_unknown.json()["person"] is None

        # 3) Poor lighting (too dark) rejected
        dark_frame = _make_jpeg_bytes(brightness=12)
        analyzer.next_faces = [_build_face(rahul_emb_1)]
        rec_dark = client.post(
            f"/api/v1/patients/{patient_id}/people/recognize",
            headers=headers,
            files={"frame": ("dark.jpg", dark_frame, "image/jpeg")},
        )
        assert rec_dark.status_code == 200
        assert rec_dark.json()["status"] == "poor_quality"
        assert "too_dark" in rec_dark.json()["quality"]["issues"]

        # 4) Blurry / poor quality rejected
        blurry_frame = _make_jpeg_bytes(blur=True)
        rec_blur = client.post(
            f"/api/v1/patients/{patient_id}/people/recognize",
            headers=headers,
            files={"frame": ("blur.jpg", blurry_frame, "image/jpeg")},
        )
        assert rec_blur.status_code == 200
        assert rec_blur.json()["status"] == "poor_quality"
        assert "too_blurry" in rec_blur.json()["quality"]["issues"]

        # 5) Multiple faces rejected
        analyzer.next_faces = [_build_face(rahul_emb_1), _build_face(stranger_emb)]
        rec_multi = client.post(
            f"/api/v1/patients/{patient_id}/people/recognize",
            headers=headers,
            files={"frame": ("group.jpg", frame_ok, "image/jpeg")},
        )
        assert rec_multi.status_code == 200
        assert rec_multi.json()["status"] == "multiple_faces"

        # 6) Occlusion / low detection confidence rejected
        analyzer.next_faces = [_build_face(rahul_emb_1, det_score=0.30)]
        rec_occluded = client.post(
            f"/api/v1/patients/{patient_id}/people/recognize",
            headers=headers,
            files={"frame": ("occluded.jpg", frame_ok, "image/jpeg")},
        )
        assert rec_occluded.status_code == 200
        assert rec_occluded.json()["status"] == "poor_quality"
        assert "low_detection_confidence_or_occlusion" in rec_occluded.json()["quality"]["issues"]


def test_local_demo_directly_enrolls_and_recognizes_without_consent(tmp_path: Path) -> None:
    analyzer = StubInsightFaceAnalyzer()
    app = _create_app_with_analyzer(tmp_path, analyzer, face_recognition_demo_mode=True)

    with TestClient(app) as client:
        registration = client.post(
            "/api/v1/auth/register",
            json={
                "email": "caregiver.demo@example.com",
                "password": "Password123!",
                "full_name": "Demo Caregiver",
                "role": "caregiver",
            },
        )
        assert registration.status_code == 201
        headers = {
            "Authorization": f"Bearer {registration.json()['tokens']['access_token']}"
        }
        patient = client.post(
            "/api/v1/patients",
            headers=headers,
            json={"display_name": "Demo Patient", "preferred_name": "Appa"},
        )
        assert patient.status_code == 201
        patient_id = patient.json()["id"]

        person = client.post(
            f"/api/v1/patients/{patient_id}/family-members",
            headers=headers,
            json={"full_name": "Rahul", "relationship_to_patient": "Son"},
        )
        assert person.status_code == 201
        person_id = person.json()["id"]

        frame = _make_jpeg_bytes()
        analyzer.next_faces = [_build_face(_unit_vector(512, 10))]
        enrolled = client.post(
            f"/api/v1/patients/{patient_id}/people/{person_id}/enroll",
            headers=headers,
            files=[("files", ("rahul.jpg", frame, "image/jpeg"))],
        )
        assert enrolled.status_code == 201, enrolled.text
        assert enrolled.json()["embedding_count"] == 1
        assert enrolled.json()["enrollment_consent_status"] == "pending"

        consents = client.get(
            f"/api/v1/patients/{patient_id}/consents",
            headers=headers,
        )
        assert consents.status_code == 200
        assert not any(consent["scope"] == "face_recognition" for consent in consents.json())

        listed_people = client.get(
            f"/api/v1/patients/{patient_id}/people",
            headers=headers,
        )
        assert listed_people.status_code == 200
        assert listed_people.json()[0]["enrollment_photos"][0]["original_filename"] == "rahul.jpg"

        analyzer.next_faces = [_build_face(_unit_vector(512, 10))]
        recognized = client.post(
            f"/api/v1/patients/{patient_id}/people/recognize",
            headers=headers,
            files={"frame": ("camera.jpg", frame, "image/jpeg")},
        )
        assert recognized.status_code == 200
        assert recognized.json()["status"] == "recognized"
        assert recognized.json()["person"]["id"] == person_id

        revoked = client.put(
            f"/api/v1/patients/{patient_id}/people/{person_id}/consent",
            headers=headers,
            json={"status": "revoked"},
        )
        assert revoked.status_code == 200
        blocked_reenrollment = client.post(
            f"/api/v1/patients/{patient_id}/people/{person_id}/enroll",
            headers=headers,
            files=[("files", ("rahul.jpg", frame, "image/jpeg"))],
        )
        assert blocked_reenrollment.status_code == 403


def test_similar_looking_people_uncertainty_and_threshold_calibration(tmp_path: Path) -> None:
    analyzer = StubInsightFaceAnalyzer()
    app = _create_app_with_analyzer(tmp_path, analyzer)

    with TestClient(app) as client:
        headers, patient_id = _register_patient_and_enable_face_consent(
            client, "twins@example.com", "Patient Twins"
        )
        frame_ok = _make_jpeg_bytes()

        p1 = client.post(
            f"/api/v1/patients/{patient_id}/family-members",
            headers=headers,
            json={"full_name": "Arjun", "relationship_to_patient": "Brother"},
        ).json()["id"]
        p2 = client.post(
            f"/api/v1/patients/{patient_id}/family-members",
            headers=headers,
            json={"full_name": "Karan", "relationship_to_patient": "Brother"},
        ).json()["id"]

        for pid, sec in ((p1, 0.0), (p2, 0.04)):
            client.put(
                f"/api/v1/patients/{patient_id}/people/{pid}/consent",
                headers=headers,
                json={"status": "granted"},
            )
            analyzer.next_faces = [_build_face(_unit_vector(512, 30, secondary_weight=sec))]
            client.post(
                f"/api/v1/patients/{patient_id}/people/{pid}/enroll",
                headers=headers,
                files=[("files", ("twin.jpg", frame_ok, "image/jpeg"))],
            )

        # Probe halfway between Arjun and Karan -> uncertain (margin < 0.06)
        analyzer.next_faces = [_build_face(_unit_vector(512, 30, secondary_weight=0.02))]
        rec = client.post(
            f"/api/v1/patients/{patient_id}/people/recognize",
            headers=headers,
            files={"frame": ("probe.jpg", frame_ok, "image/jpeg")},
        )
        assert rec.status_code == 200
        assert rec.json()["status"] == "uncertain"

        # Calibration endpoint
        cal = client.post(
            f"/api/v1/patients/{patient_id}/people/calibrate-threshold",
            headers=headers,
            json={
                "genuine_scores": [0.72, 0.68, 0.61, 0.79],
                "impostor_scores": [0.18, 0.25, 0.31, 0.22],
            },
        )
        assert cal.status_code == 200
        assert 0.40 <= cal.json()["recommended_threshold"] <= 0.60


def test_patient_isolation_consent_revocation_and_biometric_deletion(tmp_path: Path) -> None:
    analyzer = StubInsightFaceAnalyzer()
    app = _create_app_with_analyzer(tmp_path, analyzer)

    with TestClient(app) as client:
        headers_a, patient_a = _register_patient_and_enable_face_consent(
            client, "iso.a@example.com", "Patient A"
        )
        headers_b, patient_b = _register_patient_and_enable_face_consent(
            client, "iso.b@example.com", "Patient B"
        )

        frame_ok = _make_jpeg_bytes()
        shared_emb = _unit_vector(512, 77)
        analyzer.next_faces = [_build_face(shared_emb)]

        # Enroll in Patient A only
        fm_a = client.post(
            f"/api/v1/patients/{patient_a}/family-members",
            headers=headers_a,
            json={"full_name": "Meera", "relationship_to_patient": "Daughter"},
        ).json()["id"]
        client.put(
            f"/api/v1/patients/{patient_a}/people/{fm_a}/consent",
            headers=headers_a,
            json={"status": "granted"},
        )
        client.post(
            f"/api/v1/patients/{patient_a}/people/{fm_a}/enroll",
            headers=headers_a,
            files=[("files", ("meera.jpg", frame_ok, "image/jpeg"))],
        )

        # Patient B must NOT recognize Patient A's enrolled person
        rec_b = client.post(
            f"/api/v1/patients/{patient_b}/people/recognize",
            headers=headers_b,
            files={"frame": ("probe.jpg", frame_ok, "image/jpeg")},
        )
        assert rec_b.status_code == 200
        assert rec_b.json()["status"] == "unknown"

        # Revoking per-person consent purges embeddings and causes unknown result
        revoked = client.put(
            f"/api/v1/patients/{patient_a}/people/{fm_a}/consent",
            headers=headers_a,
            json={"status": "revoked"},
        )
        assert revoked.status_code == 200
        assert revoked.json()["embedding_count"] == 0

        rec_after_revoke = client.post(
            f"/api/v1/patients/{patient_a}/people/recognize",
            headers=headers_a,
            files={"frame": ("probe.jpg", frame_ok, "image/jpeg")},
        )
        assert rec_after_revoke.status_code == 200
        assert rec_after_revoke.json()["status"] == "unknown"

        # Re-grant and delete biometrics explicitly
        client.put(
            f"/api/v1/patients/{patient_a}/people/{fm_a}/consent",
            headers=headers_a,
            json={"status": "granted"},
        )
        client.post(
            f"/api/v1/patients/{patient_a}/people/{fm_a}/enroll",
            headers=headers_a,
            files=[("files", ("meera2.jpg", frame_ok, "image/jpeg"))],
        )
        deleted = client.delete(
            f"/api/v1/patients/{patient_a}/people/{fm_a}/biometrics",
            headers=headers_a,
        )
        assert deleted.status_code == 200
        assert deleted.json()["embedding_count"] == 0
        assert deleted.json()["enrollment_photos"] == []

        # Revoking patient-level face_recognition consent blocks recognition (403)
        client.put(
            f"/api/v1/patients/{patient_a}/consents/face_recognition",
            headers=headers_a,
            json={"status": "revoked"},
        )
        blocked_rec = client.post(
            f"/api/v1/patients/{patient_a}/people/recognize",
            headers=headers_a,
            files={"frame": ("probe.jpg", frame_ok, "image/jpeg")},
        )
        assert blocked_rec.status_code == 403


def test_patient_owned_profile_can_enroll_tagged_memory_lane_photo_and_recognize(
    tmp_path: Path,
) -> None:
    analyzer = StubInsightFaceAnalyzer()
    app = _create_app_with_analyzer(tmp_path, analyzer)

    with TestClient(app) as client:
        patient_registration = client.post(
            "/api/v1/auth/register",
            json={
                "email": "memory.patient@example.com",
                "password": "Password123!",
                "full_name": "Asha Patient",
                "role": "patient",
            },
        )
        assert patient_registration.status_code == 201, patient_registration.text
        patient_headers = {
            "Authorization": (
                f"Bearer {patient_registration.json()['tokens']['access_token']}"
            )
        }
        patient_id = client.get("/api/v1/patients", headers=patient_headers).json()[0]["id"]

        sharing = client.get(
            f"/api/v1/patients/{patient_id}/sharing", headers=patient_headers
        )
        assert sharing.status_code == 200, sharing.text
        caregiver_headers = _register_caregiver_only(
            client, "caregiver.photo@example.com"
        )
        access_request = client.post(
            "/api/v1/patients/access-requests",
            headers=caregiver_headers,
            json={
                "share_code": sharing.json()["share_code"],
                "relationship_label": "Daughter",
            },
        )
        assert access_request.status_code == 201, access_request.text
        approval = client.post(
            (
                f"/api/v1/patients/{patient_id}/access-requests/"
                f"{access_request.json()['id']}/review"
            ),
            headers=patient_headers,
            json={"decision": "approved"},
        )
        assert approval.status_code == 200, approval.text

        face_consent = client.put(
            f"/api/v1/patients/{patient_id}/consents/face_recognition",
            headers=patient_headers,
            json={"status": "granted"},
        )
        assert face_consent.status_code == 200, face_consent.text

        person_response = client.post(
            f"/api/v1/patients/{patient_id}/family-members",
            headers=caregiver_headers,
            json={"full_name": "Rahul", "relationship_to_patient": "Son"},
        )
        assert person_response.status_code == 201, person_response.text
        person_id = person_response.json()["id"]

        pending_people = client.get(
            f"/api/v1/patients/{patient_id}/people", headers=patient_headers
        )
        assert pending_people.status_code == 200, pending_people.text
        assert [person["id"] for person in pending_people.json()] == [person_id]

        person_consent = client.put(
            f"/api/v1/patients/{patient_id}/people/{person_id}/consent",
            headers=patient_headers,
            json={"status": "granted"},
        )
        assert person_consent.status_code == 200, person_consent.text

        frame = _make_jpeg_bytes()
        memory_photo = client.post(
            f"/api/v1/patients/{patient_id}/photographs",
            headers=caregiver_headers,
            files={"file": ("rahul.jpg", frame, "image/jpeg")},
            data={"caption": "Rahul with Asha", "family_member_ids": person_id},
        )
        assert memory_photo.status_code == 201, memory_photo.text
        assert memory_photo.json()["tagged_family_members"][0]["id"] == person_id

        analyzer.next_faces = [_build_face(_unit_vector(512, 81))]
        enrolled = client.post(
            (
                f"/api/v1/patients/{patient_id}/people/{person_id}/"
                f"enroll-from-photograph/{memory_photo.json()['id']}"
            ),
            headers=caregiver_headers,
        )
        assert enrolled.status_code == 201, enrolled.text
        assert enrolled.json()["embedding_count"] == 1

        repeated_enrollment = client.post(
            (
                f"/api/v1/patients/{patient_id}/people/{person_id}/"
                f"enroll-from-photograph/{memory_photo.json()['id']}"
            ),
            headers=caregiver_headers,
        )
        assert repeated_enrollment.status_code == 201, repeated_enrollment.text
        assert repeated_enrollment.json()["embedding_count"] == 1

        analyzer.next_faces = [_build_face(_unit_vector(512, 81))]
        recognized = client.post(
            f"/api/v1/patients/{patient_id}/people/recognize",
            headers=patient_headers,
            files={"frame": ("camera.jpg", frame, "image/jpeg")},
        )
        assert recognized.status_code == 200, recognized.text
        assert recognized.json()["status"] == "recognized"
        assert recognized.json()["person"]["full_name"] == "Rahul"


def _register_caregiver_only(client: TestClient, email: str) -> dict[str, str]:
    registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "Password123!",
            "full_name": "Caregiver",
            "role": "caregiver",
        },
    )
    assert registration.status_code == 201, registration.text
    return {"Authorization": f"Bearer {registration.json()['tokens']['access_token']}"}
