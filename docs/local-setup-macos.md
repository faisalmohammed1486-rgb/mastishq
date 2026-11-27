# Running Masthishq Locally on macOS

This guide covers running the Phase 0 backend and frontend **independently** on macOS (Apple Silicon and Intel).

---

## 1. Prerequisites

Recommended tooling on macOS:

- **Python 3.12+** (installed via Homebrew, `pyenv`, or `uv`)
- **`uv`** (fast Python package & virtualenv manager): `brew install uv`
- **Node.js 20+ and npm**: `brew install node`

Verify your environment:

```bash
python3 --version
uv --version
node --version
npm --version
```

> **Note for Phase 0:** PostgreSQL, Qdrant, and a `GROQ_API_KEY` are **not required** to start or test the Phase 0 starter. They will be activated starting in Phase 1 and Phase 2.

---

## 2. Backend Setup & Startup (Port 8000)

Open Terminal 1:

```bash
cd /Users/faisal/mastishq/backend
cp .env.example .env
uv sync --extra dev
```

Start the FastAPI server with auto-reload:

```bash
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Verify the backend:
- Health check: `curl http://127.0.0.1:8000/api/v1/health`
- Readiness check: `curl http://127.0.0.1:8000/api/v1/health/ready`
- Swagger / OpenAPI docs: open `http://127.0.0.1:8000/docs` in your browser.

---

## 3. Frontend Setup & Startup (Port 5173)

Open Terminal 2:

```bash
cd /Users/faisal/mastishq/frontend
cp .env.example .env
npm install
npm run dev
```

Open `http://localhost:5173` in your browser.

- If the backend is running, the status card will display **Backend Connected**.
- If the backend is stopped, the frontend continues running cleanly and displays **Backend Offline — Running Frontend Independently**.

---

## 4. Running Tests & Quality Checks

### Backend Tests & Linter

```bash
cd /Users/faisal/mastishq/backend
uv run pytest
uv run ruff check app tests
```

### Frontend Typecheck & Production Build

```bash
cd /Users/faisal/mastishq/frontend
npm run build
```

---

## 5. Common macOS Troubleshooting

- **Port 8000 or 5173 already in use:** Check existing listeners with `lsof -i :8000` or `lsof -i :5173` and override `BACKEND_PORT` or Vite's `--port` flag if needed.
- **CORS error in browser:** Ensure `CORS_ORIGINS` in `backend/.env` matches the exact frontend origin (default: `http://localhost:5173,http://127.0.0.1:5173`).
