# Masthishq

Masthishq is an assistive memory companion for people living with dementia and
their caregivers. It brings together personal memories, familiar people,
caregiver-approved voice messages, everyday routines, and grounded conversation.
It is **not** a medical diagnostic, treatment, or clinical decision-support system.

## Architecture

Masthishq is a modular monolith with a separate single-page web client:

```text
Browser (React / TypeScript)
    │ REST / JSON: /api/v1
    ▼
FastAPI backend
    ├── PostgreSQL: users, patients, memories, consent, audit, routines
    ├── Qdrant: patient-scoped memory and face vectors
    ├── Local filesystem storage: photographs and audio
    └── Optional providers: Groq, Google sign-in, local/optional vision models
```

In the Docker setup, Nginx serves the frontend on port `3000` and proxies
`/api/` to FastAPI on port `8000`. The Vite development server instead calls
FastAPI directly. Database access, authorization, consent checks, and feature
logic stay in the backend.

### Repository structure

```text
.
├── backend/
│   ├── app/
│   │   ├── api/v1/           # Versioned routes and request dependencies
│   │   ├── core/             # Settings, security, cookies, errors, logging
│   │   ├── models/           # SQLAlchemy domain models
│   │   ├── repositories/     # Database and object-storage adapters
│   │   ├── schemas/          # Pydantic API contracts
│   │   ├── services/         # Auth, memory, vision, companion, voice, orchestration
│   │   └── main.py           # FastAPI app factory and lifecycle
│   ├── alembic/              # Database migrations
│   ├── tests/                # Backend unit and API integration tests
│   ├── pyproject.toml        # Python dependencies and Ruff/Pytest config
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── components/       # Shared interface components
│   │   ├── config/            # Vite environment configuration
│   │   ├── context/           # Authentication and active-patient state
│   │   ├── pages/             # Patient and caregiver screens
│   │   ├── services/          # Typed API clients
│   │   ├── types/             # Shared frontend API types
│   │   └── App.tsx            # Application routes and navigation
│   ├── tests/                 # Frontend component and API-client tests
│   ├── package.json           # Frontend scripts and dependencies
│   └── Dockerfile
├── deploy/                    # Caddy reverse-proxy configuration
├── docs/                      # Architecture, API, privacy, features, deployment
├── docker-compose.yml         # Local full-stack services
├── docker-compose.prod.yml    # Caddy/HTTPS deployment stack
└── .env.example               # Docker Compose environment template
```

### Main request flow

1. A page calls a typed function under `frontend/src/services/`.
2. `apiClient.ts` sends the request to `/api/v1`, handles auth tokens, timeouts,
   and the backend error envelope.
3. FastAPI routes validate requests with Pydantic schemas and delegate to
   services. Services apply access and consent rules before using repositories
   or external providers.
4. PostgreSQL stores structured records; Qdrant stores vectors; uploaded media
   uses the configured storage adapter.

## Requirements

### Recommended: Docker Compose

- Docker Desktop (or Docker Engine) with the Compose v2 plugin
- Ports `3000`, `5432`, `6333`, and `8000` available

### Running the development servers directly

- Python **3.12 or newer**
- [`uv`](https://docs.astral.sh/uv/)
- Node.js **20 or newer** and npm
- PostgreSQL 16 and Qdrant 1.12, locally or through Docker Compose

Google OAuth and a Groq API key are optional. Without those credentials,
password authentication and the available local/fallback flows can still be
used. Some face-recognition and object-detection capabilities require the
optional `vision` dependencies and model files. The current storage adapter is
local filesystem storage; S3-compatible storage is not wired into the app.

## Quick start: run the whole stack

From the repository root:

```bash
cp .env.example .env
docker compose up --build
```

Open:

- Web app: <http://localhost:3000>
- API health: <http://localhost:8000/api/v1/health>
- API documentation: <http://localhost:8000/docs>

The backend container applies Alembic migrations and seeds reference memory
categories on startup. PostgreSQL, Qdrant, and uploaded files are stored in
Docker volumes. Stop the services with `Ctrl+C`, or run `docker compose down`.
The values in `.env.example` are for local development only; replace them
before any non-local deployment.

## Run frontend and backend in development mode

This mode runs Vite and FastAPI on the host while Docker supplies PostgreSQL and
Qdrant.

1. Start the supporting services from the repository root:

   ```bash
   cp .env.example .env
   docker compose up -d db qdrant
   ```

2. In terminal 1, configure and start the backend:

   ```bash
   cd backend
   cp .env.example .env
   uv sync --extra dev
   uv run alembic upgrade head
   uv run python -m app.repositories.init_db
   uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
   ```

   Face recognition in this host-based setup needs the optional model runtime:
   use `uv sync --extra dev --extra face-recognition` instead of the basic sync.
   The first recognition request downloads the model. Docker Compose installs the
   runtime and keeps that model in its `mastishq_face_models` volume.

3. In terminal 2, install and start the frontend:

   ```bash
   cd frontend
   cp .env.example .env
   npm ci
   npm run dev
   ```

4. Open <http://localhost:5173>. `frontend/.env.example` points the browser to
   the host API at `http://localhost:8000`; the backend CORS defaults include
   the Vite origins.

To use SQLite for a backend-only local run, set
`DATABASE_URL=sqlite+pysqlite:///./mastishq_local.db` in `backend/.env` and
leave `AUTO_INIT_DB` unset or set it to `true`. Qdrant-dependent functions
still need a reachable Qdrant service.

## Tests and checks

```bash
# Backend
cd backend
uv run --extra dev pytest
uv run --extra dev ruff check app tests

# Frontend
cd ../frontend
npm test
npm run build

# Compose configuration (from repository root)
cd ..
docker compose config --quiet
```

## Configuration and documentation

- Root `.env.example` is for the Docker Compose stack (service DNS names such
  as `db` and `qdrant`).
- `backend/.env.example` is for running FastAPI directly on the host
  (`localhost` service addresses).
- `frontend/.env.example` is for Vite development.
- Do not commit `.env` files or real credentials.
- Feature and API details are in [`docs/`](docs/); macOS-specific commands and
  troubleshooting are in [`docs/local-setup-macos.md`](docs/local-setup-macos.md).
