#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

[ -f "$ROOT/logs/backend.pid" ]  && kill "$(cat "$ROOT/logs/backend.pid")"  2>/dev/null || true
[ -f "$ROOT/logs/app.pid" ]      && kill "$(cat "$ROOT/logs/app.pid")"      2>/dev/null || true
[ -f "$ROOT/logs/frontend.pid" ] && kill "$(cat "$ROOT/logs/frontend.pid")" 2>/dev/null || true
rm -f "$ROOT/logs/"*.pid

echo "[incidenttwin] Stopped app/backend/frontend. CockroachDB container left running."
echo "[incidenttwin] Stop the database too:  docker rm -f incidenttwin-cockroach"
