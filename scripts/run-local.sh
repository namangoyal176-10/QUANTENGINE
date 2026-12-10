#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -f .env ]]; then
  set -a
  source ./.env
  set +a
fi
export PYTHONPATH=.:apps/api
api_port="${QUANTENGINE_API_PORT:-8001}"
export QUANTENGINE_API_URL="${QUANTENGINE_API_URL:-http://127.0.0.1:$api_port}"
.venv/bin/alembic upgrade head
npm --prefix apps/web run build
.venv/bin/uvicorn quantengine.main:app --host 127.0.0.1 --port "$api_port" &
api_pid=$!
trap 'kill "$api_pid" 2>/dev/null || true' EXIT
npm --prefix apps/web run start -- --hostname 127.0.0.1 --port "${QUANTENGINE_WEB_PORT:-3000}"
