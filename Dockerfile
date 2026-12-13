# Oldo Growth Agent — hybrid Docker image (API / CLI / tests)
# Chrome profiles and Ollama stay on the host. See DOCKER.md.

FROM python:3.12-slim-bookworm AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app/backend \
    OLDO_IN_DOCKER=1

WORKDIR /app

# Minimal OS deps (git not required at runtime; curl for healthchecks)
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md requirements.txt .env.example DOCKER.md ./
COPY backend ./backend
COPY config ./config
COPY tests ./tests
COPY scripts ./scripts
COPY integrations/README.md integrations/integrations.lock.yaml ./integrations/
COPY integrations/openmagpie/README.md ./integrations/openmagpie/
COPY integrations/last30days/README.md ./integrations/last30days/
COPY integrations/socai-jev/README.md ./integrations/socai-jev/
COPY integrations/octosift/README.md integrations/octosift/AGPL_NOTICE.md ./integrations/octosift/
COPY integrations/youtube/README.md ./integrations/youtube/

# Placeholder dirs for mounted integration checkouts
RUN mkdir -p \
      integrations/openmagpie/repo \
      integrations/octosift/repo \
      integrations/last30days/repo \
      integrations/socai-jev/repo \
      integrations/socai-jev/socai \
      integrations/youtube \
      data/raw \
      data/logs

RUN pip install --upgrade pip \
    && pip install -e ".[dev]"

EXPOSE 8787

# Default: local API (compose publishes 127.0.0.1:8787 only)
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8787", "--app-dir", "backend"]
