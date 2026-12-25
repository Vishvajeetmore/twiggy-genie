#!/bin/sh
set -eu

echo "Checking database migrations"
if timeout 45s python -m alembic -c backend/alembic.ini upgrade head >/dev/null 2>&1; then
    echo "Database migration check completed"
else
    code=$?
    echo "Database migration check failed (exit $code); HTTP server was not started" >&2
    exit "$code"
fi

echo "Starting HTTP server"
exec python -m uvicorn backend.app.main:app --host 0.0.0.0 --port "${PORT:-10000}"
