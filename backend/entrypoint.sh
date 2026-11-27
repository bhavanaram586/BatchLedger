#!/usr/bin/env sh
set -eu

echo "Running Alembic migrations..."
alembic upgrade head

echo "Running idempotent database seed..."
python -m app.seed

echo "Starting FastAPI server..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
