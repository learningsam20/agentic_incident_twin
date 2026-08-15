# ==============================================================================
# Stage 1: Build Frontend (React + TypeScript + Vite)
# ==============================================================================
FROM node:20-alpine AS frontend-builder
WORKDIR /build/frontend

COPY frontend/package*.json ./
RUN npm ci

COPY frontend/ ./
RUN npm run build

# ==============================================================================
# Stage 2: Target Microservice Dependencies (checkout-api)
# ==============================================================================
FROM node:20-alpine AS target-app-builder
WORKDIR /build/app

COPY app/package*.json ./
RUN npm ci --omit=dev

# ==============================================================================
# Stage 3: Production Runtime
# ==============================================================================
FROM python:3.13-slim

# Install system dependencies & Node.js runtime for the target demo app
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    ca-certificates \
    nodejs \
    npm \
    procps \
    netcat-openbsd \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python backend dependencies
COPY backend/requirements.txt ./backend/
RUN pip install --no-cache-dir -r backend/requirements.txt

# Copy target microservice
COPY app/ ./app/
COPY --from=target-app-builder /build/app/node_modules ./app/node_modules/

# Copy built frontend static assets
COPY --from=frontend-builder /build/frontend/dist ./frontend/dist/

# Copy backend application source
COPY backend/ ./backend/
COPY scripts/ ./scripts/
COPY entrypoint.sh ./

RUN chmod +x entrypoint.sh scripts/*.sh

# Port 8080 (AWS App Runner / ECS container standard)
EXPOSE 8080 5093 5094

ENV PORT=8080 \
    BACKEND_PORT=8080 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/backend

ENTRYPOINT ["/app/entrypoint.sh"]
