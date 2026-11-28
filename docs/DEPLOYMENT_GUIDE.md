# Deployment Guide — Masthishq

> Version: Phase 10 Release  
> Project: Masthishq — Cognitive Memory Companion

---

## Prerequisites

| Dependency | Minimum Version | Notes |
|------------|----------------|-------|
| Python | 3.12 | Managed by `uv` |
| Node.js | 20 LTS | For frontend build |
| PostgreSQL | 15 | Production database |
| Qdrant | 1.8 | Vector database |
| Docker | 24 | Optional, for containerised deployment |

---

## 1. Environment Variables

Create a `.env` file in the `backend/` directory. All secrets must be set before starting the application.

```env
# ── Database ─────────────────────────────────────────────────────────────────
DATABASE_URL=postgresql+psycopg://mastishq:CHANGE_ME@localhost:5432/mastishq

# ── JWT ──────────────────────────────────────────────────────────────────────
# Generate: python -c "import secrets; print(secrets.token_hex(32))"
JWT_SECRET_KEY=CHANGE_ME_TO_A_RANDOM_64_HEX_CHARS_VALUE
ACCESS_TOKEN_EXPIRE_MINUTES=60

# ── Qdrant ───────────────────────────────────────────────────────────────────
QDRANT_URL=http://localhost:6333

# ── Groq AI ──────────────────────────────────────────────────────────────────
GROQ_API_KEY=gsk_CHANGE_ME

# ── Storage ──────────────────────────────────────────────────────────────────
STORAGE_BACKEND=local
LOCAL_STORAGE_PATH=/var/mastishq/storage
MAX_UPLOAD_SIZE_BYTES=10485760   # 10 MB

# ── CORS ─────────────────────────────────────────────────────────────────────
CORS_ORIGINS=["https://your-domain.example.com"]

# ── Admin ────────────────────────────────────────────────────────────────────
# Set true only during initial caregiver account setup, then disable.
ALLOW_ADMIN_REGISTRATION=false
```

---

## 2. Local Development Setup (macOS)

### 2.1 Backend

```bash
# Clone repository
git clone https://github.com/your-org/mastishq.git
cd mastishq/backend

# Install uv (if not installed)
curl -LsSf https://astral.sh/uv/install.sh | sh

# Create virtual environment and install dependencies
uv sync

# Copy and edit environment file
cp .env.example .env
# Edit .env with your values

# Run database migrations
uv run alembic upgrade head

# Start development server
uv run uvicorn app.main:app --reload --port 8000
```

### 2.2 Frontend

```bash
cd mastishq/frontend

# Install dependencies
npm install

# Start development server
npm run dev
# → http://localhost:5173
```

### 2.3 Qdrant (Docker)

```bash
docker run -d \
  --name qdrant \
  -p 6333:6333 \
  -v $(pwd)/qdrant_storage:/qdrant/storage \
  qdrant/qdrant:v1.8.4
```

### 2.4 Pre-download AI Models

```bash
# InsightFace (required for face recognition)
uv run python -c "
from insightface.app import FaceAnalysis
app = FaceAnalysis(name='buffalo_l', providers=['CPUExecutionProvider'])
app.prepare(ctx_id=-1)
print('InsightFace buffalo_l ready')
"

# YOLOv8n (required for object detection)
uv run python -c "
from ultralytics import YOLO
YOLO('yolov8n.pt')
print('YOLOv8n ready')
"

# SentenceTransformers (required for semantic search)
uv run python -c "
from sentence_transformers import SentenceTransformer
SentenceTransformer('all-MiniLM-L6-v2')
print('SentenceTransformer ready')
"
```

---

## 3. Running Tests

```bash
# Backend tests (99 tests, ~34s)
cd backend
uv run --no-sync pytest

# Frontend tests (15 tests)
cd frontend
npm test

# Frontend production build
npm run build

# Alembic roundtrip test
DATABASE_URL=sqlite+aiosqlite:///./test_roundtrip.db \
  uv run alembic upgrade head && \
  uv run alembic downgrade base && \
  uv run alembic upgrade head
rm -f test_roundtrip.db
```

---

## 4. Database Migrations

```bash
# Apply all migrations
uv run alembic upgrade head

# Rollback last migration
uv run alembic downgrade -1

# Rollback all migrations
uv run alembic downgrade base

# Generate a new migration (after model changes)
uv run alembic revision --autogenerate -m "describe_your_change"
```

---

## 5. Initial Caregiver Account Setup

```bash
# 1. Set ALLOW_ADMIN_REGISTRATION=true in .env temporarily
# 2. Register the first caregiver account via the API or frontend
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email": "admin@yourorg.com", "password": "StrongPass123!", "full_name": "Primary Caregiver"}'

# 3. Set ALLOW_ADMIN_REGISTRATION=false in .env
# 4. Restart the backend
```

---

## 6. Production Deployment Checklist

- [ ] `JWT_SECRET_KEY` is a cryptographically random 64-character hex string
- [ ] `DATABASE_URL` points to PostgreSQL (not SQLite)
- [ ] `ALLOW_ADMIN_REGISTRATION=false`
- [ ] `CORS_ORIGINS` contains only your production domain(s)
- [ ] `LOCAL_STORAGE_PATH` is on a persistent volume (not ephemeral)
- [ ] All AI models are pre-downloaded (InsightFace, YOLOv8, SentenceTransformers)
- [ ] `GROQ_API_KEY` is set to a valid API key
- [ ] Application is served over HTTPS (required for camera/microphone access)
- [ ] Rate limiting is configured at the reverse-proxy level (nginx, Caddy, Cloudflare)
- [ ] Qdrant is running and accessible from the backend
- [ ] Database backups are configured
- [ ] Log aggregation is configured
- [ ] Security headers are verified with [securityheaders.com](https://securityheaders.com)

---

## 7. Health Check

```bash
# Backend liveness
curl http://localhost:8000/api/v1/health
# → {"status": "ok", "version": "1.0.0"}

# Frontend liveness
curl http://localhost:5173
# → HTML page
```

---

## 8. Troubleshooting

| Problem | Solution |
|---------|----------|
| `InsightFace model not found` | Run the pre-download step in §2.4 |
| `Qdrant connection refused` | Start Qdrant with Docker (§2.3) |
| `JWT decode error` | Verify `JWT_SECRET_KEY` is consistent across restarts |
| `Camera/microphone not available` | Serve the frontend over HTTPS or localhost |
| `Groq API error` | Verify `GROQ_API_KEY` and check Groq Cloud status |
| `502 Bad Gateway` | Check that the backend is running on port 8000 |
| `Alembic "already exists" error` | The DB already has migrations applied; use `alembic current` to inspect |
