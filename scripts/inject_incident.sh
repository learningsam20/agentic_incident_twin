#!/usr/bin/env bash
# Inject a synthetic incident (simulates an EventBridge rule firing on a CloudWatch alarm).
# Usage: bash scripts/inject_incident.sh [spike|failure|timeout]
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
set -a; source "$ROOT/.env"; set +a

MODE="${1:-spike}"
echo "Injecting incident (mode=${MODE}) into checkout-api..."
curl -sf -X POST "http://localhost:${APP_API_PORT}/fault/${MODE}" >/dev/null && echo "Fault mode set to '${MODE}'"

echo "Sleeping 10s for CloudWatch alarm evaluation..."
sleep 10

echo "Manually triggering the Detector via backend (EventBridge simulation)..."
curl -sf -X POST "http://localhost:${BACKEND_PORT}/api/incidents/trigger" \
  -H 'Content-Type: application/json' \
  -d "{\"service_id\":\"checkout-api\",\"reason\":\"manual injection (${MODE})\"}" | python3 -m json.tool
