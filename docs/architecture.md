# Masthishq System Architecture

## 1. Purpose and Product Boundaries

**Masthishq** is an assistive cognitive memory companion designed for individuals living with Alzheimer's disease and dementia, alongside their authorized family caregivers.

- **Assistive Scope:** Supports personal memory recall, daily orientation, familiar face/object recognition cues, routine reminders, and caregiver-curated voice/photo memories.
- **Non-Medical Boundary:** Masthishq is **not** a medical diagnostic, clinical decision-support, or treatment system. Prompts, UI copy, and API responses must never offer medical diagnoses or alter prescribed care.

---

## 2. Architectural Style: Modular Monolith

Phase 0 adopts a **Modular Monolith** rather than microservices:

- **Single deployable FastAPI backend** organized into strict internal boundaries (`api/`, `schemas/`, `services/`, `repositories/`, `models/`, `core/`).
- **Separate React + Vite + TypeScript SPA frontend** communicating strictly over documented REST contracts (`/api/v1/...`).
- **Clear extraction seams:** Each domain capability (Memory Lane, Caregiver Network, Daily Companion, RAG Conversation, Environmental Vision, Voice Messages) sits behind explicit service and repository interfaces so compute-heavy vision/audio workers can later be extracted if scale requires without rewriting API contracts.

```mermaid
flowchart LR
    UI["React + Vite + Tailwind SPA<br/>(Patient & Caregiver Modes)"] -->|REST / JSON over HTTPS| API["FastAPI Modular Monolith<br/>/api/v1"]

    subgraph Backend["Backend Layers"]
        API --> Schemas["Pydantic Schemas<br/>(Validation & Contracts)"]
        Schemas --> Services["Domain & AI Orchestration Services"]
        Services --> Repos["Repositories & Storage Adapters"]
    end

    Repos --> PG[("PostgreSQL<br/>Structured Data & Audit")]
    Repos --> Qdrant[("Qdrant<br/>Semantic Vector Store")]
    Repos --> Obj["Object Storage<br/>(Local / S3 Abstraction)"]

    Services --> Groq["Groq LLM API<br/>(Optional / Graceful Fallback)"]
    Services --> Vision["OpenCV + InsightFace + YOLO<br/>(Local / Worker Vision Pipeline)"]
    Services --> Speech["STT / TTS Adapters"]
```

---

## 3. Core Layer Responsibilities

| Layer | Location | Responsibility |
| :--- | :--- | :--- |
| **API / Transport** | `backend/app/api/` | HTTP routing, dependency injection, auth/consent enforcement, response serialization. Zero SQL or ML code. |
| **Schemas** | `backend/app/schemas/` | Strict Pydantic v2 input/output contracts, pagination envelopes, error structures. |
| **Services** | `backend/app/services/` | Business rules, caregiver-access approvals, patient-consented memory sharing, AI orchestration, retrieval-grounded prompts, fallback handling. |
| **Repositories** | `backend/app/repositories/` | Patient-scoped PostgreSQL queries, Qdrant vector search filters, and object storage signed-URL / stream adapters. |
| **Models** | `backend/app/models/` | SQLAlchemy ORM definitions and Alembic migration metadata. |
| **Core** | `backend/app/core/` | Environment settings (`pydantic-settings`), structured JSON/console logging, correlation IDs, exception handlers. |

---

## 4. AI Services & Traceability Design

All AI capabilities are isolated behind service interfaces in `backend/app/services/`:

1. **Retrieval-Grounded Generation (Memory Conversation & Storytelling):**
   - Queries Qdrant filtered by `patient_id` and `approval_status == "approved"` + active `consent_scope`.
   - Passes retrieved memory snippets with immutable `memory_id` citations to Groq LLM.
   - Responses store `source_memory_ids` and retrieval scores so every generated statement can be traced back to shared family records.
2. **Environmental Awareness (Camera-Based Recognition):**
   - **OpenCV** handles frame decoding, resizing, and privacy-safe temporary buffer processing (raw frames are never persisted unless explicitly saved as a memory).
   - **YOLO** detects everyday objects; **InsightFace** computes face embeddings matched strictly against consented, patient-scoped known-person embeddings.
   - Matched entity IDs retrieve personal memories and optional **TTS** spoken descriptions.
3. **Graceful Degradation:**
   - Every external AI call (Groq API, hosted STT/TTS) has timeouts, circuit-breaker/fallback paths, and configuration checks.
   - When `GROQ_API_KEY` is unset or the upstream API is unavailable, Masthishq falls back to deterministic retrieval-based memory cards, pre-recorded caregiver captions, and direct voice message playback without crashing the application.

---

## 5. Frontend Design Principles

- **Dual-Mode Clarity:** Dedicated **Patient Mode** (large touch targets, low cognitive load, calm navy/violet palette, high contrast) and **Caregiver Mode** (memory curation, consent controls, routine scheduling, activity history).
- **Independent Runtime:** The Vite frontend starts independently of the backend and surfaces backend connectivity via `/api/v1/health` without blocking UI rendering.


---

## 6. Phase 09 — Unified AI Orchestration (Central Integration Layer)

### Overview

Phase 09 adds a central orchestration tier that all Masthishq AI features route through. Every feature invocation now follows a uniform sequence of cross-cutting checks before delegation to the feature-specific service.

```
Feature call
    │
    ▼
AIOrchestrator.authorize(FeatureRequest)
    │
    ├─ 1. AuthorizationService.resolve_patient_access()
    │      – Verifies the caller is an enrolled caregiver for this patient.
    │      – Raises 403/404 if not.
    │
    ├─ 2. Consent gate (FEATURE_CONSENT_REQUIREMENTS map)
    │      – Checks every required ConsentScope for the requested feature.
    │      – Raises 403 listing missing scopes if any are absent.
    │
    ├─ 3. AuditService.record()
    │      – Logs the authorized invocation with request_id, feature, source.
    │
    └─ Returns OrchestratorContext
           – patient_ctx, consents_granted, consents_missing, request_id
```

### Key files

| File | Purpose |
| :--- | :--- |
| `backend/app/services/orchestrator.py` | `AIOrchestrator` class, `FeatureId` enum, `FEATURE_CONSENT_REQUIREMENTS` map |
| `backend/app/services/grounding_validator.py` | `GroundingValidator` — shared grounding + hallucination guard used by all AI features |
| `backend/app/schemas/orchestrator.py` | Pydantic schemas: `FeatureAvailabilityResponse`, `WorkflowInvokeRequest`, `WorkflowInvokeResponse` |
| `backend/app/api/v1/endpoints/orchestrator.py` | `GET /patients/{id}/orchestrator/status`, `POST /patients/{id}/orchestrator/invoke` |
| `frontend/src/services/orchestrator.ts` | Frontend client for both orchestrator endpoints |
| `frontend/src/pages/PatientHomePage.tsx` | Unified patient-facing dashboard; fetches feature availability on mount |
| `backend/tests/test_orchestrator_integration.py` | Integration tests covering all 8 feature consent gates + GroundingValidator unit tests |

### Consent requirements per feature

| Feature | Required ConsentScope values |
| :--- | :--- |
| Memory Lane | `memory_storage` |
| Face Recognition | `face_recognition`, `caregiver_sharing` |
| Environmental Awareness | `object_recognition` |
| Daily Companion | `memory_storage` |
| Memory Conversation | `memory_storage`, `ai_storytelling` |
| Caregiver Contribution | `memory_storage`, `caregiver_sharing` |
| Familiar Voice | `voice_playback`, `caregiver_sharing` |
| Memory Narration | `memory_storage`, `ai_storytelling` |

### GroundingValidator rules

Applied to every AI-generated personal-memory response before it is returned to the caller:

1. **Insufficient-evidence acknowledgement** — always valid (the model correctly admitted lack of evidence).
2. **Empty source list** — grounding failure unless rule 1 applies.
3. **Hallucination signals** — phrases such as *"I believe"*, *"probably"*, *"I think"* → rejected.
4. **Medical content signals** — phrases such as *"diagnosis"*, *"prescri"*, *"treatment plan"* → rejected.
5. **Source memory IDs** — at least one shared memory ID must accompany a factual response.

The validator is stateless and re-usable across all features. It does not query the database.

### End-to-end workflows

| Workflow | Orchestrator gate | Feature service |
| :--- | :--- | :--- |
| Known person | `face_recognition` + `caregiver_sharing` consent | `PeopleRecognitionService` |
| Unknown person | `face_recognition` consent absent → 403 | Caller shows "I don't recognise this person" |
| Environmental awareness | `object_recognition` consent | `AwarenessService` (YOLO + memory retrieval) |
| Memory conversation | `memory_storage` + `ai_storytelling` consent | `ConversationService` (Qdrant RAG → Groq) |
| Memory Lane / Narration | `memory_storage` consent | `MemoryLaneService` / `NarrationService` |
| Daily Companion | `memory_storage` consent | `CompanionService` |
| Caregiver Contribution | `memory_storage` + `caregiver_sharing` consent | `ContributionService` |
| Familiar Voice | `voice_playback` + `caregiver_sharing` consent | `VoiceMessageService` |

### Patient Home Dashboard

`PatientHomePage` (`frontend/src/pages/PatientHomePage.tsx`) fetches `GET /orchestrator/status` on mount and renders a grid of feature tiles.

- **Green / active** — all required consents granted; tile navigates to the feature route.
- **Locked / grey** — one or more required consents absent; tile shows a "Needs consent" badge and directs the caregiver to the Permissions page.
- Accessible: large touch targets (`rounded-3xl`, min 48 px), high-contrast navy/violet palette, calm descriptive labels.
