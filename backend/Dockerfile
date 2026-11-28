FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

WORKDIR /app

# OpenCV headless system libs
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender1 \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml uv.lock ./
ARG INSTALL_FACE_RECOGNITION=false
RUN if [ "$INSTALL_FACE_RECOGNITION" = "true" ]; then \
      uv sync --frozen --no-dev --extra face-recognition --no-install-project; \
    else \
      uv sync --frozen --no-dev --no-install-project; \
    fi

COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
COPY docker-entrypoint.sh ./docker-entrypoint.sh

RUN chmod +x /app/docker-entrypoint.sh && mkdir -p /app/storage

EXPOSE 8000

ENTRYPOINT ["/app/docker-entrypoint.sh"]
