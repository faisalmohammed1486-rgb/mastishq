# Running Masthishq Locally on macOS

This guide covers the host-based development workflow. For the one-command
Docker setup, see the root [README](../README.md#quick-start-run-the-whole-stack).

## Requirements

- macOS on Apple Silicon or Intel
- Python 3.12+, `uv`, Node.js 20+, and npm
- Docker Desktop with Compose v2 for PostgreSQL and Qdrant

Check the installed tools:

```bash
python3 --version
uv --version
node --version
npm --version
docker compose version
```

## 1. Start PostgreSQL and Qdrant

From the repository root:

```bash
cp .env.example .env
docker compose up -d db qdrant
```

The root environment template uses Docker service names. The host-based
application settings come from the backend and frontend templates below.

## 2. Configure and run the backend

In terminal 1:

```bash
cd backend
cp .env.example .env
uv sync --extra dev
uv run alembic upgrade head
uv run python -m app.repositories.init_db
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

The backend uses PostgreSQL at `localhost:5432` and Qdrant at
`http://localhost:6333` by default. Check the API at
<http://localhost:8000/api/v1/health>; interactive docs are at
<http://localhost:8000/docs>.

## 3. Configure and run the frontend

In terminal 2:

```bash
cd frontend
cp .env.example .env
npm ci
npm run dev
```

Open <http://localhost:5173>. The default frontend API URL is
`http://localhost:8000`; if you change the API address, update `VITE_API_URL`
and `VITE_API_BASE_URL` in `frontend/.env` and allow the frontend origin in
`CORS_ORIGINS` in `backend/.env`.

## Optional configuration

- Google sign-in requires matching Google client IDs in `backend/.env` and
  `frontend/.env`.
- Groq-backed conversation or speech features require a Groq API key in
  `backend/.env`.
- The default TTS provider is the browser. Docker Compose installs the
  optional face-recognition dependencies. For host-based backend development,
  install them with `uv sync --extra dev --extra face-recognition`. Object
  detection uses the broader optional `vision` extra. The first face-recognition
  request downloads the model; Docker Compose keeps it in the
  `mastishq_face_models` volume.
- The backend uses local storage by default for uploaded media. Keep the
  storage directory private and do not commit uploaded data.

## Tests and troubleshooting

```bash
cd backend
uv run --extra dev pytest
uv run --extra dev ruff check app tests

cd ../frontend
npm test
npm run build
```

- If PostgreSQL or Qdrant is unavailable, check `docker compose ps` and
  `docker compose logs db qdrant`.
- If a port is occupied, stop the other service or configure a different port.
- A browser CORS error usually means the current Vite origin is missing from
  `CORS_ORIGINS` in `backend/.env`.
- For service-specific configuration and deployment notes, see
  [`DEPLOYMENT_GUIDE.md`](DEPLOYMENT_GUIDE.md) and
  [`architecture.md`](architecture.md).
