# Masthishq AI Environmental Awareness

## 1. Overview

The **Environmental Awareness** module (`backend/app/services/object_detector_service.py`, `backend/app/services/awareness_service.py`) uses OpenCV and YOLO to detect everyday objects in a transient camera frame and pair them with caregiver-approved personal memories.

- **Supported Everyday Classes:** `cup`, `chair`, `table`, `book`, `television`, `remote_control`, `photograph`, `door`, `bag`, and `medicine_packaging`.
- **Transient Processing:** Frames submitted to `POST /api/v1/patients/{patient_id}/awareness/analyze` are decoded in memory (`cv2.imdecode`), analyzed asynchronously (`asyncio.to_thread`), and immediately discarded (`frame_retained: false`). Optional crops (`include_crops=true`) are returned only as transient base64 thumbnails and are never saved to disk or PostgreSQL.

---

## 2. Safety & Privacy Guardrails

1. **Opt-In Consent:** Requires active `object_recognition` consent (`ConsentRecord`) for the patient. Revoking consent immediately blocks frame analysis (`403 Forbidden`).
2. **No Speculative Ownership or History:** Object detection alone never guesses who owns an object, who appears in a photograph, or personal history—only caregiver-verified memories retrieved via `MemoryRetrievalService` (`include_unverified=False`) are surfaced with `source_memory_ids`.
3. **Medication Packaging Guardrail:** When `medicine_packaging` is detected, Masthishq never identifies the medication, never retrieves speculative memories, and never provides dosage or medical instructions (`is_safety_notice: true`).
4. **Graceful Degradation:**
   - If the browser camera permission is denied or unavailable, the frontend surfaces a clear notice and offers single-photo upload.
   - If `ultralytics` or the YOLO weights file (`YOLO_MODEL_PATH`) are unavailable on the backend, the API returns `200 OK` with `model_available: false` and `degraded: true` rather than failing.
