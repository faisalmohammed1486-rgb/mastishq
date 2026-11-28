# Masthishq Data Privacy & Patient Isolation

## 1. Strict Patient-Level Data Isolation

- Every patient-owned record (`memories`, `memory_images`, `family_members`, `consent_records`, `reminders`, `voice_recordings`) carries a non-null `patient_id` foreign key.
- Every protected endpoint resolves access through `AuthorizationService.resolve_patient_access(user, patient_id, requirement)` before reading or mutating any record.
- Qdrant semantic searches always apply an explicit `patient_id` filter and verify `payload["patient_id"] == str(patient_id)` on returned points. Cross-patient memory leakage is prevented at both the query filter and response layers.

---

## 2. Explicit Consent Controls

Consent records (`consent_records`) govern patient-level operations across scopes:
- `memory_storage`: Required to store new memory records.
- `semantic_indexing`: Controls whether memories may be embedded and indexed in Qdrant.
- `media_storage`: Required to upload photographs to `MemoryImage`.
- `caregiver_sharing`, `ai_storytelling`, `voice_playback`: Govern caregiver sharing and upcoming Phase 2–3 features.

### Revocation Behavior
- Updating `PUT /api/v1/patients/{patient_id}/consents/semantic_indexing` to `revoked` immediately invokes `QdrantMemoryStore.sync_patient_memories()` to delete all Qdrant vector points for that patient.
- While revoked, unified memory search automatically sets `degraded_semantic: true` and serves results strictly from PostgreSQL without failing.

---

## 3. Secure File Storage & Audit Logging

- **Object Storage:** `LocalObjectStorage` validates MIME types (`image/jpeg`, `image/png`, `image/webp`), enforces `MAX_UPLOAD_SIZE_BYTES`, prevents directory traversal, and serves images exclusively through authenticated, patient-authorized API endpoints with `X-Content-Type-Options: nosniff`.
- **No Unverified Visual Assumptions:** Photograph uploads never infer identities or event history from image pixels alone; all captions, descriptions, dates, and family tags come explicitly from authorized caregivers.
- **Grounded Narration:** `MemoryNarrationService` enforces `ai_storytelling` consent, rejects memories not shared with the patient, supplies only explicit PostgreSQL facts to Groq, and returns `source_memory_ids` and `supplied_facts` with every response.
- **Audit Logs:** `AuditService` records authentication events, patient creation, caregiver permission changes, consent grants/revocations, memory CRUD/sharing, narration requests, image uploads/links, and denied patient access attempts (`status="denied"`) with actor ID, patient ID, resource ID, and `X-Request-ID`.
