# Masthishq People Memory & Face Recognition Pipeline

## 1. Overview & Safety Principles

Masthishq's **People Memory** system assists individuals living with dementia by gently introducing enrolled, consented family members and surfacing shared memories.

- **Non-Proof Boundary:** Face recognition is a probabilistic memory aid—never proof of legal identity, authorization, or trustworthiness. Every recognition response includes an explicit safety notice.
- **Opt-In Biometrics:** `face_recognition` patient consent starts ungranted. Both patient-level `face_recognition` consent and per-person `enrollment_consent_status == "granted"` are required before biometric embeddings are stored or matched.
- **Minimal Frame Retention:** Live camera recognition frames (`POST /api/v1/patients/{patient_id}/people/recognize`) are decoded and analyzed strictly in memory (`frame_retained: false`) and are never written to object storage or PostgreSQL.
- **Patient-Controlled Camera:** Patient mode only analyzes frames after the patient starts the camera. It checks every few seconds, speaks a familiar person's introduction once while they remain in view, and stops when the camera is stopped or face-recognition consent is revoked. Unknown and uncertain people are not announced.

## 2. Caregiver Setup and Patient Use

1. Register/sign in to the patient's own Patient account first; this creates the patient profile the camera will use. Copy its permanent code from Profile.
2. Register/sign in as a caregiver, enter the patient's code under Patients, and wait for the patient to approve the request.
3. In caregiver mode, open People and add a family member's name and relationship. The patient grants patient-level face-recognition consent and consent for that person.
4. Open Memory Lane in caregiver mode. Upload a clear, single-face photo or find an existing photo in the patient's library, tag the correct family member, then use the photo card's **Use for [name]'s face recognition** action. Network contributions are not automatically enrolled; the caregiver must tag and enroll their photo here. Group photos are rejected for recognition enrollment.
5. Recognition is available after the patient has granted face-recognition consent and per-person enrollment consent. No separate profile verification is needed. Alternatively, upload enrollment photos directly from the People page.
6. Sign in with the patient's account, open People, and start the camera to hear an introduction such as "Hello! This is Rahul, your son." Camera frames are processed for recognition but are not stored. If spoken output is unavailable, the introduction remains visible on screen.

---

## 3. The 9-Step Recognition Pipeline

Implemented in `backend/app/services/face_pipeline_service.py` and `backend/app/services/people_service.py`:

1. **Camera Image Acquisition:** Validates size/MIME/bytes and decodes in-memory BGR arrays via OpenCV (`cv2.imdecode`).
2. **Face Detection:** Detects all faces, bounding boxes, 5-point landmarks, and detection confidence via InsightFace (`FaceAnalysis`).
3. **Image Quality Assessment:** Evaluates face count (rejecting `0` or `>1` faces), minimum face crop size (`FACE_MIN_SIZE_PX`, default `64` px), detector confidence / occlusion (`det_score >= 0.50`), brightness bounds (`FACE_MIN_BRIGHTNESS=35`, `FACE_MAX_BRIGHTNESS=235`), and Laplacian sharpness (`FACE_MIN_BLUR_VARIANCE=35.0`).
4. **Face Alignment:** Performs 5-point similarity affine alignment (`cv2.estimateAffinePartial2D` + `cv2.warpAffine`) to canonical `112x112` ArcFace coordinates.
5. **Embedding Generation:** Extracts L2-normalized 512-dim InsightFace (`buffalo_l`) embeddings.
6. **Patient-Filtered Comparison:** Queries Qdrant collection `{QDRANT_COLLECTION_PREFIX}_faces` filtered strictly by `patient_id`, `enrollment_consent_status == "granted"`, and `is_active == "true"` (with a PostgreSQL cosine fallback if Qdrant is offline).
7. **Confidence Evaluation:** Applies configurable `FACE_RECOGNITION_THRESHOLD` (default `0.45`) and `FACE_AMBIGUITY_MARGIN` (default `0.06` minimum separation between the top-1 and top-2 distinct enrolled people).
8. **Unknown-Person Rejection:** Rejects uncertain, low-quality, occluded, multi-face, or below-threshold frames with a neutral message (`"unknown"`, `"uncertain"`, `"poor_quality"`, or `"multiple_faces"`) without guessing.
9. **Consented Profile & Shared Memory Retrieval:** Retrieves the consented `FamilyMember` profile and shared memories via `MemoryRetrievalService`, generating a strictly fact-grounded introduction.

Face-profile verification is not a separate approval step. Patient-level face-recognition
consent and per-person enrollment consent remain required.

---

## 4. Threshold Calibration Process

Thresholds are **never** treated as arbitrary constants:
- `POST /api/v1/patients/{patient_id}/people/calibrate-threshold` (`backend/app/services/face_calibration.py`) accepts sets of genuine (same-person) and impostor (different-person) cosine similarity scores.
- It computes **False Accept Rate (FAR)**, **False Reject Rate (FRR)**, **True Accept Rate (TAR)**, **Accuracy**, and **F1** across candidate thresholds and recommends the Equal-Error-Rate (EER) neighborhood threshold minimizing `|FAR - FRR|`.

---

## 5. Consent Revocation & Embedding Deletion

- **Per-Person Revocation:** `PUT /api/v1/patients/{patient_id}/people/{person_id}/consent` (`status="revoked"`) immediately deletes that person's vectors from Qdrant and wipes `FaceEmbeddingRecord.embedding_vector`.
- **Biometric Deletion:** `DELETE /api/v1/patients/{patient_id}/people/{person_id}/biometrics` deletes all face embeddings and stored enrollment photographs.
- **Patient-Level Revocation:** Revoking `face_recognition` consent via `PUT /api/v1/patients/{patient_id}/consents/face_recognition` purges all face embeddings for that patient across Qdrant and PostgreSQL.

---

## 6. Known Limitations

1. **Lighting & Camera Quality:** Severe backlighting, motion blur, or low resolution degrades recognition accuracy; quality gates intentionally reject such frames as `"poor_quality"` rather than guessing.
2. **Similar-Looking Relatives:** Twins or closely resembling family members can produce close cosine scores; the ambiguity margin safely returns `"uncertain"` so a caregiver can confirm.
3. **Occlusion & Extreme Angles:** Masks, sunglasses, or extreme profile poses (>45°) reduce landmark confidence and may fall back to `"unknown"` or `"poor_quality"`.
4. **Runtime Model Weights:** Live InsightFace inference requires installing the optional `face-recognition` extra (`uv sync --extra face-recognition`) and downloading the configured `INSIGHTFACE_MODEL` (`buffalo_l`) weights; if absent, recognition returns `503 Service Unavailable` cleanly.
