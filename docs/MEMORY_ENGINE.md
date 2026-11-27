# Masthishq Core Memory Engine

## 1. Relational Schema (PostgreSQL + Alembic)

Initial migration: `backend/alembic/versions/20261127_0001_phase1_initial_schema.py`.
Initialization utility: `python -m app.repositories.init_db`.

Implemented entities (all using UUID primary keys, foreign keys, indexes, and UTC timestamps):
- `User`, `RefreshToken`
- `Patient`, `Caregiver`, `CaregiverPatientRelationship`, `FamilyMember`
- `MemoryCategory` (seeded with `family`, `childhood`, `education`, `friends`, `travel`, `achievements`, `daily_life`)
- `Memory`, `MemoryImage`, `memory_family_members`
- `ConsentRecord`, `AuditLog`
- `Reminder`, `VoiceRecording`

---

## 2. Memory Lifecycle & Verification

- **Create (`POST /api/v1/patients/{patient_id}/memories`):**
  - Requires `manage_memories` access and active `memory_storage` consent.
  - Primary caregivers and administrators produce `verified` memories immediately; contributor caregivers submit `pending` memories for verification.
  - Triggers Qdrant upsert when `semantic_indexing` consent is active.
- **Verify / Reject (`POST /api/v1/patients/{patient_id}/memories/{memory_id}/verify`):**
  - Requires `primary` caregiver or administrator; records `verified_by_user_id` and `verified_at` and updates Qdrant (`upsert` or `delete`).
- **Update & Delete (`PATCH` / `DELETE`):**
  - Synchronizes PostgreSQL changes to Qdrant and cleans up stored image files on delete.
- **Image Attachments (`POST` / `GET /api/v1/patients/{patient_id}/memories/{memory_id}/images/...`):**
  - Stored via `LocalObjectStorage` partitioned by `patients/{patient_id}/memories/{memory_id}/`, enforcing MIME allowlist (`JPEG`, `PNG`, `WebP`), size limits, SHA-256 checksums, and patient authorization on download.

---

## 3. Qdrant Vector Synchronization

Implemented in `backend/app/services/qdrant_service.py` (`QdrantMemoryStore`) and `backend/app/services/embedding_service.py` (`EmbeddingProvider`):
- Collection `{QDRANT_COLLECTION_PREFIX}_{QDRANT_MEMORIES_COLLECTION}` with cosine similarity and keyword payload indexes on `patient_id`, `category_slug`, `verification_status`, and `consent_status`.
- Modular `EmbeddingProvider` supports `DeterministicHashEmbeddingProvider` (offline/macOS-safe default) and `OpenAICompatibleEmbeddingProvider` (with automatic fallback).
- Every vector query **must** pass `Filter(must=[FieldCondition(key="patient_id", match=MatchValue(value=str(patient_id))), ...])` plus a defense-in-depth payload check.
- `POST /api/v1/patients/{patient_id}/memories/sync` reconciles PostgreSQL and Qdrant (`sync_status`: `pending | synced | failed | deleted`).

---

## 4. Unified Memory Retrieval

Implemented in `backend/app/services/retrieval_service.py` (`GET /api/v1/patients/{patient_id}/memories/search`):
- Supports `mode` (`hybrid`, `semantic`, `keyword`), `q`, `category`, `person`, `date_from`, `date_to`, and `include_unverified` (forced `false` for `Patient` role).
- Returns `MemorySearchResponse` with `source_id`, combined relevance `score`, `match_reasons`, `degraded_semantic` flag, and full memory metadata.

---

## 5. Phase 02 — Memory Lane Timeline, Photographs & Grounded Narration

- **Chronological Timeline (`GET /api/v1/patients/{patient_id}/timeline`):**
  - Reuses `Memory`, `MemoryRetrievalService`, and `AuthorizationService` via `TimelineService`.
  - Supports `group_by` (`year`, `event`, `chronological`), `order` (`desc`, `asc`), `q`, `category`, `person`, `year`, and `include_unknown_dates`.
  - Supports exact dates (`event_date`), approximate dates (`event_year`, `approximate_date_label`), and `unknown` date precision without guessing missing years.
- **Photographs (`GET/POST /api/v1/patients/{patient_id}/photographs`, `PATCH .../photographs/{id}`, `POST .../photographs/{id}/link`):**
  - Reuses `MemoryImage` and `LocalObjectStorage`. Supports captions, descriptions, `taken_date` / `taken_date_label`, explicit `FamilyMember` tagging, and linking existing photographs to memories.
  - Never infers person identity or event history from image pixels alone.
- **Grounded Narration (`POST /api/v1/patients/{patient_id}/memories/{memory_id}/narrate`):**
  - Enforces `ai_storytelling` consent and `verified` approval status.
  - Extracts strictly verified facts from PostgreSQL and calls Groq (`GROQ_MODEL`) instructing it to use only supplied facts; falls back deterministically (`deterministic-fallback`) if `GROQ_API_KEY` is unset or Groq is unavailable.
