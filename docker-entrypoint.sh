#!/bin/sh
set -e

cd /app/backend

if [ "$1" = "worker" ]; then
  echo "==> Starting the worker that checks resumes..."
  exec python -m app.worker
fi

echo "==> Running database migrations with Alembic..."
alembic upgrade head

echo "==> Starting Recruit Lens production server on port ${PORT:-8000}..."
exec uvicorn app.main:create_app --factory --host 0.0.0.0 --port "${PORT:-8000}" --workers "${WORKERS:-2}"
