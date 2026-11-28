# Known Limitations — Phase 10

> Generated: 2026-11-27  
> Project: Masthishq — Cognitive Memory Companion

This document is an honest record of features that are architecturally complete but have known operational constraints, and of features that require external dependencies not available in the development environment.

---

## 1. External AI Model Downloads

### InsightFace (Face Recognition)

- **What**: The `buffalo_l` model package (~300 MB) must be downloaded from the InsightFace model repository at runtime.
- **Impact**: The first face-recognition request can take several minutes while the model downloads. An internet connection is required for this first use.
- **Mitigation**: Docker Compose installs the optional face-recognition dependencies and persists the model cache in the `mastishq_face_models` volume. For host-based development, install them with `uv sync --extra dev --extra face-recognition`.

### YOLOv8n (Object Detection)

- **What**: The `yolov8n.pt` model weights (~6 MB) are automatically downloaded by Ultralytics on first use.
- **Impact**: First object-detection request is slow. Subsequent requests use the cached model.
- **Mitigation**: Pre-download with `python -c "from ultralytics import YOLO; YOLO('yolov8n.pt')"` before serving traffic.

### SentenceTransformers (Semantic Search)

- **What**: The `all-MiniLM-L6-v2` model (~90 MB) is downloaded from Hugging Face on first import.
- **Impact**: Application startup is slow on first run.
- **Mitigation**: Pre-download or mount a model cache volume in Docker.

---

## 2. External Service Dependencies

### Groq API

- **What**: Groq-backed speech-to-text and optional language-model responses require a valid API key.
- **Impact**: Features that need Groq are unavailable without a key; grounded conversation and
  narration have deterministic fallback behavior. Browser text-to-speech does not require Groq.
- **Configuration**: Set `GROQ_API_KEY` in `.env`.
- **Alternative**: Provider integrations are isolated behind service interfaces.

### Qdrant Vector Database

- **What**: Semantic memory search requires a running Qdrant instance.
- **Impact**: Memory retrieval and AI conversation do not function without Qdrant.
- **Test mode**: Tests use an in-process `qdrant-client` with `:memory:` location — no server needed.
- **Production**: Run Qdrant as a Docker container or use Qdrant Cloud.

### PostgreSQL

- **What**: Production requires a PostgreSQL 15+ database.
- **Impact**: SQLite is used in tests only; it does not support all PostgreSQL features.
- **Configuration**: Set `DATABASE_URL=postgresql+psycopg://user:pass@host/db` in `.env`.

---

## 3. Security Limitations

### No Distributed or General API Rate Limiting

- **What**: Authentication endpoints have an in-process rate limiter, but general API routes are not
  rate-limited and the authentication counters are not shared across workers or replicas.
- **Impact**: Deployments with multiple workers or replicas need an edge/shared limiter to enforce
  consistent limits, especially for expensive model inference routes.
- **Mitigation**: Configure rate limiting at the reverse proxy or use a shared rate-limit backend.

### No Brute-Force Lockout

- **What**: Unlimited failed login attempts are allowed without account lockout.
- **Impact**: Weak passwords are vulnerable to online brute-force attacks.
- **Planned fix**: Track failed attempts in the database and lock accounts after N failures.

### No Multi-Factor Authentication

- **What**: Caregiver accounts are protected by password only.
- **Impact**: A compromised caregiver password grants full access to patient data.
- **Planned fix**: Add TOTP or email-code MFA for caregiver accounts.

---

## 4. AI Accuracy Limitations

### Face Recognition

- Accuracy figures (FAR, FRR, EER) have not been measured with real-world data.
- Performance degrades in poor lighting, at extreme angles, with sunglasses, or with significant age differences between enrolment and recognition photos.
- The system uses a conservative ambiguity margin (0.06) to avoid false positives, which increases false rejections.

### Object Detection

- YOLOv8n is optimized for speed, not accuracy. It may miss small or partially occluded objects.
- The model has not been evaluated on dementia-care-specific environments (bedrooms, hospital rooms, medication trays).

### LLM Grounding

- The system cannot guarantee that the LLM will never generate a hallucinated statement. The grounding instructions reduce this risk but do not eliminate it.
- LLM responses have not been clinically evaluated for appropriateness with dementia patients.

---

## 5. Operational Limitations

### Local File Storage

- Voice messages and photos are stored on the local filesystem (`storage/` by default).
- **Impact**: Not suitable for multi-server deployments or cloud hosting without a shared volume.
- **Planned fix**: Replace `LocalObjectStorage` with an S3-compatible adapter.

### SQLite (Development and Tests)

- Alembic migrations use `batch_alter_table` for SQLite compatibility in tests.
- Some PostgreSQL-specific features (e.g., `JSONB` indexing) are not tested.

### No Real-Time Notifications

- Caregiver notifications for missed reminders and pending contributions are stored in the database only.
- **Impact**: Caregivers must actively poll the dashboard; push notifications are not implemented.
- **Planned fix**: Add WebSocket or push-notification delivery in a future phase.

### Camera and Microphone

- The frontend camera and microphone access requires a secure context (HTTPS or localhost).
- **Impact**: The recognition and voice-recording features do not function over plain HTTP in production.
- **Fix**: Serve the frontend over HTTPS with a valid TLS certificate.

---

## 6. Scope Exclusions

The following were explicitly out of scope for Phases 00–10 and are not limitations of the existing implementation:

| Feature | Status |
|---------|--------|
| Voice cloning or synthetic imitation | Out of scope by design — only genuine recordings allowed |
| Autonomous caregiver action without human review | Out of scope — all AI outputs require caregiver oversight |
| Clinical diagnosis or medical advice | Out of scope — the system provides memory support only |
| Real-time video streaming | Out of scope — frame-by-frame analysis only |
| Mobile native application | Out of scope — web application only |
