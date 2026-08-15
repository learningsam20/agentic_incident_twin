#!/usr/bin/env bash
# The hackathon "Chaos Test": hard-kill the agent mid-Approval and let a fresh
# process resume the workflow from CockroachDB checkpoint state.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [ ! -f "$ROOT/logs/backend.pid" ]; then
  echo "No backend running."; exit 1
fi

BEFORE_PID=$(cat "$ROOT/logs/backend.pid")
echo "[incidenttwin] Killing agent worker (PID ${BEFORE_PID}) with SIGKILL during approval phase..."
kill -9 "$BEFORE_PID" || true
rm -f "$ROOT/logs/backend.pid"

sleep 1
echo "[incidenttwin] Restarting agent worker - it must resume from CockroachDB checkpoint state..."
set -a; source "$ROOT/.env"; set +a
cd "$ROOT/backend"
# shellcheck disable=SC1091
source .venv/bin/activate
nohup uvicorn app.main:app --host "$BACKEND_HOST" --port "$BACKEND_PORT" \
  > "$ROOT/logs/backend.log" 2>&1 &
echo $! > "$ROOT/logs/backend.pid"
cd "$ROOT"

echo "[incidenttwin] Waiting for backend to resume..."
for i in $(seq 1 30); do
  curl -sf "http://localhost:${BACKEND_PORT}/api/health" >/dev/null 2>&1 && break
  sleep 1
done
curl -sf "http://localhost:${BACKEND_PORT}/api/health" >/dev/null 2>&1 && \
  echo "[incidenttwin] Backend resumed. Check the UI for re-attached workflow state." || \
  echo "[incidenttwin] Backend did not come back - see logs/backend.log"
