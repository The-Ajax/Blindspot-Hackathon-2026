#!/usr/bin/env bash
# Run the whole project together: FastAPI backend (port 8000) + The Discretion frontend (port 3100).
# Ctrl+C stops both.
#
#   ./scripts/run-all.sh                      # uses .venv/bin/python if present, else python3
#   PYTHON=/path/to/venv/bin/python ./scripts/run-all.sh
#
# Optional: BACKEND_PORT (8000), FRONTEND_PORT (3100).
set -u
cd "$(dirname "$0")/.."

BACKEND_PORT="${BACKEND_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-3100}"
if [ -z "${PYTHON:-}" ]; then
  if [ -x .venv/bin/python ]; then PYTHON=.venv/bin/python; else PYTHON=python3; fi
fi
NEXT=node_modules/.bin/next
[ -x "$NEXT" ] || { echo "Frontend packages missing. Run: pnpm install"; exit 1; }
"$PYTHON" -c "import fastapi, uvicorn" 2>/dev/null || {
  echo "Backend packages missing for $PYTHON. Run: pip install -r requirements.txt"; exit 1; }
for port in "$BACKEND_PORT" "$FRONTEND_PORT"; do
  if lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "Port $port is already in use. Stop whatever is running there first."; exit 1
  fi
done

export RECORDDIFF_CORS_ORIGINS="${RECORDDIFF_CORS_ORIGINS:-http://localhost:$FRONTEND_PORT,http://127.0.0.1:$FRONTEND_PORT,http://localhost:3000,http://127.0.0.1:3000}"

prefix() { while IFS= read -r line; do printf '%s %s\n' "$1" "$line"; done; }

# Backend. Restarts itself if it crashes (live OCR can crash on some machines),
# so the frontend keeps working with the examples.
(
  while true; do
    "$PYTHON" -m uvicorn backend.app.main:app --host 127.0.0.1 --port "$BACKEND_PORT" 2>&1
    echo "backend stopped (exit $?); restarting in 2s"
    sleep 2
  done
) 2>&1 | prefix "[backend] " &
BACKEND=$!

printf '[run-all] waiting for the backend'
for _ in $(seq 1 60); do
  curl -s "http://127.0.0.1:$BACKEND_PORT/api/health" >/dev/null 2>&1 && break
  printf '.'; sleep 1
done
echo

NEXT_PUBLIC_RECORDDIFF_DATA=backend NEXT_PUBLIC_API_BASE_URL="http://127.0.0.1:$BACKEND_PORT" \
  "$NEXT" dev ui-prototype --webpack -p "$FRONTEND_PORT" 2>&1 | prefix "[frontend]" &
FRONTEND=$!

stop() {
  echo; echo "[run-all] stopping"
  pkill -P "$BACKEND" 2>/dev/null; pkill -P "$FRONTEND" 2>/dev/null
  pkill -f "uvicorn backend.app.main:app --host 127.0.0.1 --port $BACKEND_PORT" 2>/dev/null
  pkill -f "next dev ui-prototype --webpack -p $FRONTEND_PORT" 2>/dev/null
  exit 0
}
trap stop INT TERM

echo "[run-all] backend:  http://localhost:$BACKEND_PORT/api/health"
echo "[run-all] frontend: http://localhost:$FRONTEND_PORT   (Ctrl+C stops both)"
wait
