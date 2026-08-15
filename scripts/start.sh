#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

# Load configuration. .env is parsed line-by-line (not `source`d) because
# values such as passwords may contain shell metacharacters (e.g. `)` `$` `&`)
# that would otherwise raise a syntax error.
load_env() {
  local f="$1" line name val qval
  while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in
      '' | '#'*) continue ;;
    esac
    name="${line%%=*}"
    [[ "$name" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] || continue
    val="${line#*=}"
    case "$val" in
      \'*\') val="${val:1:${#val}-2}" ;;
      \"*\") val="${val:1:${#val}-2}" ;;
      *) val="${val%% #*}"
         val="${val%"${val##*[![:space:]]}"}" ;;
    esac
    qval="$(printf '%q' "$val")"
    eval "export $name=$qval"
  done < "$f"
}

if [ ! -f .env ]; then
  echo "!! .env not found - copying .env.example"
  cp .env.example .env
fi
load_env .env

log()  { printf '\033[1;34m[incidenttwin]\033[0m %s\n' "$*"; }
fail() { printf '\033[1;31m[incidenttwin] ERROR:\033[0m %s\n' "$*" >&2; exit 1; }

# Idempotent startup: if a service is already serving its port, reuse it instead
# of starting a duplicate (which would fail to bind and look like it "stopped"
# the stack). Run stop.sh if you actually want to restart.
is_up() { curl -sf "http://localhost:$1$2" >/dev/null 2>&1; }

# ---------------------------------------------------------------
# 1. CockroachDB (local Docker container OR managed/remote cluster)
# ---------------------------------------------------------------
case "$COCKROACH_HOST" in
  localhost|127.0.0.1|::1)
    if ! docker info >/dev/null 2>&1; then
      fail "Docker is not running. Start Docker Desktop first."
    fi

    cockroach_running() {
      docker ps --format '{{.Names}}' | grep -qx incidenttwin-cockroach
    }

    if ! cockroach_running; then
      log "Starting CockroachDB (single-node, insecure) on :${COCKROACH_PORT}"
      docker run -d --name incidenttwin-cockroach \
        -p ${COCKROACH_PORT}:26257 \
        -p 8089:8080 \
        -v incidenttwin-cockroach-data:/cockroach/cockroach-data \
        cockroachdb/cockroach:latest \
        start-single-node --insecure --listen-addr=:26257 --http-addr=:8080
    else
      log "CockroachDB already running"
    fi

    log "Waiting for CockroachDB to accept connections..."
    for i in $(seq 1 60); do
      if docker exec incidenttwin-cockroach cockroach sql --insecure -e "SELECT 1" >/dev/null 2>&1; then
        break
      fi
      [ "$i" = 60 ] && fail "CockroachDB did not become ready in time"
      sleep 2
    done
    log "CockroachDB is ready"
    ;;
  *)
    log "Using managed/remote CockroachDB at ${COCKROACH_HOST}:${COCKROACH_PORT} (skipping local Docker container)"
    ;;
esac

# ---------------------------------------------------------------
# 2. Backend (FastAPI) - installs deps, init schema + seed, runs
# ---------------------------------------------------------------
log "Setting up Python backend"
cd "$ROOT/backend"
PY_BIN="${PY_BIN:-$(command -v python3.13 || command -v python3 || echo python3)}"
if [ ! -d .venv ]; then
  "$PY_BIN" -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
pip install -q --upgrade pip
pip install -q -r requirements.txt

log "Initializing schema + seed data"
export COCKROACH_HOST COCKROACH_PORT COCKROACH_USER COCKROACH_DB COCKROACH_SSLMODE VECTOR_DIM
export CHECKOUT_DB_HOST CHECKOUT_DB_PORT CHECKOUT_DB
python scripts/init_db.py

if is_up "$BACKEND_PORT" "/api/health"; then
  log "Backend already running on :${BACKEND_PORT} - reusing (stop.sh to restart)"
else
  log "Starting backend on :${BACKEND_PORT}"
  mkdir -p "$ROOT/logs"
  nohup uvicorn app.main:app --host "$BACKEND_HOST" --port "$BACKEND_PORT" \
    > "$ROOT/logs/backend.log" 2>&1 &
  BACKEND_PID=$!
  echo $BACKEND_PID > "$ROOT/logs/backend.pid"
fi
cd "$ROOT"

# ---------------------------------------------------------------
# 3. Target app (checkout-api) with comprehensive OTel telemetry
# ---------------------------------------------------------------
log "Setting up target app (checkout-api)"
cd "$ROOT/app"
if [ ! -d node_modules ]; then
  npm install --no-fund --no-audit --loglevel=error
fi
if is_up "$APP_API_PORT" "/health"; then
  log "Target app already running on :${APP_API_PORT} - reusing"
else
  nohup node index.js > "$ROOT/logs/app.log" 2>&1 &
  APP_PID=$!
  echo $APP_PID > "$ROOT/logs/app.pid"
fi
cd "$ROOT"

# ---------------------------------------------------------------
# 4. Frontend (React + Vite)
# ---------------------------------------------------------------
log "Setting up frontend"
cd "$ROOT/frontend"
if [ ! -d node_modules ]; then
  npm install --no-fund --no-audit --loglevel=error
fi
if is_up "$FRONTEND_PORT" "/"; then
  log "Frontend already running on :${FRONTEND_PORT} - reusing"
else
  nohup npm run dev > "$ROOT/logs/frontend.log" 2>&1 &
  FRONTEND_PID=$!
  echo $FRONTEND_PID > "$ROOT/logs/frontend.pid"
fi
cd "$ROOT"

log "Waiting for backend + app to come up..."
for i in $(seq 1 60); do
  if curl -sf "http://localhost:${BACKEND_PORT}/api/health" >/dev/null 2>&1 \
     && curl -sf "http://localhost:${APP_API_PORT}/health" >/dev/null 2>&1; then
    break
  fi
  [ "$i" = 60 ] && fail "Services did not become ready. See logs/"
  sleep 2
done

log "============================ IncidentTwin ============================"
log "  Command Center UI : http://localhost:${FRONTEND_PORT}   (5090)"
log "  Backend API       : http://localhost:${BACKEND_PORT}/docs  (5091)"
log "  Demo app UI       : http://localhost:${APP_UI_PORT}      (5093)"
log "  Demo app API      : http://localhost:${APP_API_PORT}/health (5094)"
if [[ "$COCKROACH_HOST" =~ ^(localhost|127\.0\.0\.1|::1)$ ]]; then
  log "  CockroachDB UI    : http://localhost:8089"
else
  log "  CockroachDB       : ${COCKROACH_HOST}:${COCKROACH_PORT} (managed)"
fi
log "  Logs              : $ROOT/logs"
log ""
log "  Trigger an incident:  bash scripts/inject_incident.sh spike"
log "  Chaos-test agents  :  bash scripts/chaos_kill.sh"
log "  Stop everything   :  bash stop.sh"
log "======================================================================"
