# specification.md: IncidentTwin

## 1. Product Overview
**IncidentTwin** is an autonomous, persistent Site Reliability Engineering (SRE) Command Center. It detects production incidents, maps the blast radius, semantically retrieves historical resolutions, proposes fixes, awaits human approval, and executes remediations. Crucially, its memory and workflow state are backed by **CockroachDB**, allowing it to survive worker crashes, learn from past failures, and execute multi-step operations flawlessly. 

This project proves that durable, distributed state makes the difference between an AI "chatbot" and an enterprise-grade agent.

---

## 2. Architecture & Technology Stack

### 2.1. Infrastructure (AWS)
*   **Compute:** **AWS ECS Fargate** or **AWS Lambda** (hosts the agent workers and the target application).
*   **Intelligence:** **Amazon Bedrock** (Claude 3.5 Sonnet) for agentic reasoning and LangGraph orchestration.
*   **Storage (Artifacts):** **Amazon S3** (stores raw incident post-mortems, large log dumps, and policy documents).
*   **Eventing:** **Amazon EventBridge** (triggers incident workflows).
*   **Trace Visualization:** **AWS X-Ray** or **Jaeger** (for visualizing OpenTelemetry traces).

### 2.2. Persistent Memory Layer (CockroachDB)
*   **CockroachDB Cloud Managed MCP Server:** Provides the Bedrock agents secure, read-only access to query live incident state, CMDB mappings, and historical telemetry.
*   **Distributed Vector Indexing:** Stores embeddings of past incident reports and SOPs. Used to semantically match a new incident's MELT signature to historical resolutions. 
*   **Agent Skills Repo:** Equips the agent with pre-built SQL tools to safely query schema, operationalize runbooks, and validate database health.
*   **ccloud CLI:** Used by the "Execution Agent" to run database-level remediations safely.

### 2.3. Frontend App
*   **Framework:** React + TypeScript + Vite.
*   **State Management:** Zustand (for live state) + TanStack Query.
*   **Visualizations:** React Flow (for Service Map & Agent Workflow Graph), Apache ECharts (for MELT telemetry).
*   **Real-time:** FastAPI WebSockets or Server-Sent Events (SSE).

---

## 3. CockroachDB Data Model & Vector Schema

The database serves as the system of record for both transactional state and vector embeddings. 

```sql
-- Enable vector indexes on the cluster
SET CLUSTER SETTING feature.vector_index.enabled = true;

-- Transactional Workflow State
CREATE TABLE incidents (
    incident_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    service_id STRING,
    status STRING,
    severity STRING,
    created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE workflow_state (
    workflow_id UUID PRIMARY KEY,
    incident_id UUID REFERENCES incidents(incident_id),
    current_node STRING,
    agent_payload JSONB,
    last_updated TIMESTAMPTZ
);

-- CMDB / Service Dependency Map
CREATE TABLE cmdb_services (
    service_id STRING PRIMARY KEY,
    team_owner STRING,
    dependencies JSONB
);

-- Semantic Memory (Vector Search)
CREATE TABLE incident_memory (
    memory_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id UUID REFERENCES incidents(incident_id),
    symptom_description STRING,
    resolution_script STRING,
    outcome STRING, -- 'SUCCESS' or 'FAILED'
    embedding VECTOR(1536), -- Matches Amazon Bedrock Titan/Claude dimensions
    VECTOR INDEX (embedding vector_l2_ops)
);
4. AI Orchestration & Intelligence (LangGraph)
The system uses a Supervisor architecture (built with LangGraph in Python) to coordinate specialized agents. All intermediate states are checkpointed to the workflow_state table.

4.1. The Agent Roster
Context Agent: Receives the incident trigger. Uses the Managed MCP Server to query the cmdb_services table and map the dependencies.
Telemetry Agent: Pulls the last 5 minutes of MELT data linked to the affected CIs from CloudWatch.
Memory Agent (Hybrid RAG): Vectorizes the current symptom summary using Bedrock Embeddings. Searches the CockroachDB incident_memory table using the <-> (L2 distance) operator, filtering out historically "FAILED" actions.
Diagnosis Agent: Synthesizes the Context, Telemetry, and Memory using Claude 3.5 Sonnet. Drafts a diagnosis and selects the highest-confidence SOP.
Approval Agent: Halts the LangGraph workflow. Emits the proposal to the WebSocket for human approval on the frontend.
Execution & Validation Agents: Once approved by the user, executes the script (e.g., via ccloud CLI), checks metrics to ensure recovery, and writes the final outcome back to the incident_memory table.
4.2. Agent State (The Resiliency Feature)
Because state is persisted in CockroachDB after every node execution, if the container running the agent dies during the "Approval" phase, a new container spins up, reads the workflow_state, and resumes exactly where it left off.

5. User Interface & Visuals
5.1. Main Workspace: Active Incident Command Center
Left Column (Incident Context & Feed): Live feed of incidents. Selected Incident Header.
Center Column (Impact & Agent Execution):
Top Half - Service Impact Map (React Flow): A directed graph showing affected nodes in red.
Bottom Half - Agent Workflow: A horizontal node graph showing active execution steps.
Right Column (Human Approval Card): Displays the Diagnosis, retrieved historical incidents, proposed script, and action buttons ([APPROVE] [REJECT]).
Bottom Row (MELT Strip): Tabbed interface mapping metrics (ECharts), logs, and traces.
5.2. Dashboard 2: Learning & Impact Dashboard
Proves the agent is getting smarter by storing outcomes in CockroachDB. Shows "Before/After Metrics", "Avoidance Metrics", and "Retrieval Precision".


---

### 2. `pre.md`
This concise blueprint emphasizes the novelty, architecture, and core hackathon differentiator. Hand this directly to your coding agent to set the project's strategic context.

```markdown
# pre.md: IncidentTwin Blueprint

## 1. Project Vision & Novelty
**IncidentTwin** is a persistent, multi-agent SRE command center. 
*   **The Reality Mandate:** The system monitors a *real* target microservice running on AWS ECS. The incident is triggered by a real load-test, generating genuine OpenTelemetry (MELT) data in AWS CloudWatch. 
*   **The Novelty (Hybrid RAG):** The agent executes single SQL queries that combine relational CMDB filtering with vector similarity search.
*   **The Hackathon "Wow" Factor:** The agent workflow state is transactionally locked in CockroachDB. We will intentionally crash the agent container right before execution. A backup container will spin up, read the `workflow_state`, and seamlessly resume, proving agentic memory must be durable.

---

## 2. Architecture & AWS Integrations

### The Target Application (The "Victim")
*   A Node.js Express API (`checkout-api`) querying a CockroachDB cluster.
*   Hosted on **Amazon ECS Fargate**.
*   Instrumented with AWS Distro for OpenTelemetry (CloudWatch and AWS X-Ray).

### The Intelligence Layer
*   **Amazon Bedrock (Claude 3.5 Sonnet):** Core reasoning and tool use.
*   **AWS Lambda / ECS:** Hosts LangGraph supervisor and worker nodes.

### The Memory Layer (CockroachDB)
*   **CockroachDB Cloud Managed MCP Server:** Directly integrated into the agent toolchain.
*   **Distributed Vector Indexing:** Stores historical post-mortems.
*   **ccloud CLI:** Executed by the Remediation Agent to automatically scale the cluster compute up during a load spike.

---

## 3. Agent Orchestration (LangGraph)

1.  **Detector Node:** Polls AWS CloudWatch Alarms. Initializes a row in `workflow_state`.
2.  **Context Node (via MCP):** Queries `cmdb_services` to identify blast radius and AWS X-Ray for trace IDs.
3.  **Memory Node (Hybrid RAG):** Vectorizes metric anomalies and queries `incident_memory`.
4.  **Diagnosis Node:** Uses Bedrock to synthesize data and formulate a remediation plan. Updates `workflow_state`.
5.  **Human-in-the-Loop Node:** Pauses execution. Emits a WebSocket event to the UI. Waits for `human_approved = true`.
6.  **Remediation Node:** Executes the approved tool (`ccloud`). Validates CloudWatch metrics post-execution. Writes the outcome back to `incident_memory`.

---

## 4. UI/UX Specifications
The frontend (React, Vite, Tailwind) connects to the backend via FastAPI (WebSockets). It features a 3-pane Command Center: Left Pane (Live Telemetry & CMDB React Flow), Center Pane (Real-Time Agent Execution timeline), and Right Pane (The Human Gateway for approval).
3. demo.md
This file contains the strict acceptance criteria, the setup requirements, and your exact 3-minute video script to guarantee you hit every judging point.

Markdown
# demo.md: IncidentTwin Hackathon Demo & Video Pitch Script

## 1. Acceptance Criteria Matrix

### A. AI Agents
*   **AC 1.1:** Detector Agent must poll CloudWatch alarms and create a transactional record in `incidents` and `workflow_state` tables.
*   **AC 2.1:** Context Agent must execute a read query through the **CockroachDB Managed MCP Server** to retrieve service topology.
*   **AC 3.1:** Memory Agent must execute a SQL vector search (`<->` L2 distance) on `incident_memory`, filtering out historical actions with `outcome = 'FAILED'`.
*   **AC 4.1:** Diagnosis & Approval Agent must freeze the LangGraph workflow state in CockroachDB and wait for `human_approved = TRUE`.
*   **AC 5.1:** Remediation Agent must execute the `ccloud` CLI command, validate recovery, and insert the final resolution outcome into `incident_memory`.

### B. Tools & Integrations
*   **AC T1.1:** Agents must query CMDB topology purely through MCP tool calls.
*   **AC T2.1:** Vector table must use CockroachDB Distributed Vector Indexing.
*   **AC T3.1:** Remediation Agent must invoke `ccloud` via structured JSON output mode.
*   **AC T4.1:** Agent must load machine-executable skills from the CockroachDB Agent Skills Repo.
*   **AC T5.1:** Must heavily utilize AWS Services (Bedrock, ECS, S3, CloudWatch, X-Ray).

### C. Reference Application & Seed Data
*   **App:** Node.js Express application on AWS ECS Fargate, instrumented with AWS Distro for OpenTelemetry.
*   **Seed Data:** Pre-load the CMDB topology and at least two historical memory vectors (one successful, one failed) into CockroachDB.

---