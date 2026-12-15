#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

case "${1:---dev}" in
  --dev) next_command=dev ;;
  --production) next_command=start ;;
  *) echo "Usage: $0 [--dev|--production]" >&2; exit 2 ;;
esac

# Explicit launcher settings take precedence over defaults from .env.
requested_api_port="${QUANTENGINE_API_PORT:-}"
requested_web_port="${QUANTENGINE_WEB_PORT:-}"
if [[ -f .env ]]; then
  set -a
  source ./.env
  set +a
fi
if [[ -n "${QUANTENGINE_OPENMP_DIR:-}" ]]; then
  export DYLD_FALLBACK_LIBRARY_PATH="$QUANTENGINE_OPENMP_DIR${DYLD_FALLBACK_LIBRARY_PATH:+:$DYLD_FALLBACK_LIBRARY_PATH}"
fi
export PYTHONPATH=.:apps/api
api_port="${requested_api_port:-${QUANTENGINE_API_PORT:-8001}}"
web_port="${requested_web_port:-${QUANTENGINE_WEB_PORT:-3000}}"
python="${QUANTENGINE_PYTHON:-.venv/bin/python}"
next=apps/web/node_modules/next/dist/bin/next

if [[ ! -x "$python" || ! -f "$next" ]]; then
  echo "QuantEngine dependencies are missing. Run ./scripts/setup.sh from this checkout." >&2
  exit 1
fi
"$python" - "$api_port" "$web_port" <<'PY'
import socket
import sys

try:
    api_port, web_port = map(int, sys.argv[1:])
    if not (1 <= api_port <= 65535 and 1 <= web_port <= 65535 and api_port != web_port):
        raise ValueError
except ValueError:
    sys.exit("Choose two distinct ports from 1 to 65535.")

for port, variable in ((api_port, "QUANTENGINE_API_PORT"), (web_port, "QUANTENGINE_WEB_PORT")):
    with socket.socket() as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listener.bind(("127.0.0.1", port))
        except OSError:
            sys.exit(f"Port {port} is occupied or unavailable. Set {variable} to a free port.")
PY

export QUANTENGINE_API_URL="http://127.0.0.1:$api_port"
web_origin="http://127.0.0.1:$web_port"
local_origins="$web_origin,http://localhost:$web_port"
export QUANTENGINE_ORIGINS="${QUANTENGINE_ORIGINS:+$QUANTENGINE_ORIGINS,}$local_origins"
"$python" -m alembic upgrade head
if [[ "$next_command" == start ]]; then
  npm --prefix apps/web run build
fi

api_pid=""
web_pid=""
worker_pid=""
cleanup() {
  for pid in "$worker_pid" "$web_pid" "$api_pid"; do
    if [[ -n "$pid" ]]; then kill "$pid" 2>/dev/null || true; fi
  done
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

"$python" -m uvicorn quantengine.main:app --host 127.0.0.1 --port "$api_port" &
api_pid=$!
for attempt in {1..60}; do
  kill -0 "$api_pid" 2>/dev/null || { echo "QuantEngine API exited during startup." >&2; exit 1; }
  if curl -fsS --max-time 1 "$QUANTENGINE_API_URL/health" >/dev/null 2>&1; then break; fi
  sleep 0.25
done
if ! curl -fsS --max-time 2 "$QUANTENGINE_API_URL/health" >/dev/null; then
  echo "QuantEngine API did not pass its health check. Review the API output above." >&2
  exit 1
fi
if [[ -n "${QUANTENGINE_UPSTOX_ACCESS_TOKEN:-}" && -n "${QUANTENGINE_UPSTOX_OWNER_ID:-}" ]]; then
  "$python" -m quantengine.market_worker &
  worker_pid=$!
fi
next_args=("$next_command" apps/web --hostname 127.0.0.1 --port "$web_port")
if [[ "$next_command" == dev && "$(uname -s)" == Darwin ]]; then
  export WATCHPACK_POLLING="${WATCHPACK_POLLING:-500}"
  next_args+=(--webpack)
fi
node "$next" "${next_args[@]}" &
web_pid=$!
echo "Starting the QuantEngine frontend. The first development compile can take a moment."
for attempt in {1..60}; do
  kill -0 "$web_pid" 2>/dev/null || { echo "QuantEngine frontend exited during startup." >&2; exit 1; }
  if "$python" -c 'import socket,sys; socket.create_connection(("127.0.0.1", int(sys.argv[1])), .5).close()' "$web_port" 2>/dev/null; then break; fi
  sleep 0.25
done
if ! curl -fsS --max-time 75 "$web_origin/" >/dev/null; then
  echo "QuantEngine frontend did not serve its landing page. Review the frontend output above." >&2
  exit 1
fi
echo "QuantEngine frontend is ready at $web_origin"
echo "QuantEngine API is healthy at $QUANTENGINE_API_URL/health"
while kill -0 "$api_pid" 2>/dev/null && kill -0 "$web_pid" 2>/dev/null; do sleep 1; done
echo "A QuantEngine service exited. Review the startup output above." >&2
exit 1
