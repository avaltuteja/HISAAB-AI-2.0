#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

# Local SMTP/database settings stay in the ignored .env file. Never print values.
if [[ -f .env ]]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi

if [[ ! -x .venv/bin/python ]]; then
  echo "Missing .venv/bin/python. Create the project virtual environment and install requirements.txt." >&2
  exit 1
fi
if [[ ! -d frontend/node_modules ]]; then
  echo "Missing frontend/node_modules. Run 'cd frontend && npm ci' once dependencies are available." >&2
  exit 1
fi
.venv/bin/python -c 'import fastapi, sqlalchemy, sklearn, joblib; print("Backend dependencies available")'
mkdir -p .run
.venv/bin/python -c 'from backend.main import initialize_workspace; initialize_workspace(); print("SQLite workspace ready")'

.venv/bin/uvicorn backend.main:app --host 127.0.0.1 --port 8000 > .run/backend.log 2>&1 &
BACKEND_PID=$!
(cd frontend && npm run dev -- --host 127.0.0.1 --port 5173) > .run/frontend.log 2>&1 &
FRONTEND_PID=$!

stop_services() {
  kill "$BACKEND_PID" "$FRONTEND_PID" 2>/dev/null || true
  wait "$BACKEND_PID" "$FRONTEND_PID" 2>/dev/null || true
}
trap stop_services EXIT INT TERM

printf 'HISAAB AI 2.0 local demo\nWeb app: http://127.0.0.1:5173\nAPI docs: http://127.0.0.1:8000/docs\nAPI health: http://127.0.0.1:8000/api/receivables/health\nLogs: .run/backend.log and .run/frontend.log\nPress Ctrl+C to stop both services.\n'
wait "$BACKEND_PID" "$FRONTEND_PID"
