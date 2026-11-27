#!/usr/bin/env sh
set -eu

echo "Running Alembic migrations..."
alembic upgrade head

echo "Running idempotent database seed..."
python -m app.seed

echo "Starting FastAPI production server on port ${PORT:-8000}..."
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
