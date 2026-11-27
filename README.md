# Masthishq

**Masthishq** is an AI-powered cognitive memory companion designed to support people living with Alzheimer's disease and dementia—helping them reconnect with familiar people, personal experiences, everyday objects, routines, and family voices.

> **Important Scope Notice:** Masthishq is a supportive, assistive memory companion. It is **not** a medical diagnostic, clinical decision, or treatment system.

---

## Current Status: Phase 0 (Greenfield Architecture & Initialization)

Phase 0 establishes the modular monolith foundation, architectural specifications, API/database/security designs, and independent starter applications for the backend and frontend.

- **Backend:** Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy, Alembic
- **Frontend:** React, Vite, TypeScript, Tailwind CSS
- **Planned Data & AI Stack (Phases 1–5):** PostgreSQL, Qdrant, S3-compatible / local object storage, Groq API, OpenCV, InsightFace, YOLO, semantic embeddings, and STT/TTS.

---

## Project Structure

```text
mastishq/
├── backend/
│   ├── alembic/                 # Database migration environment
│   ├── app/
│   │   ├── api/                 # Versioned REST routers and dependencies
│   │   ├── core/                # Settings, structured logging, error handlers
│   │   ├── models/              # SQLAlchemy ORM base and domain models
│   │   ├── repositories/        # Data-access abstractions
│   │   ├── schemas/             # Pydantic request/response contracts
│   │   ├── services/            # Domain & orchestration services
│   │   └── main.py              # FastAPI application factory
│   ├── tests/                   # Pytest unit and API tests
│   ├── alembic.ini
│   ├── pyproject.toml
│   └── .env.example
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── components/          # Reusable UI components
│   │   ├── config/              # Frontend environment configuration
│   │   ├── pages/               # Landing & mode views
│   │   ├── services/            # Typed API client
│   │   ├── types/               # TypeScript API/domain interfaces
│   │   ├── App.tsx
│   │   ├── index.css
│   │   └── main.tsx
│   ├── index.html
│   ├── package.json
│   ├── tsconfig.json
│   ├── vite.config.ts
│   └── .env.example
├── docs/
│   ├── architecture.md          # System architecture & modular monolith design
│   ├── api-design.md            # REST API contracts & error standards
│   ├── database-design.md       # PostgreSQL, Qdrant & object storage design
│   ├── security-privacy.md      # Patient isolation, consent, & AI traceability
│   ├── roadmap.md               # Phased implementation roadmap (Phases 0–5)
│   └── local-setup-macos.md     # Detailed macOS setup & troubleshooting guide
├── .env.example                 # Root reference environment template
└── .gitignore
```

---

## Quick Start (macOS)

See [docs/local-setup-macos.md](docs/local-setup-macos.md) for the complete macOS setup guide.

### 1. Run Backend (Port 8000)

```bash
cd backend
cp .env.example .env
uv sync --extra dev
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Verify health endpoint:
- `http://127.0.0.1:8000/api/v1/health`
- Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

### 2. Run Frontend (Port 5173)

```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```

Open `http://localhost:5173` in your browser.

### 3. Run Backend Tests

```bash
cd backend
uv run pytest
```

---

## Documentation

- [System Architecture](docs/architecture.md)
- [API Design](docs/api-design.md)
- [Database Design](docs/database-design.md)
- [Security & Privacy Design](docs/security-privacy.md)
- [Phased Implementation Roadmap](docs/roadmap.md)
- [Local Setup on macOS](docs/local-setup-macos.md)
