#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -f .env ]]; then
  set -a
  source ./.env
  set +a
fi
if [[ -n "${QUANTENGINE_OPENMP_DIR:-}" ]]; then
  export DYLD_FALLBACK_LIBRARY_PATH="$QUANTENGINE_OPENMP_DIR${DYLD_FALLBACK_LIBRARY_PATH:+:$DYLD_FALLBACK_LIBRARY_PATH}"
fi
export PYTHONPATH=.:apps/api
api_port="${QUANTENGINE_API_PORT:-8001}"
web_port="${QUANTENGINE_WEB_PORT:-3000}"
export QUANTENGINE_ORIGINS="${QUANTENGINE_ORIGINS:-http://localhost:$web_port,http://127.0.0.1:$web_port}"
export QUANTENGINE_API_URL="${QUANTENGINE_API_URL:-http://127.0.0.1:$api_port}"
.venv/bin/alembic upgrade head
npm --prefix apps/web run build
.venv/bin/python -m uvicorn quantengine.main:app --host 127.0.0.1 --port "$api_port" &
api_pid=$!
worker_pid=""
cleanup() {
  if [[ -n "$worker_pid" ]]; then kill "$worker_pid" 2>/dev/null || true; fi
  kill "$api_pid" 2>/dev/null || true
}
trap cleanup EXIT
for attempt in {1..50}; do
  kill -0 "$api_pid" 2>/dev/null || { echo "QuantEngine API failed to start on port $api_port." >&2; exit 1; }
  if curl -fsS --max-time 1 "http://127.0.0.1:$api_port/health" >/dev/null 2>&1; then break; fi
  sleep 0.2
done
curl -fsS --max-time 2 "http://127.0.0.1:$api_port/health" >/dev/null
if [[ -n "${QUANTENGINE_UPSTOX_ACCESS_TOKEN:-}" && -n "${QUANTENGINE_UPSTOX_OWNER_ID:-}" ]]; then
  .venv/bin/python -m quantengine.market_worker &
  worker_pid=$!
fi
npm --prefix apps/web run start -- --hostname 127.0.0.1 --port "$web_port"
