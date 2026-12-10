#!/usr/bin/env bash
# Start the FELLAH AI backend (FastAPI) and UI (Streamlit) locally. Ctrl+C stops both.
set -euo pipefail
cd "$(dirname "$0")"
PY=${PY:-.venv/bin/python}
API_PORT=${API_PORT:-8000}
UI_PORT=${UI_PORT:-8501}
export FELLAH_API_URL=${FELLAH_API_URL:-http://127.0.0.1:${API_PORT}}
"$PY" -m uvicorn backend.api.main:app --host 127.0.0.1 --port "$API_PORT" &
API_PID=$!
trap 'kill $API_PID 2>/dev/null || true' EXIT
"$PY" -m streamlit run frontend/app.py --server.port "$UI_PORT" --server.headless true --browser.gatherUsageStats false
