#!/bin/sh
set -e

alembic upgrade head

if [ "${RUN_EMBEDDED_WORKER:-true}" = "true" ]; then
  python -m app.worker &
  WORKER_PID=$!
  trap 'kill "$WORKER_PID" 2>/dev/null || true' EXIT INT TERM
fi

exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips="*"
