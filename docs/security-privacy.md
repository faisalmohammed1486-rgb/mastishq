# Masthishq Security and Privacy Design

## 1. Guiding Principles

Because Masthishq supports vulnerable individuals living with cognitive impairment, privacy, consent, safety, and accuracy are foundational invariants—not afterthoughts.

1. **Non-Diagnostic Guardrail:** Masthishq never provides clinical diagnoses, symptom assessments, or dosage changes. Medication reminders strictly echo caregiver-entered instructions.
2. **Patient-Level Data Isolation:** Every domain record, vector point, and media object belongs to a single `patient_id`. Cross-patient access is structurally forbidden.
3. **Explicit Consent Before AI Processing:** Sensitive capabilities (face recognition, object-linked memory cues, AI storytelling, voice playback) require an active, auditable consent grant.
4. **Caregiver Approval Gate:** Family contributor submissions enter a `pending` state and are never surfaced to the patient or indexed into patient RAG until approved by a `primary_caregiver`.
5. **AI Traceability & Grounding:** Every generated answer or story cites the exact `memory_id` records retrieved. Unverified claims or fabricated memories are prohibited.

---

## 2. Authentication & Authorization Model

### Roles (Per Patient Scope)
- **`primary_caregiver`**: Full control over patient profile, caregiver invitations/revocations, consent toggles, memory approvals, and routine/medication configuration.
- **`contributor`**: Authorized family member or friend who can submit memories and voice messages into the approval queue.
- **`viewer`**: Read-only family access to approved timeline content (no edits, no consent changes).
- **`patient_session`**: Dedicated, simplified patient-mode session (PIN/paired-device token) restricted to viewing approved memories, daily reminders, voice playback, and asking memory questions. Cannot alter routines, consents, or caregiver memberships.

### Enforcement Rules
- **Repository-Level Tenant Guard:** Repository methods require `patient_id` as an explicit parameter and filter all SQL `WHERE` clauses and Qdrant payload filters by `patient_id`.
- **Consent Middleware / Policy Check:** Before invoking InsightFace, YOLO memory lookup, or Groq storytelling, the service layer checks `ConsentRepository.is_granted(patient_id, scope)`.
- **Revocation Semantics:** Revoking `face_recognition` consent immediately disables face matching and schedules deletion of `mastishq_faces` vectors for that `patient_id`.

---

## 3. Data Protection & Secret Management

- **Zero Hardcoded Secrets:** API keys (`GROQ_API_KEY`, `JWT_SECRET_KEY`, storage credentials) are loaded exclusively from environment variables via Pydantic `BaseSettings`. `.env` files are excluded via `.gitignore`.
- **Media Privacy:**
  - Uploaded photos and voice messages are stored outside the web root under randomized object keys.
  - Camera frames processed by OpenCV/YOLO/InsightFace in Phase 4 are analyzed in memory and discarded immediately unless explicitly saved by a caregiver.
- **Structured Logging Redaction:** Logs record `request_id`, `method`, `path`, `status_code`, and `duration_ms`. Sensitive payloads (tokens, API keys, raw transcripts, personal photos) must never be written to application logs.

---

## 4. AI Traceability & Graceful Degradation

### Traceability
Each RAG conversation response persists:
- `retrieved_memory_ids` with similarity scores
- `prompt_template_version` and `model_name`
- `degraded_fallback` boolean flag

Caregivers can inspect why the assistant gave a specific answer in the activity history.

### Graceful Degradation Matrix
| Failure Condition | System Behavior |
| :--- | :--- |
| `GROQ_API_KEY` missing or rate-limited | Returns curated retrieved memory cards and caregiver-written captions directly; sets `degraded_fallback = true`. |
| Qdrant unavailable | Falls back to PostgreSQL keyword/chronological retrieval for patient-approved memories. |
| STT / TTS provider unavailable | Falls back to text interaction and direct pre-recorded voice message playback. |
| Vision models unavailable | Disables live camera recognition cleanly with clear caregiver notice; manual Memory Lane remains operational. |
