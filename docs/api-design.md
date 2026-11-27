# Masthishq REST API Design

## 1. Conventions

- **Base URL (Local):** `http://127.0.0.1:8000`
- **API Prefix:** `/api/v1` (URI path versioning)
- **Content Type:** `application/json` (except `multipart/form-data` for media uploads in Phase 2+)
- **Correlation Header:** Every request accepts and returns `X-Request-ID` for end-to-end log tracing.
- **Timestamps:** ISO-8601 UTC (`2026-11-27T09:50:00Z`).
- **Patient Scoping:** All patient-owned resources are explicitly scoped under `/api/v1/patients/{patient_id}/...` and validated against the caller's authorized caregiver/patient relationship and active consent scopes.

---

## 2. Standard Error Envelope

All `4xx` and `5xx` responses conform to a single predictable JSON structure:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Request validation failed.",
    "details": {
      "fields": []
    },
    "request_id": "7d1a5e18-3c6b-4f7e-9c8a-2f8d9c4b1a02"
  }
}
```

| HTTP Status | `error.code` Example | Meaning |
| :--- | :--- | :--- |
| `400` | `app_error` | Business rule violation |
| `401` | `unauthorized` | Missing or invalid bearer token |
| `403` | `consent_required` / `forbidden` | Insufficient role or missing patient consent |
| `404` | `http_404` / `resource_not_found` | Record missing or outside patient isolation boundary |
| `422` | `validation_error` | Pydantic request validation failure |
| `503` | `ai_provider_unavailable` | External AI dependency unavailable (when no fallback applies) |

---

## 3. Phase 0 Endpoints (Implemented)

### `GET /`
Returns root service discovery metadata.

### `GET /api/v1/health` (and `/api/v1/health/live`)
Liveness check that requires no external network or database calls.

**Response `200 OK`:**
```json
{
  "status": "ok",
  "service": "Masthishq",
  "version": "0.1.0",
  "environment": "development",
  "phase": "phase-0",
  "timestamp": "2026-11-27T09:50:00.000000Z"
}
```

### `GET /api/v1/health/ready`
Reports configuration readiness for core and Phase 1+ optional subsystems without crashing when optional AI keys are unset.

**Response `200 OK`:**
```json
{
  "status": "ready",
  "service": "Masthishq",
  "version": "0.1.0",
  "environment": "development",
  "timestamp": "2026-11-27T09:50:00.000000Z",
  "dependencies": {
    "configuration": { "status": "ok", "detail": "Environment configuration loaded and validated." },
    "database": { "status": "configured", "detail": "PostgreSQL connection string configured (activated in Phase 1)." },
    "vector_store": { "status": "configured", "detail": "Qdrant endpoint configured (activated in Phase 2)." },
    "object_storage": { "status": "configured", "detail": "Storage backend 'local' selected." },
    "groq_llm": { "status": "not_configured", "detail": "Groq API key not set; graceful fallback mode active." }
  }
}
```

---

## 4. Planned Endpoints (Phases 1–4)

| Phase | Domain | Planned Endpoints |
| :--- | :--- | :--- |
| **Phase 1** | Auth, Patients & Caregiver Network | `POST /auth/login`, `POST /patients`, `POST /patients/{id}/caregivers/invite`, `PUT /patients/{id}/consents`, `GET /patients/{id}/audit-logs` |
| **Phase 2** | Memory Lane & Voice Messages | `GET/POST /patients/{id}/memories`, `POST /patients/{id}/memories/{m_id}/approve`, `POST /patients/{id}/voice-messages`, `GET /patients/{id}/voice-messages/{v_id}/stream` |
| **Phase 3** | Daily Companion & RAG Conversation | `GET/POST /patients/{id}/routines`, `POST /patients/{id}/reminders/{r_id}/acknowledge`, `POST /patients/{id}/conversations/ask` (returns answer + `citations[]` + `degraded: bool`) |
| **Phase 4** | Environmental Awareness | `POST /patients/{id}/vision/identify` (ephemeral frame analysis returning matched `person_id` / `object_label`, linked `memory_ids`, and optional TTS audio reference) |
