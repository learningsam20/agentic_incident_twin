# 🏗️ IncidentTwin Technical & Deployment Architecture

> **IncidentTwin** is an autonomous, persistent Site Reliability Engineering (SRE) Command Center. It fuses **AWS Cloud Operations** (CloudWatch, EventBridge, Bedrock, S3) with **CockroachDB Cloud** (Distributed ACID Checkpointing, Hybrid Vector Search, CMDB Topology, and Managed MCP Server) to create an agentic swarm that never loses state, survives process crashes, and continuously learns from historical incident outcomes.

---

## 1. High-Level System Architecture

```mermaid
flowchart TD
    subgraph AWS_Cloud ["☁️ AWS Cloud & Target Environment"]
        App["🎯 Microservices (checkout-api, inventory, db)"]
        CW["📊 Amazon CloudWatch (p99 Latency & Error Alarms)"]
        EB["⚡ Amazon EventBridge (Incident Bus)"]
        Bedrock["🧠 Amazon Bedrock (Claude 3.5 Sonnet / Titan Embeddings)"]
        S3["📦 Amazon S3 (Post-Mortems & Log Artifacts)"]
    end

    subgraph External ["🌐 Enterprise ITSM"]
        SNOW["🎫 ServiceNow Table API (Live Incidents & CMDB)"]
    end

    subgraph CockroachDB_Layer ["🪳 CockroachDB Cloud (Durable State & Vector Memory)"]
        MCP["🔌 Managed CockroachDB Cloud MCP Server"]
        WState["💾 workflow_state (Transactional Step Checkpoints)"]
        CMDB["🗺️ cmdb_services (Dependency & Blast Radius Graph)"]
        VecMem["🧠 incident_memory & semantic_memory (Vector Index 1536d)"]
        Tix["📑 snow_tickets (Local ITSM Mirror & Reconciler)"]
        CIH["🩺 ci_health (Live Service Health Signals)"]
        AppRec["📜 approval_records (Human Overrides & Learning)"]
    end

    subgraph Agent_Swarm ["🤖 IncidentTwin Multi-Agent Engine (FastAPI + LangGraph)"]
        Detect["1. Detector Agent"]
        Context["2. Context Agent (MCP)"]
        Memory["3. Memory Agent (Hybrid RAG)"]
        Diag["4. Diagnosis Agent (Bedrock LLM)"]
        Approval["5. Approval Gateway (Durable Pause)"]
        Remed["6. Remediation & Validation Agent"]
    end

    subgraph UI ["💻 SRE Command Center (React + Vite + TypeScript)"]
        Feed["📋 Incident Feed & Search"]
        FlowMap["🗺️ React Flow Service Map"]
        Timeline["⏱️ Durable Agent Timeline"]
        Gateway["⚡ Human Approval Gateway Card"]
        MELT["📈 OTel MELT Stream (ECharts)"]
        Learning["📊 Learning & Avoidance Dashboard"]
        Chat["💬 Cockroach Query Chat (NL2SQL)"]
    end

    App -->|OTel Metrics/Logs| CW
    CW -->|Alarm Trigger| EB
    EB -->|Ingest Webhook| Detect
    SNOW <-->|Bidirectional Sync| Tix
    Tix --> Detect

    Detect -->|Create Workflow| WState
    WState --> Context
    Context <-->|Query CMDB Topology| MCP
    MCP <--> CMDB
    Context --> Memory
    Memory <-->|Vector L2 Search & Avoid FAILED| VecMem
    Memory <-->|Embeddings| Bedrock
    Memory --> Diag
    Diag <-->|SOP Synthesis| Bedrock
    Diag --> Approval
    Approval -->|Durable Checkpoint| WState
    Approval <-->|WebSocket Stream| Gateway

    Gateway -->|Operator Approve / Override| Remed
    Remed -->|Execute ccloud / SQL| App
    Remed -->|Validate Recovery| CW
    Remed -->|Write Outcome & Embedding| VecMem
    Remed -->|Archive Post-Mortem| S3
    Remed -->|Batch Resolve| Tix
    Remed -->|Update Health| CIH

    WState <-->|Live Checkpoints| Timeline
    CMDB <--> FlowMap
    VecMem <--> Learning
    CIH <--> FlowMap
```

---

## 2. The 6-Node Multi-Agent Swarm

IncidentTwin orchestrates a directed multi-agent graph with deterministic transactional checkpointing between every node.

```mermaid
sequenceDiagram
    autonumber
    actor Operator as 👤 Human SRE
    participant Detector as 🚨 Detector Agent
    participant CRDB as 🪳 CockroachDB Cloud
    participant Context as 🗺️ Context Agent (MCP)
    participant Memory as 🧠 Memory Agent (Vector RAG)
    participant Bedrock as ☁️ AWS Bedrock
    participant Remediation as 🛠️ Remediation Agent
    participant Telemetry as 📊 CloudWatch / OTel

    Note over Detector,Telemetry: Phase 1: Ingest & Topological Context
    Telemetry->>Detector: CloudWatch p99 Alarm / ServiceNow Trigger
    Detector->>CRDB: INSERT incidents & workflow_state ('RUNNING', 'context')
    Detector->>Context: Advance to Context Node
    Context->>CRDB: MCP query cmdb_services (upstream/downstream dependencies)
    CRDB-->>Context: Return Blast Radius: ['checkout-db', 'inventory-service', 'ledger-api']

    Note over Context,Bedrock: Phase 2: Hybrid Vector Memory Recall
    Context->>Memory: Advance to Memory Node
    Memory->>Bedrock: Embed symptom description (1536-dim vector)
    Bedrock-->>Memory: Vector Embedding
    Memory->>CRDB: Vector L2 Search (<->) WHERE service_id = $1 AND outcome != 'FAILED'
    CRDB-->>Memory: Historical SUCCESS: Runbook SOP-009 | FAILED: ECS task restart (avoided)

    Note over Memory,Operator: Phase 3: Diagnosis & Human Approval Gateway
    Memory->>Bedrock: Synthesize Diagnosis + Select Recommended SOP
    Bedrock-->>CRDB: Checkpoint 'WAITING_APPROVAL' with recommended remediation script
    CRDB->>Operator: Broadcast WebSocket approval_request
    Operator->>CRDB: POST /api/workflows/{id}/approve (cascade=True)

    Note over Operator,CRDB: Phase 4: Remediation, Metric Validation & Learning Writeback
    CRDB->>Remediation: Resume from checkpoint ('remediation')
    Remediation->>CRDB: Execute database capacity remediation
    loop 3 Validation Iterations
        Remediation->>Telemetry: Validate p99 latency < alarm threshold
        Telemetry-->>Remediation: Metric within SLA (PASSED)
    end
    Remediation->>CRDB: INSERT INTO incident_memory (outcome='SUCCESS', embedding)
    Remediation->>CRDB: Batch UPDATE related incidents to 'RESOLVED'
    Remediation->>CRDB: UPSERT ci_health ('HEALTHY')
    Remediation->>CRDB: Checkpoint workflow_state ('COMPLETED', 'done')
```

---

## 3. CockroachDB Data Model & Vector Schema

All transactional state, semantic vectors, CMDB topology, and ITSM mirrors reside in a unified CockroachDB cluster.

```sql
-- Enable distributed vector indexing
SET CLUSTER SETTING feature.vector_index.enabled = true;

-- 1. Incidents Table (System of Record)
CREATE TABLE incidents (
    incident_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    service_id STRING NOT NULL,
    status STRING NOT NULL DEFAULT 'DETECTED',  -- DETECTED, RUNNING, WAITING_APPROVAL, REMEDIATING, RESOLVED, FAILED, REJECTED
    severity STRING NOT NULL DEFAULT 'SEV2',    -- SEV1, SEV2, SEV3
    symptom_description STRING,
    source STRING DEFAULT 'cloudwatch',         -- cloudwatch, servicenow, synthetic
    external_ref STRING,                        -- ServiceNow Ticket Number (INC0010001)
    inc_num STRING,
    resolution_script STRING,
    resolution_note STRING,
    created_at TIMESTAMPTZ DEFAULT now(),
    resolved_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ DEFAULT now()
);

-- 2. Durable Workflow Checkpoints (LangGraph State)
CREATE TABLE workflow_state (
    workflow_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id UUID REFERENCES incidents(incident_id),
    current_node STRING NOT NULL DEFAULT 'context', -- context, memory, diagnosis, approval, remediation, done
    status STRING NOT NULL DEFAULT 'RUNNING',       -- RUNNING, WAITING_APPROVAL, RESUMED, COMPLETED, FAILED, REJECTED
    agent_payload JSONB NOT NULL DEFAULT '{}',      -- Full step input/output context & telemetry
    last_updated TIMESTAMPTZ DEFAULT now()
);

-- 3. CMDB Service Graph (Topology & Blast Radius)
CREATE TABLE cmdb_services (
    service_id STRING PRIMARY KEY,
    team_owner STRING NOT NULL,
    tier STRING DEFAULT 'tier-1',
    dependencies JSONB NOT NULL DEFAULT '{"upstream":[], "downstream":[]}'
);

-- 4. Episodic Incident Vector Memory (Hybrid RAG)
CREATE TABLE incident_memory (
    memory_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id UUID REFERENCES incidents(incident_id),
    service_id STRING NOT NULL,
    symptom_description STRING NOT NULL,
    resolution_script STRING,
    outcome STRING NOT NULL, -- 'SUCCESS' or 'FAILED'
    rationale STRING,
    embedding VECTOR(1536),  -- 1536-dim Bedrock Titan / OpenAI embedding
    created_at TIMESTAMPTZ DEFAULT now(),
    VECTOR INDEX (embedding vector_l2_ops)
);

-- 5. Semantic Memory & Learned Rules
CREATE TABLE semantic_memory (
    fact_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    service_id STRING,
    fact STRING NOT NULL,
    category STRING NOT NULL,
    rationale STRING,
    confidence FLOAT8 DEFAULT 0.95,
    source_incident UUID REFERENCES incidents(incident_id),
    embedding VECTOR(1536),
    created_at TIMESTAMPTZ DEFAULT now(),
    VECTOR INDEX (embedding vector_l2_ops)
);

-- 6. Knowledge Base & Runbooks (SOPs)
CREATE TABLE knowledge_base (
    kb_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    category STRING NOT NULL, -- runbook, sop, kb
    title STRING NOT NULL,
    content STRING NOT NULL,
    service_id STRING,
    tags STRING[],
    script STRING,
    embedding VECTOR(1536),
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now(),
    VECTOR INDEX (embedding vector_l2_ops)
);

-- 7. ServiceNow Mirror & Reconciler
CREATE TABLE snow_tickets (
    sys_id STRING PRIMARY KEY,
    ticket_number STRING NOT NULL,
    service_id STRING NOT NULL,
    short_description STRING NOT NULL,
    description STRING,
    state STRING NOT NULL DEFAULT 'new',
    severity STRING NOT NULL DEFAULT 'SEV2',
    priority STRING NOT NULL DEFAULT 'P2',
    assignment_group STRING DEFAULT 'sre-ops',
    pushed BOOLEAN DEFAULT false,
    work_notes STRING,
    root_cause STRING,
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);

-- 8. Configuration Item Health Signals
CREATE TABLE ci_health (
    service_id STRING PRIMARY KEY,
    status STRING NOT NULL DEFAULT 'HEALTHY', -- HEALTHY, DEGRADED, UNHEALTHY
    detail STRING,
    checked_at TIMESTAMPTZ DEFAULT now()
);
```

---

## 4. Crash-Resilience & Chaos Testing Architecture

Traditional in-memory agents lose their entire call stack and conversation memory if their container crashes or is killed by Kubernetes OOM. IncidentTwin solves this with **Zero-Loss Durable Checkpointing**:

```mermaid
graph TD
    subgraph Agent_Lifecycle ["Agent Worker Lifecycle"]
        Start["Agent Node Execution"] --> Step["Execute Step (e.g. Diagnosis)"]
        Step --> ACID["🪳 Atomic CockroachDB Checkpoint\nUPDATE workflow_state SET current_node='approval'"]
        ACID --> Pause["Workflow Pauses: WAITING_APPROVAL"]
        
        Pause -.->|🔥 CHAOS EVENT: kill -9 worker_pid| Crash["💥 Worker Process Dies"]
        Crash --> Respawn["🚀 Supervisor / Auto-Restart Container"]
        Respawn --> Resume["📥 Worker reads workflow_state\nWHERE status IN ('RUNNING','WAITING_APPROVAL','RESUMED')"]
        Resume --> Restore["⚡ State Restored: Resumes exactly at approval node"]
    end
```

### Chaos Verification Flow:
1. Trigger an incident: `bash scripts/inject_incident.sh spike`
2. Workflow advances to the **Approval Gateway** and pauses in CockroachDB.
3. Run `bash scripts/chaos_kill.sh` to hard-kill the agent with `kill -9`.
4. The worker reboots instantly, connects to CockroachDB, reads the checkpoint, and accepts human approval with zero lost state.

---

## 5. Enterprise Deployment Topology

```mermaid
flowchart LR
    subgraph AWS_VPC ["AWS Virtual Private Cloud (ap-south-1)"]
        subgraph Public_Subnet ["Public Subnet / CloudFront"]
            ALB["AWS Application Load Balancer"]
        end
        
        subgraph App_Subnet ["ECS Fargate / Private Subnet"]
            UIContainer["Frontend UI\n(React 18 + Vite)\nPort :5090"]
            BackendContainer["Agent Backend\n(FastAPI + Python)\nPort :5091"]
            TargetApp["Demo App\n(checkout-api)\nPort :5093 / :5094"]
        end

        subgraph AWS_Services ["Managed AWS Services"]
            BedrockService["Amazon Bedrock\n(Claude 3.5 Sonnet)"]
            CWService["Amazon CloudWatch\n(Alarms & Telemetry)"]
            S3Service["Amazon S3\n(Post-Mortem Storage)"]
        end
    end

    subgraph CockroachCloud ["CockroachDB Cloud (Serverless / Dedicated)"]
        CRCluster["Multi-Region CockroachDB Cluster\nurban-queen-32064.j77.aws-ap-south-1\nPort 26257 (SSL require)"]
        CR_MCP["Managed CockroachDB MCP Server\n(CMDB & Schema Discovery)"]
    end

    ALB --> UIContainer
    ALB --> BackendContainer
    BackendContainer --> CRCluster
    BackendContainer --> CR_MCP
    BackendContainer --> BedrockService
    BackendContainer --> CWService
    BackendContainer --> S3Service
    TargetApp --> BackendContainer
```

---

## 6. AWS 1-Click Deployment Options

### Where Do We Deploy on AWS?

IncidentTwin is packaged into a production multi-stage container image (`Dockerfile`) that runs the FastAPI agent backend, built React 18 SPA Command Center, and target demo microservice together.

| AWS Target | Recommended For | Cost & Operational Profile | How to Deploy |
| :--- | :--- | :--- | :--- |
| **🚀 AWS App Runner** *(Recommended)* | Hackathon demo, staging, fast production | Fully managed container service, automated public HTTPS endpoint, auto-scaling, no manual VPC/ALB overhead. | `bash scripts/deploy_aws.sh` |
| **🏢 AWS ECS Fargate** | Enterprise production | Serverless containers in private VPC subnets behind an Application Load Balancer with fine-grained IAM roles. | `aws cloudformation deploy --template-file aws/cloudformation.yml` |
| **💡 AWS Lightsail Containers** | Low-cost dev/demo | Predictable flat-rate container hosting with public HTTPS URL. | `aws lightsail push-container-image` |

### 1-Click Deployment Execution:
```bash
# 1. Configure AWS credentials and .env CockroachDB credentials
aws configure

# 2. Run the 1-click deployment script
bash scripts/deploy_aws.sh
```
The script automatically:
1. Creates the Amazon ECR repository `incidenttwin-app`.
2. Builds the multi-stage production Docker container.
3. Authenticates and pushes the image to ECR.
4. Provisions or updates the **AWS App Runner** service with environment variables and outputs the public live HTTPS URL.

