#!/usr/bin/env bash
# Starts backend (:8000) and frontend (:5173) together. macOS / Linux.

set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d backend/.venv ]; then
  echo "▸ Creating Python virtualenv + installing backend deps (first run only)…"
  python3 -m venv backend/.venv
  backend/.venv/bin/pip install -q -r backend/requirements.txt
fi
if [ ! -d frontend/node_modules ]; then
  echo "▸ Installing frontend deps (first run only)…"
  (cd frontend && npm install --silent)
fi

cleanup() { echo; echo "▸ Stopping…"; kill 0 2>/dev/null || true; }
trap cleanup EXIT INT TERM

echo "▸ Starting backend  → http://127.0.0.1:8000  (API docs: /docs)"
(cd backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload --reload-dir app) &

echo "▸ Starting frontend → http://localhost:5173"
(cd frontend && npm run dev --silent) &

sleep 3
if command -v open >/dev/null; then open "http://localhost:5173"; fi
echo
echo "  Dealer simulator : http://localhost:5173/dealer"
echo "  Advisor console  : http://localhost:5173/advisor"
echo "  Customer link    : http://localhost:5173/c/rav4-maria"
echo
echo "Press Ctrl+C to stop both servers."
wait
