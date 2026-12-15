# VoxBooking AI — backend image (Python 3.10)
FROM python:3.10-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# System deps: libpq for psycopg (PostgreSQL driver used in production).
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 curl \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-deps -r requirements.txt && \
    pip install "psycopg[binary]>=3.1,<4"

COPY backend/ ./backend/

WORKDIR /app/backend

# Non-root user
RUN useradd --create-home voxuser && chown -R voxuser:voxuser /app
USER voxuser

EXPOSE 8000

# Health check hits the API health endpoint (works behind $PORT too).
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD curl -fsS http://127.0.0.1:${PORT:-8000}/api/v1/health || exit 1

# Migrations run via Alembic at start; then the API serves both the backend
# and the bundled static frontend (frontend/ is mounted by the app when present).
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
