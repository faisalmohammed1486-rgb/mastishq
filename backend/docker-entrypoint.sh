#!/bin/sh
set -eu

echo "Waiting for database and running Alembic migrations..."
ATTEMPT=0
MAX_ATTEMPTS=20
until uv run --no-sync alembic upgrade head; do
  ATTEMPT=$((ATTEMPT + 1))
  if [ "$ATTEMPT" -ge "$MAX_ATTEMPTS" ]; then
    echo "Database migration failed after $MAX_ATTEMPTS attempts."
    exit 1
  fi
  echo "Database not ready yet (attempt $ATTEMPT/$MAX_ATTEMPTS); retrying in 2s..."
  sleep 2
done

echo "Seeding initial reference categories..."
uv run --no-sync python -m app.repositories.init_db

echo "Starting Masthishq API..."
exec uv run --no-sync uvicorn app.main:app \
  --host 0.0.0.0 \
  --port "${BACKEND_PORT:-8000}" \
  --proxy-headers \
  --forwarded-allow-ips="*"
