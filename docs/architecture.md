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
| **Services** | `backend/app/services/` | Business rules, caregiver approval workflows, AI orchestration, retrieval-grounded prompt assembly, fallback handling. |
| **Repositories** | `backend/app/repositories/` | Patient-scoped PostgreSQL queries, Qdrant vector search filters, and object storage signed-URL / stream adapters. |
| **Models** | `backend/app/models/` | SQLAlchemy ORM definitions and Alembic migration metadata. |
| **Core** | `backend/app/core/` | Environment settings (`pydantic-settings`), structured JSON/console logging, correlation IDs, exception handlers. |

---

## 4. AI Services & Traceability Design

All AI capabilities are isolated behind service interfaces in `backend/app/services/`:

1. **Retrieval-Grounded Generation (Memory Conversation & Storytelling):**
   - Queries Qdrant filtered by `patient_id` and `approval_status == "approved"` + active `consent_scope`.
   - Passes retrieved memory snippets with immutable `memory_id` citations to Groq LLM.
   - Responses store `source_memory_ids` and retrieval scores so every generated statement can be traced back to caregiver-approved records.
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
