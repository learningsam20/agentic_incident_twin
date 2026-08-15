# 🪳 IncidentTwin: Autonomous Agentic SRE Command Center

<div align="center">

![Agentic SRE](https://img.shields.io/badge/Agentic_AI-Autonomous_SRE_Agent_Swarm-6933FF?style=for-the-badge&logo=cockroachlabs&logoColor=white)
![CockroachDB](https://img.shields.io/badge/CockroachDB_Cloud-Durable_Agent_State_%26_Vector_Memory-6933FF?style=for-the-badge&logo=cockroachlabs&logoColor=white)
![AWS Bedrock](https://img.shields.io/badge/Amazon_Bedrock-Multi--Agent_Foundation_Models-FF9900?style=for-the-badge&logo=amazonaws&logoColor=white)
![AWS App Runner](https://img.shields.io/badge/AWS_App_Runner-Live_Production_HTTPS-527FFF?style=for-the-badge&logo=amazonaws&logoColor=white)
![FastAPI LangGraph](https://img.shields.io/badge/FastAPI-LangGraph_Agent_Orchestrator-009688?style=for-the-badge&logo=fastapi&logoColor=white)

### 🌐 Live Production Application
# 👉 **[Live Demo Application](https://xpv9fgm2cc.us-east-1.awsapprunner.com)** 👈

🎬 **[Watch YouTube Video Demo](https://youtu.be/kwHQFXjggWY)** • 📊 **[Executive Presentation (PDF)](docs/IncidentTwin_Presentation.pdf)** • 🛠️ **[Developer Setup Guide](docs/setup.md)** • 🏗️ **[Architecture Guide](docs/architecture.md)**

</div>

---

## ⚡ Executive Overview

**IncidentTwin** is an autonomous, crash-resilient Site Reliability Engineering (SRE) Agent Command Center powered by **CockroachDB Cloud** and **AWS**. It combines high-frequency OpenTelemetry stream ingestion, an autonomous multi-agent swarm orchestrator on **Amazon Bedrock Foundation Models**, and atomic state checkpointing on CockroachDB to diagnose, mitigate, and resolve microservice outages in **under 30 seconds**.

### 🌟 Key Features at a Glance

| Feature | Description | CockroachDB & AWS Capability |
| :--- | :--- | :--- |
| **🛡️ Zero-Loss Durable Agent State** | Agent execution state is atomically checkpointed after every node. Hard-killing the agent process (`kill -9`) causes **zero data loss**; the restarted worker agent resumes seamlessly. | **CockroachDB ACID Checkpoints** (`workflow_state`) |
| **🧠 Failure-Aware Hybrid Vector RAG** | Vectorizes metric anomalies with Amazon Bedrock embeddings. Searches historical post-mortems via `<->` L2 distance and **actively filters out failed agent actions**. | **Distributed Vector Indexing** (`VECTOR(1536)`) |
| **🗺️ Real-Time CMDB Blast Radius** | Discovers upstream/downstream service dependencies and visualizes cascade impacts on an interactive topological agent map. | **Managed CockroachDB MCP Server** (`cmdb_services`) |
| **⚡ 1-Click Human Approval Gateway** | Human operators review synthesized diagnoses, confidence scores, and executable runbooks with optional command override and blast-radius cascade resolution. | **Transactional Human Gateway** (`approval_records`) |
| **📈 Live OTel MELT Correlation** | Ingests OpenTelemetry Metrics, Events, Logs, and Traces into live Apache ECharts time-series graphs synchronized with incident windows. | **CloudWatch / OpenTelemetry Stream** (`metric_samples`) |
| **🎫 Enterprise ServiceNow Ingest** | Bidirectionally mirrors ServiceNow incidents with automatic Configuration Item name normalization and async batch resolution. | **ServiceNow Table API & Local Mirror** (`snow_tickets`) |
| **📊 Continuous Agent Learning Dashboard** | Visualizes agent evolution, success vs. failure ratios, historical runbook efficacy, and natural language vector memory recall. | **Agent Memory Learning Engine** (`incident_memory`) |

---

## 🤖 Multi-Agent Swarm System Directory

IncidentTwin coordinates specialized autonomous AI agents, each handling a dedicated phase of incident triage and remediation:

| Agent Name | Architectural Role | Core Function & Responsibility | Tooling & Infrastructure |
| :--- | :--- | :--- | :--- |
| **🚨 Anomaly Detector Agent** | Signal Ingestion & Triage | Continuously ingests high-frequency OpenTelemetry MELT telemetry and CloudWatch alarms; detects statistical anomalies and maps initial blast radius. | Amazon CloudWatch, OpenTelemetry Ingestion API |
| **🗺️ Context & Topology Agent** | Dependency Graph Isolation | Traverses upstream/downstream CMDB dependency graphs stored in CockroachDB to isolate bottleneck microservices, database clusters, and downstream cascade risks. | CockroachDB `cmdb_services`, Managed MCP Server |
| **🧠 Memory & SOP Agent** | Semantic Vector Runbook Recall | Performs 1536-dimensional hybrid vector search over historical incident post-mortems and SOP runbooks while actively filtering out historically failed remediation paths. | CockroachDB `incident_memory` (`pgvector`), Amazon Bedrock Embeddings |
| **🛠️ Diagnosis & Mitigator Agent** | Remediation Synthesis & Gate | Synthesizes root-cause hypotheses with Bedrock foundation models, formulates executable mitigation SQL/commands, and pauses at the Human Approval Gateway. | Amazon Bedrock AI Core, `approval_records` Transactional Gateway |
| **📝 Post-Mortem Learner Agent** | Institutional Memory & Writeback | Validates telemetry recovery against SLA thresholds post-remediation, writes automated post-mortems to Amazon S3, and commits new learned vector rules to CockroachDB. | CockroachDB `incident_memory` Writeback, Amazon S3 Storage |
| **💬 NL2SQL Query Agent** | Conversational SRE Assistant | Natural language interface allowing SREs to inspect live CockroachDB telemetry, incident history, and database internal metrics using conversational SQL queries. | Schema Introspection Engine, Amazon Bedrock |

---

## 📸 Visual Tour & Application Gallery

### 1. Active Incident Command Center
> *Real-time topological blast radius map (`React Flow`), durable 6-node LangGraph agent execution timeline, live OpenTelemetry MELT stream (`Apache ECharts`), and the 1-click Human Approval Gateway.*

<div align="center">
  <img src="docs/assets/command_center.png" alt="IncidentTwin SRE Command Center" width="950" style="border-radius: 8px; border: 1px solid #2a303c; box-shadow: 0 4px 20px rgba(0,0,0,0.5);" />
</div>

---

### 2. Enterprise ServiceNow Synchronizer & 1-Click Ingest
> *Bidirectional integration with ServiceNow Table API. Displays active enterprise incidents with normalized Configuration Items and direct 1-click remediation triggers.*

<div align="center">
  <img src="docs/assets/servicenow_inbox.png" alt="ServiceNow Inbox" width="950" style="border-radius: 8px; border: 1px solid #2a303c; box-shadow: 0 4px 20px rgba(0,0,0,0.5);" />
</div>

---

### 3. Continuous Agent Learning & Failure Avoidance Dashboard
> *Visualizes historical outcomes written back to CockroachDB vector memory (`incident_memory`), learned agent rules with natural language rationale, and semantic vector recall.*

<div align="center">
  <img src="docs/assets/learning_dashboard.png" alt="Learning & Memory Dashboard" width="950" style="border-radius: 8px; border: 1px solid #2a303c; box-shadow: 0 4px 20px rgba(0,0,0,0.5);" />
</div>

---

### 4. Enterprise SRE Knowledge Base & SOP Runbooks
> *Centralized vector index over standard operating procedures, architectural best practices, and database runbooks mapped to CMDB service tiers.*

<div align="center">
  <img src="docs/assets/knowledge_base.png" alt="Knowledge Base & SOPs" width="950" style="border-radius: 8px; border: 1px solid #2a303c; box-shadow: 0 4px 20px rgba(0,0,0,0.5);" />
</div>

---

### 5. Natural Language Cockroach Query Agent (NL2SQL)
> *Interactive conversational agent interface that translates human SRE queries into precise, validated CockroachDB SQL queries using schema introspection.*

<div align="center">
  <img src="docs/assets/cockroach_query_agent.png" alt="Cockroach Query Agent" width="950" style="border-radius: 8px; border: 1px solid #2a303c; box-shadow: 0 4px 20px rgba(0,0,0,0.5);" />
</div>

---

### 6. Interactive Documentation & Help Center
> *In-app guides, cloud integrations directory, step-by-step how-to tutorials, and searchable FAQ.*

<div align="center">
  <img src="docs/assets/help_page.png" alt="Help & Documentation Center" width="950" style="border-radius: 8px; border: 1px solid #2a303c; box-shadow: 0 4px 20px rgba(0,0,0,0.5);" />
</div>

---

## 🏛️ Technical & Multi-Agent Architecture

IncidentTwin coordinates a directed multi-agent graph with deterministic transactional checkpointing between every node:

```mermaid
flowchart TD
    subgraph Ingest ["🚨 Ingestion & Triggers"]
        CW["Amazon CloudWatch\np99 Latency Alarm"] --> Detect["1. Detector Agent"]
        SNOW["ServiceNow\nTable API"] --> Detect
    end

    subgraph Memory_Layer ["🪳 CockroachDB Cloud (Durable State & Vector Memory)"]
        WState[("workflow_state\nACID Checkpoints")]
        CMDB[("cmdb_services\nTopology Graph")]
        Vectors[("incident_memory\n1536d Vector Index")]
        MCP["Managed MCP Server"]
    end

    subgraph Engine ["🤖 6-Node LangGraph Swarm (FastAPI)"]
        Detect -->|Checkpoint| WState
        WState --> Context["2. Context Agent"]
        Context <-->|Query Blast Radius| MCP
        MCP <--> CMDB
        Context --> Memory["3. Memory Agent"]
        Memory <-->|Vector L2 Search\nFilter out FAILED| Vectors
        Memory --> Diag["4. Diagnosis Agent"]
        Diag <-->|SOP Synthesis| Bedrock["Amazon Bedrock\nFoundation Models"]
        Diag --> Approval["5. Approval Gateway\n(Durable Pause)"]
        Approval -->|Operator Action| Remed["6. Remediation &\nValidation Agent"]
        Remed -->|Write Outcome & Embedding| Vectors
        Remed -->|Validate SLA| CW
    end

    subgraph Frontend ["💻 Command Center UI (:5090)"]
        Approval <-->|WebSocket| UI_Gateway["Human Approval Card"]
        CMDB <--> UI_Map["React Flow Impact Map"]
        WState <--> UI_Timeline["Durable Agent Timeline"]
        Vectors <--> UI_Learn["Learning Dashboard"]
    end
```

---

## ☁️ Cloud Deployment Topology

The entire application runs on AWS and connects to CockroachDB Multi-Region Cloud:

```mermaid
flowchart LR
    subgraph Clients ["👥 SRE Operators & Telemetry Sources"]
        Browser["🌐 SRE Web Browser\n(HTTPS / WebSockets)"]
        Microservices["🎯 Target Microservices\n(checkout-api, inventory)"]
    end

    subgraph AWS_Cloud ["☁️ AWS Cloud Infrastructure (us-east-1)"]
        ECR["📦 Amazon ECR\n(Private incidenttwin-app:latest)"]
        AppRunner["🚀 AWS App Runner Service\n(FastAPI Backend + React 18 SPA)\nPort :8080 | HTTPS Managed TLS"]
        BedrockService["🧠 Amazon Bedrock\n(Foundation Models & Titan)"]
        CWService["📊 Amazon CloudWatch\n(Metrics & EventBridge)"]
        S3Service["📦 Amazon S3\n(Post-Mortem Storage)"]
    end

    subgraph CockroachCloud ["🪳 CockroachDB Cloud (Serverless / Dedicated)"]
        CRCluster["Multi-Region CockroachDB Cluster\n(Distributed SQL + Raft Consensus)\nPort 26257 (SSL require)"]
        PGVector["Native pgvector Index\n(1536-dim Embedding Memory)"]
    end

    subgraph ITSM ["🏢 Enterprise Integrations"]
        ServiceNowAPI["🎫 ServiceNow REST API v2\n(Table Incident Ingestion)"]
    end

    Browser <-->|HTTPS / WSS| AppRunner
    Microservices -->|OTel Telemetry| AppRunner
    ECR -->|Deploy Container| AppRunner
    AppRunner <--> BedrockService
    AppRunner <--> CWService
    AppRunner --> S3Service
    AppRunner <--> CRCluster
    CRCluster --- PGVector
    AppRunner <--> ServiceNowAPI
```

> 📖 **For detailed architecture specifications and deployment variations (including ECS Fargate CloudFormation templates), see [`docs/architecture.md`](docs/architecture.md).**

---

## 🚀 Quick Start in 60 Seconds

### 1. Clone & Configure
```bash
git clone https://github.com/learningsam20/agentic_incident_twin.git
cd agentic_incident_twin
cp .env.example .env
```
Ensure your `.env` contains your CockroachDB connection string and AWS Bedrock credentials.

### 2. Start Stack Locally
```bash
bash scripts/start.sh
```
This single script initializes database schemas, seeds vector memory and runbooks, and starts the frontend and backend servers.

To stop the stack:
```bash
bash scripts/stop.sh
```

---

## ☁️ 1-Click AWS Deployment

Deploy the entire IncidentTwin full-stack application (FastAPI + React Command Center + Demo Microservice + CockroachDB Vector Memory) to **AWS App Runner**:

```bash
# 1. Authenticate with AWS CLI
aws configure

# 2. Run the 1-click deployment script
bash scripts/deploy.sh
```

**What the script does automatically**:
1. Creates an Amazon ECR container repository (`incidenttwin-app`).
2. Builds the hardened multi-stage production container image (`Dockerfile`).
3. Pushes the image to Amazon ECR.
4. Provisions or updates the **AWS App Runner** service with environment variables, health checks, auto-scaling, and outputs the live public HTTPS endpoint: **`https://xpv9fgm2cc.us-east-1.awsapprunner.com`**.

> 📖 **For complete step-by-step setup, Docker instructions, and ECS CloudFormation deployments, see [`docs/setup.md`](docs/setup.md).**

---

## 🌐 Local Development Port Directory

| Component | URL | Purpose |
| :--- | :--- | :--- |
| **SRE Command Center** | [http://localhost:5090](http://localhost:5090) | Interactive Incident Feed, Service Map, Timeline, and Approval Gateway |
| **Backend REST & WS API** | [http://localhost:5091/docs](http://localhost:5091/docs) | FastAPI OpenAPI Documentation, Telemetry Ingestion, and WebSockets |
| **Demo Target App UI** | [http://localhost:5093](http://localhost:5093) | Live E-Commerce Storefront (`checkout-api`) |
| **Demo Target App API** | [http://localhost:5094/health](http://localhost:5094/health) | Target Microservice Health & Checkout Endpoint |
| **CockroachDB Cloud** | Managed Cloud Cluster | Multi-Region Distributed SQL & Vector Database |

---

## 🧪 Chaos Testing & Resilience Verification

### 1. Trigger an Incident
Inject a synthetic CloudWatch latency spike into `checkout-api`:
```bash
bash scripts/inject_incident.sh spike
```
Observe the **Service Impact Map** turn red and the **Durable Agent Timeline** step through diagnosis to the **Human Approval Gateway**.

### 2. Chaos Hard-Kill Test
Kill the agent process while a workflow is waiting for approval:
```bash
bash scripts/chaos_kill.sh
```
The agent container restarts, queries CockroachDB for `status = 'WAITING_APPROVAL'`, and restores the interactive gateway instantly without lost state.

### 3. Approve & Auto-Remediate
Click **`[APPROVE & also resolve related]`** in the UI:
1. Executes database remediation (`ccloud` / SQL).
2. Validates latency against CloudWatch SLA thresholds.
3. Automatically cascade-resolves related open incidents and syncs ServiceNow.
4. Writes the successful outcome back to CockroachDB vector memory.

---

## 🧰 Technology Stack

- **Database & Memory**: [CockroachDB Cloud](https://www.cockroachlabs.com/) (Distributed SQL, Vector Indexing `pgvector` compatible, ACID Transactions, Managed MCP Server)
- **AI Reasoning & Embeddings**: [Amazon Bedrock](https://aws.amazon.com/bedrock/) (Foundation Models, Titan Embeddings 1536-dim)
- **Backend Orchestrator**: Python 3.13, [FastAPI](https://fastapi.tiangolo.com/), [asyncpg](https://github.com/MagicStack/asyncpg), LangGraph
- **Frontend Command Center**: React 18, TypeScript, [Vite](https://vitejs.dev/), [React Flow](https://reactflow.dev/), [Apache ECharts](https://echarts.apache.org/), [Zustand](https://github.com/pmndrs/zustand)
- **Observability & ITSM**: OpenTelemetry (MELT), AWS CloudWatch, ServiceNow Table API

---

## 📄 License
Released under the **MIT License**.
