#!/bin/sh
set -eu

python -m app.cli init-db

if [ -n "${BOOTSTRAP_ADMIN_EMAIL:-}" ] && [ -n "${BOOTSTRAP_ADMIN_PASSWORD:-}" ]; then
  python -m app.cli seed-admin
fi

exec uvicorn app.main:app --host 0.0.0.0 --port 8000
