#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$REPO_ROOT"

VENV_PY="$REPO_ROOT/.venv/bin/python"
if [ ! -x "$VENV_PY" ]; then
  echo "[Civitas] Python virtual environment not found at .venv."
  echo "  Run: uv venv .venv && uv pip install -e '.[dev]' --python .venv/bin/python"
  exit 1
fi

if [ ! -d "$REPO_ROOT/frontend/node_modules" ]; then
  echo "[Civitas] Frontend dependencies not installed."
  echo "  Run: cd frontend && npm install"
  exit 1
fi

export CIVITAS_DB_PATH="${CIVITAS_DB_PATH:-$REPO_ROOT/.civitas/civitas.db}"

echo "[Civitas] Running preflight diagnostics..."
"$VENV_PY" -m backend.cli doctor

if [ "${1:-}" = "--diagnostics-only" ]; then
  exit 0
fi

echo "[Civitas] Starting FastAPI backend on http://127.0.0.1:8000 (DB: $CIVITAS_DB_PATH)..."
"$VENV_PY" -m uvicorn backend.api.app:app --host 127.0.0.1 --port 8000 &
BACKEND_PID=$!

echo "[Civitas] Starting Vite frontend on http://127.0.0.1:5173..."
(cd "$REPO_ROOT/frontend" && npm run dev -- --host 127.0.0.1 --port 5173) &
FRONTEND_PID=$!

trap 'kill "$BACKEND_PID" "$FRONTEND_PID" 2>/dev/null || true' EXIT INT TERM

echo ""
echo "Civitas is running:"
echo "  Web UI : http://127.0.0.1:5173"
echo "  API    : http://127.0.0.1:8000/api/diagnostics"
wait
