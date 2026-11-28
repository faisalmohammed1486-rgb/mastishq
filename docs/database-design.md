# Masthishq Database & Storage Design

## 1. Storage Architecture Overview

Masthishq separates data across three specialized storage layers, all keyed by `patient_id` for strict tenant/patient isolation:

1. **PostgreSQL (System of Record):** Structured relational state, caregiver memberships, explicit consent grants, private drafts and shared memories, routines, medication reminders, conversation citations, and immutable audit logs.
2. **Qdrant (Semantic Vector Store):** Dense embeddings for shared memories, consented person profiles, and object associations—used exclusively for semantic retrieval, always cross-checked against PostgreSQL authorization state.
3. **Object Storage Abstraction (`local` / S3-compatible):** Encrypted-at-rest storage for family photographs and familiar voice recordings, referenced in PostgreSQL by opaque object keys (never public unauthenticated URLs).

---

## 2. PostgreSQL Entity-Relationship Model (Planned Phase 1–3)

```mermaid
erDiagram
    USERS ||--o{ CAREGIVER_MEMBERSHIPS : has
    PATIENTS ||--o{ CAREGIVER_MEMBERSHIPS : includes
    PATIENTS ||--o{ CONSENT_GRANTS : governs
    PATIENTS ||--o{ KNOWN_PEOPLE : recognizes
    PATIENTS ||--o{ MEMORIES : owns
    MEMORIES ||--o{ MEMORY_MEDIA : attaches
    PATIENTS ||--o{ VOICE_MESSAGES : receives
    PATIENTS ||--o{ ROUTINES : follows
    ROUTINES ||--o{ REMINDER_EVENTS : triggers
    PATIENTS ||--o{ CONVERSATION_TURNS : logs
    PATIENTS ||--o{ AUDIT_LOGS : tracks
```

### Core Tables

1. **`users`**
   - `id` (UUID PK), `email` (unique), `password_hash`, `full_name`, `is_active`, `created_at`, `updated_at`.
2. **`patients`**
   - `id` (UUID PK), `display_name`, `preferred_name`, `birth_year`, `language_preference`, `created_by_user_id` (FK), `created_at`, `updated_at`.
3. **`caregiver_memberships`**
   - `id` (UUID PK), `patient_id` (FK -> `patients.id`), `user_id` (FK -> `users.id`), `role` (`primary_caregiver | contributor | viewer`), `relationship_label` (e.g., `"Daughter"`), `status` (`pending | active | revoked`), `invited_by`, `created_at`.
   - Unique constraint on `(patient_id, user_id)`.
4. **`consent_grants`**
   - `id` (UUID PK), `patient_id` (FK), `scope` (`memory_storage | voice_playback | face_recognition | object_recognition | ai_storytelling`), `granted` (bool), `granted_by_user_id` (FK), `granted_at`, `revoked_at`, `notes`.
5. **`known_people`**
   - `id` (UUID PK), `patient_id` (FK), `name`, `relationship_to_patient`, `biography_note`, `face_embedding_ref` (nullable Qdrant point ID, populated only when `face_recognition` consent is active).
6. **`memories`**
   - `id` (UUID PK), `patient_id` (FK), `submitted_by_user_id` (FK), `title`, `story_text`, `event_date`, `workflow_stage` (`draft | approved` for new writes; legacy values may remain), `consent_status`, `qdrant_point_id` (UUID nullable), `created_at`, `updated_at`.
7. **`memory_media`**
   - `id` (UUID PK), `patient_id` (FK), `memory_id` (FK), `media_type` (`photo | audio`), `storage_key`, `mime_type`, `byte_size`, `checksum_sha256`, `created_at`.
8. **`voice_messages`**
   - `id` (UUID PK), `patient_id` (FK), `sender_user_id` (FK), `title`, `transcript`, `storage_key`, `duration_seconds`, `approval_status`, `created_at`.
9. **`routines` & `reminder_events`**
   - `routines`: `id`, `patient_id`, `category` (`daily_routine | medication_reminder`), `title`, `caregiver_instructions`, `schedule_cron_or_time`, `is_active`, `created_by_user_id`.
   - `reminder_events`: `id`, `patient_id`, `routine_id`, `scheduled_for`, `status` (`pending | acknowledged | missed | snoozed`), `acknowledged_at`.
10. **`conversation_turns`**
    - `id` (UUID PK), `patient_id` (FK), `prompt_text`, `response_text`, `retrieved_memory_ids` (JSONB array of `{memory_id, score}`), `model_name`, `degraded_fallback` (bool), `created_at`.
11. **`audit_logs`**
    - `id` (UUID PK), `patient_id` (FK), `actor_user_id` (FK nullable), `action`, `resource_type`, `resource_id`, `metadata` (JSONB), `created_at`.

---

## 3. Qdrant Vector Design (Phase 2 & 4)

- **Collection Strategy:**
  - `mastishq_memories`: Dense text embeddings (e.g., 384-dim for `BAAI/bge-small-en-v1.5`) of shared memory titles, stories, and people tags.
  - `mastishq_faces` (Phase 4, consent-gated): InsightFace 512-dim embeddings for consented `known_people`.
- **Mandatory Payload Fields & Isolation:**
  - Every Qdrant point **must** include `patient_id` (indexed keyword), `memory_id`, `workflow_stage`, and `consent_status`.
  - Every similarity search **must** pass an explicit Qdrant `Filter` matching `patient_id == current_patient_id`; the PostgreSQL check enforces shared status and consent.
  - Results returned from Qdrant are re-verified against PostgreSQL before surfacing to the patient.

---

## 4. Object Storage Abstraction

A repository protocol (`ObjectStoragePort`) abstracts file storage:

- **Development (`STORAGE_BACKEND=local`):** Stores files under `LOCAL_STORAGE_PATH` partitioned by `patients/{patient_id}/{category}/{uuid}` with path-traversal protection.
- **Production (`STORAGE_BACKEND=s3`):** Uses S3-compatible buckets with server-side encryption and short-lived pre-signed or backend-authorized streaming endpoints.
