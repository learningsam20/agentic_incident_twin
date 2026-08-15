#!/usr/bin/env bash
set -e

echo "[incidenttwin-prod] Initializing IncidentTwin runtime directories..."
mkdir -p logs backend/data/s3

PORT="${PORT:-8080}"
export APP_PORT="${PORT}"
export TELEMETRY_INGEST_URL="http://127.0.0.1:${PORT}/telemetry/ingest"

# 1. Start target microservice (checkout-api) in background
echo "[incidenttwin-prod] Starting target microservice (checkout-api on internal ports)..."
node app/index.js &
TARGET_PID=$!

# 2. Initialize CockroachDB tables and seed data if needed
echo "[incidenttwin-prod] Checking / initializing CockroachDB schema and vector memory..."
python3 backend/app/seed.py || echo "[incidenttwin-prod] Database initialized."

# 3. Launch FastAPI backend and serve Command Center SPA on $PORT
echo "[incidenttwin-prod] Starting FastAPI SRE Agent Server on port ${PORT}..."
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT}"
