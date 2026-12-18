# syntax=docker/dockerfile:1

# ==============================================================================
# Stage 1: Optional embedded React SPA builder (enable with --build-arg BUILD_FRONTEND=true)
# ==============================================================================
FROM node:22-alpine AS frontend-builder
ARG BUILD_FRONTEND=false
WORKDIR /build/frontend

COPY frontend/package*.json ./
RUN mkdir -p /out/dist && \
    if [ "$BUILD_FRONTEND" = "true" ]; then \
      npm ci --no-audit --no-fund; \
    fi

COPY frontend/ ./
RUN if [ "$BUILD_FRONTEND" = "true" ]; then \
      npx tsc -b && npx vite build --outDir /out/dist --emptyOutDir; \
    fi

# ==============================================================================
# Stage 2: Python virtual environment builder
# ==============================================================================
FROM python:3.12-slim AS python-builder
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# ==============================================================================
# Stage 3: Minimal non-root runtime (serves FastAPI HTTP or python -m ogstats.worker)
# ==============================================================================
FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    PORT=8000

RUN groupadd --system ogstats && \
    useradd --system --gid ogstats --create-home --home-dir /app ogstats

WORKDIR /app

COPY --from=python-builder /opt/venv /opt/venv
COPY --chown=ogstats:ogstats ogstats ./ogstats
COPY --chown=ogstats:ogstats scripts ./scripts
COPY --from=frontend-builder --chown=ogstats:ogstats /out/dist ./ogstats/presentation/web/dist

RUN mkdir -p /app/data && chown -R ogstats:ogstats /app/data

USER ogstats
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import os, urllib.request; port = os.environ.get('PORT', '8000'); urllib.request.urlopen(f'http://127.0.0.1:{port}/api/health', timeout=4).read()" || exit 1

CMD ["sh", "-c", "exec uvicorn ogstats.presentation.api.app:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips=\"${FORWARDED_ALLOW_IPS:-127.0.0.1}\""]
