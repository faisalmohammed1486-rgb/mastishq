# Masthishq Phased Implementation Roadmap

Each phase ends with working, tested vertical slices and updated documentation. **Do not advance phases until exit criteria are verified.**

---

## Phase 0 — Greenfield Architecture & Initialization *(Current)*

- **Scope:** Repository structure, modular monolith backend starter, React/Vite/TypeScript/Tailwind landing page, environment templates, health-check endpoints, architecture/API/database/security docs, and macOS setup instructions.
- **Exit Criteria:**
  - Backend starts independently and passes `pytest` health tests.
  - Frontend builds cleanly (`tsc -b && vite build`) and starts independently.
  - Documentation covers architecture, API, DB, security, roadmap, and macOS setup.

---

## Phase 1 — Identity, Patient Isolation & Caregiver Network

- **Backend Additions:** PostgreSQL connection via `psycopg`, SQLAlchemy models (`User`, `Patient`, `CaregiverMembership`, `ConsentGrant`, `AuditLog`), initial Alembic migration, JWT auth + role/consent dependencies.
- **Features:**
  - Caregiver registration/login and patient profile creation.
  - Family contributor invitations, role assignment, and revocation.
  - Explicit consent toggles (`memory_storage`, `voice_playback`, `face_recognition`, `object_recognition`, `ai_storytelling`).
  - Immutable caregiver activity history.
- **Exit Criteria:** Cross-patient access tests fail closed (`403`/`404`); consent revocation immediately blocks gated endpoints.

---

## Phase 2 — Memory Lane & Familiar Voice Messages

- **Backend Additions:** `Memory`, `MemoryMedia`, `KnownPerson`, `VoiceMessage` models, object storage adapter (`local` + `s3` protocol), Qdrant vector indexing for patient-shared memories, and consent-aware caregiver sharing.
- **Features:**
  - Caregiver memory sharing (photos + life-story notes), with private drafts and no memory/photo approval queue.
  - Patient-facing **Memory Lane** chronological timeline with large-type storytelling cards.
  - **Familiar Voice Messages** upload, secure streaming, and single-tap patient playback.
- **Exit Criteria:** Pending memories never appear in Patient Mode or vector search; media streams enforce patient authorization.

---

## Phase 3 — Daily Life Companion & Memory Conversation (RAG)

- **Backend Additions:** `Routine`, `ReminderEvent`, `ConversationTurn` models, Groq LLM integration with citation grounding, deterministic fallback when Groq is unavailable, STT/TTS adapter layer.
- **Features:**
  - Daily routines and caregiver-entered medication reminders with acknowledgement & caregiver alerts.
  - **Memory Conversation** with natural-language Q&A grounded strictly in patient-shared memories and traceable `source_memory_ids`.
  - Optional voice input/output.
- **Exit Criteria:** AI responses cite verified `memory_id`s; removing `GROQ_API_KEY` triggers clean retrieval-only fallback without `500` errors.

---

## Phase 4 — AI Environmental Awareness (Vision Pipeline)

- **Backend Additions:** OpenCV frame preprocessing, YOLO object detection, InsightFace face embedding matching (strictly consent-gated against `known_people`), and spoken description synthesis.
- **Features:**
  - Camera-based familiar person and everyday object identification in Patient Mode.
  - Personal memory cue retrieval ("This is your daughter Meera's teacup from..." / "This is Ananya, your granddaughter") + optional spoken description.
- **Exit Criteria:** Ephemeral frames are not retained; disabling `face_recognition` consent blocks InsightFace matching immediately.

---

## Phase 5 — Hardening, Accessibility Audit & Deployment Readiness

- **Scope:** WCAG AA/AAA accessibility pass for dementia-friendly Patient Mode, load & latency tuning, automated backup/restore verification for PostgreSQL/Qdrant/Object Storage, CI pipeline, and production containerization.
