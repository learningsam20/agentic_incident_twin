# 🛠️ IncidentTwin Developer Setup & Deployment Guide

Welcome to the **IncidentTwin** setup guide. This document provides step-by-step instructions for running IncidentTwin locally for development, running with Docker, and deploying to production on **AWS** and **CockroachDB Cloud**.

---

## 📋 Table of Contents

1. [Prerequisites](#1-prerequisites)
2. [Environment Configuration (`.env`)](#2-environment-configuration-env)
3. [Local Development Setup](#3-local-development-setup)
   - [Database Seeding](#31-seed-cockroachdb-schema--sop-vectors)
   - [FastAPI Backend Service](#32-start-fastapi-backend-orchestrator)
   - [React 18 Frontend Command Center](#33-start-react-frontend-ui)
   - [Target Microservice (Demo App)](#34-start-target-microservice)
4. [Running Locally with Docker (Recommended)](#4-running-locally-with-docker-recommended)
5. [Chaos Simulation & Live Testing](#5-chaos-simulation--live-testing)
6. [1-Click AWS App Runner Deployment](#6-1-click-aws-app-runner-deployment)
7. [Enterprise AWS ECS Fargate Deployment](#7-enterprise-aws-ecs-fargate-deployment)
8. [Troubleshooting & FAQs](#8-troubleshooting--faqs)

---

## 1. Prerequisites

Ensure the following tools are installed on your workstation:

* **Docker** (Docker Desktop, OrbStack, or Colima)
* **Python 3.11+** (Python 3.13 recommended) with `pip`
* **Node.js 18+** & `npm`
* **AWS CLI v2** configured with valid credentials (`aws configure`)
* **CockroachDB Cloud Account** (Serverless cluster with `pgvector` support) or local CockroachDB container

---

## 2. Environment Configuration (`.env`)

Create a `.env` file in the root directory (or copy `.env.example`):

```bash
cp .env.example .env
```

Populate your credentials:

```ini
# CockroachDB Cloud Connection
COCKROACH_HOST=your-cluster.j77.aws-ap-south-1.cockroachlabs.cloud
COCKROACH_PORT=26257
COCKROACH_USER=incident_user
COCKROACH_PASSWORD=your_secure_password
COCKROACH_DB=incidenttwin
COCKROACH_SSLMODE=require

# AWS Configuration & Amazon Bedrock
AWS_REGION=us-east-1
AWS_ACCESS_KEY_ID=AKIA...
AWS_SECRET_ACCESS_KEY=...
BEDROCK_MODEL_ID=anthropic.claude-3-5-sonnet-20240620-v1

# Target Microservice & Telemetry Ports
PORT=5091
VITE_API_URL=http://localhost:5091
TARGET_APP_PORT=5093
TELEMETRY_INGEST_URL=http://localhost:5091/telemetry/ingest

# ServiceNow Integration (Optional - Simulated by default)
SERVICENOW_INSTANCE=
SERVICENOW_USER=
SERVICENOW_PASSWORD=
SIMULATE_SERVICENOW=true
```

---

## 3. Local Development Setup

### 3.1 Seed CockroachDB Schema & SOP Vectors

Initialize all database tables (CMDB, workflow state checkpoints, pgvector SOP runbooks, health metrics):

```bash
# Install backend dependencies
python3 -m pip install -r backend/requirements.txt

# Run database schema migration and SOP vector embedding seed
python3 backend/app/seed.py
```

### 3.2 Start FastAPI Backend Orchestrator

Run the asynchronous LangGraph multi-agent backend on port `5091`:

```bash
cd backend
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 5091 --reload
```
* Interactive Swagger Docs: `http://localhost:5091/docs`
* Health Check: `http://localhost:5091/api/health`

### 3.3 Start React Frontend UI

In a separate terminal, launch the React 18 + Vite Command Center on port `5090`:

```bash
cd frontend
npm install
npm run dev -- --port 5090
```
* Open your browser: `http://localhost:5090`

### 3.4 Start Target Microservice

Launch the demo e-commerce `checkout-api` microservice generating live OpenTelemetry telemetry:

```bash
cd app
npm install
npm start
```
* Microservice runs on: `http://localhost:5093`

---

## 4. Running Locally with Docker (Recommended)

IncidentTwin is packaged into a unified multi-stage container that builds the React frontend, sets up the Python FastAPI backend, runs the demo microservice, and automatically runs CockroachDB migrations.

### 4.1 Build the Production Container

```bash
docker build -t incidenttwin-app:local .
```

### 4.2 Run Container with Environment Variables

```bash
docker run -d \
  --name incidenttwin \
  -p 8080:8080 \
  --env-file .env \
  incidenttwin-app:local
```

### 4.3 Access the Unified Application

* 🌐 **SRE Command Center & API**: `http://localhost:8080`
* 📑 **Interactive OpenAPI Docs**: `http://localhost:8080/docs`
* 🩺 **Health Check**: `http://localhost:8080/api/health`

### 4.4 View Logs & Stop Container

```bash
# Stream runtime logs
docker logs -f incidenttwin

# Stop and remove container
docker stop incidenttwin && docker rm incidenttwin
```

---

## 5. Chaos Simulation & Live Testing

IncidentTwin includes a built-in chaos engine to test multi-agent diagnosis and state recovery under pressure:

### Inject Latency Spike / DB Starvation:
```bash
# Inject connection pool spike into target microservice
bash scripts/inject_incident.sh spike

# Inject database downtime partition
bash scripts/inject_incident.sh db_down
```

### Test Zero-Loss Worker Recovery (Chaos Kill):
```bash
# Kill the running agent worker mid-investigation (kill -9)
bash scripts/chaos_kill.sh
```
* **Expected Outcome**: The worker restarts, reads `workflow_state` from CockroachDB, and resumes the exact LangGraph execution node with **0 lost context**.

---

## 6. 1-Click AWS App Runner Deployment

Deploy the entire production stack (FastAPI backend + React SPA + CockroachDB connection) to AWS with a single command:

```bash
# Execute 1-click deployment script
bash scripts/deploy.sh
# or
bash scripts/deploy_aws.sh
```

### What `scripts/deploy.sh` Does Automatically:
1. Verifies AWS CLI authentication and environment variables.
2. Creates the private Amazon ECR repository `incidenttwin-app`.
3. Builds the `linux/amd64` multi-stage production Docker container.
4. Pushes versioned image tags to Amazon ECR.
5. Provisions or updates the **AWS App Runner** service with managed TLS, auto-scaling, and health checks.
6. Outputs the live public HTTPS endpoint: **`https://xpv9fgm2cc.us-east-1.awsapprunner.com`**.

---

## 7. Enterprise AWS ECS Fargate Deployment

For enterprise organizations requiring VPC private subnet isolation behind an Application Load Balancer (ALB):

```bash
# Deploy ECS Fargate Stack via CloudFormation
aws cloudformation deploy \
  --template-file aws/cloudformation.yml \
  --stack-name incidenttwin-production \
  --parameter-overrides \
      EcrImageUri=426084279197.dkr.ecr.us-east-1.amazonaws.com/incidenttwin-app:latest \
      CockroachHost=$COCKROACH_HOST \
      CockroachPassword=$COCKROACH_PASSWORD \
  --capabilities CAPABILITY_IAM
```

---

## 8. Troubleshooting & FAQs

### Q: Why did App Runner show `Invalid Access Role`?
* **Solution**: Ensure your App Runner service uses an IAM role with `AWSAppRunnerServicePolicyForECRAccess` attached and `build.apprunner.amazonaws.com` in its trust policy (e.g., `AppRunnerECRAccessRole`).

### Q: How do I configure Amazon Bedrock foundation models?
* **Solution**: Ensure model access for your chosen Bedrock model (e.g. `anthropic.claude-3-5-sonnet-20240620-v1` or Amazon Nova) is enabled in your AWS Bedrock console under **Model Access (us-east-1)**.

### Q: Can I run without an active ServiceNow instance?
* **Solution**: Yes! Leave `SIMULATE_SERVICENOW=true` in `.env`. The built-in in-memory mock engine provides full bidirectional ITSM sync for testing.

---

## 📚 Related Documentation
* [Technical & Cloud Architecture](architecture.md)
* [Executive Presentation (PDF)](IncidentTwin_Presentation.pdf)
