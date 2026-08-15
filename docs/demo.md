# 🎬 IncidentTwin Live Demo & Presentation Guide

> **CockroachDB × AWS Hackathon Demonstration Guide**  
> Complete interactive walkthrough and 3-minute video presentation script showcasing **Zero-Loss SRE Agent Memory**, **Hybrid Vector RAG**, and **Chaos-Resilient Workflow State** on **CockroachDB Cloud + AWS**.

---

## ⏱️ The 3-Minute Pitch Script

| Timecode | Visual on Screen | Voiceover / Script |
| :--- | :--- | :--- |
| **0:00 - 0:35** | **Architecture & SRE Command Center**<br>Display the live Command Center (`:5090`) showing the Service Impact Map, Durable Timeline, and OTel MELT Stream. | *"Welcome to IncidentTwin—an autonomous SRE Command Center built for production. When production breaks, AI agents need memory that never goes down. Built on AWS and CockroachDB Cloud, IncidentTwin combines operational CMDB graphs, OpenTelemetry MELT streams, and distributed vector memory into a single resilient system."* |
| **0:35 - 1:10** | **Live Traffic Burst & CloudWatch Trigger**<br>Run `bash scripts/inject_incident.sh spike`. Service Impact Map flashes amber/red. Detector Agent creates durable workflow in CockroachDB. | *"We inject a live traffic spike into our checkout microservice. CloudWatch triggers an alarm on elevated p99 latency. The IncidentTwin Detector Agent wakes up and checkpoints a new workflow in CockroachDB. Using the Managed CockroachDB MCP Server, the Context Agent maps upstream and downstream blast radius across our CMDB graph in real time."* |
| **1:10 - 1:40** | **Hybrid Vector Memory & Failure Avoidance**<br>Highlight the Human Approval Gateway card showing retrieved memory, SOP confidence, and avoided historical failure. | *"Our Memory Agent performs a hybrid SQL vector search across historical incidents in CockroachDB. It recognizes the symptom, but crucially notices that an ECS container restart previously failed for this exact symptom. It actively avoids the failed runbook, recommends database capacity remediation via SOP-009, and pauses at the Human Approval Gateway."* |
| **1:40 - 2:15** | **The Chaos Test: Hard Kill & Recovery**<br>Run `bash scripts/chaos_kill.sh`. Worker dies. Instant container restart. Agent reloads from CockroachDB and accepts human approval. | *"What happens if the AI agent itself crashes mid-incident? We execute a hard kill-9 on the agent process. Because IncidentTwin transactionally checkpoints every node in CockroachDB, the restarted worker reads the durable state, picks up exactly where it left off, and awaits human decision without dropping a single byte of state."* |
| **2:15 - 2:45** | **Cascade Remediation & Agent Learning**<br>Click **[Approve & also resolve related]**. Latency drops back to green. Related incidents resolve. Learning Dashboard updates. | *"The operator approves the fix with cascade resolution. The remediation executes, verifies recovery against live CloudWatch metrics, batch-resolves correlated ServiceNow tickets, and writes the successful outcome back into CockroachDB vector memory so the entire swarm gets smarter. IncidentTwin: Zero-loss agentic memory for autonomous SRE."* |

---

## 🎮 Interactive Live Demo Walkthrough (Step-by-Step)

### Prerequisites
Make sure your environment is running:
```bash
./start.sh
```
- **Command Center UI**: [http://localhost:5090](http://localhost:5090)
- **Target Demo App**: [http://localhost:5093](http://localhost:5093)
- **Backend API Docs**: [http://localhost:5091/docs](http://localhost:5091/docs)

---

### Scenario 1: Inject Live CloudWatch Traffic Spike
In your terminal, inject an incident:
```bash
bash scripts/inject_incident.sh spike
```
**What to observe in the UI**:
1. **Service Impact Map** (`React Flow`): `checkout-api` and downstream dependency `checkout-db` turn **amber/red** with animated dependency pulses.
2. **Durable Agent Timeline**: Node indicators step forward transactionally: `context` $\rightarrow$ `memory` $\rightarrow$ `diagnosis` $\rightarrow$ **`approval` (paused)**.
3. **Human Approval Gateway**: Displays the synthesized diagnosis, Bedrock LLM confidence score (99%), and recommended executable command:
   ```sql
   UPDATE app_state SET value = 'healthy', updated_at = now() WHERE key = 'checkout_api_mode';
   ```

---

### Scenario 2: Hybrid Vector RAG with Failure Avoidance
In the **Human Approval Gateway** card (right panel), inspect the **Retrieved Memory** section:
- **Learned Rules**: Displays previous episodic vectors retrieved via `<->` L2 distance.
- **Avoided Action Badge**: Highlights:
  > *⚠️ Avoided Action: Do NOT repeat `ccloud cluster restart` — it failed on similar symptom before.*
- Demonstrates how CockroachDB vector search filters out `outcome = 'FAILED'` records, preventing repeated mistakes.

---

### Scenario 3: The Chaos Test (Worker Crash & Zero-Loss Recovery)
Simulate a catastrophic infrastructure failure while the workflow is waiting for human decision:
```bash
bash scripts/chaos_kill.sh
```
**What happens**:
1. The script finds the running Python agent process and sends `kill -9 <pid>`.
2. The agent worker process terminates immediately.
3. The supervisor restarts the process.
4. On startup, `WorkflowEngine.resume_interrupted()` queries CockroachDB:
   ```sql
   SELECT * FROM workflow_state WHERE status IN ('RUNNING', 'WAITING_APPROVAL', 'RESUMED');
   ```
5. The workflow is immediately re-advertised to the UI via WebSocket. **No state is lost, and the approval gateway remains interactive!**

---

### Scenario 4: Approve with Blast-Radius Cascade Resolution
1. In the **Human Approval Gateway**, click **`APPROVE & also resolve related`**.
2. The agent executes the remediation script.
3. **Recovery Validation Loop**: The agent runs live checkout validations and evaluates CloudWatch metrics.
4. **Cascade Resolution**:
   - Updates the primary incident to `RESOLVED`.
   - Batch-resolves all open same-root-cause incidents on the service.
   - Synchronizes ServiceNow tickets to `resolved` via asynchronous REST calls.
   - Updates CMDB Configuration Item health to **`HEALTHY`**.
5. The Service Impact Map turns **green** (`HEALTHY`).

---

### Scenario 5: Enterprise ServiceNow Ingest & Reconcile
1. Open the **ServiceNow Inbox** tab in the navigation menu (`/inbox`).
2. Displays live synchronized incidents from the ServiceNow Table API.
3. Click **`⚡ Ingest & Remediate`** on any incoming ticket.
4. The ticket is immediately converted into an active incident, triggers the Bedrock agent workflow, and opens directly in the Command Center.

---

### Scenario 6: Continuous Agent Learning Dashboard
1. Navigate to the **Learning & Memory Dashboard** tab (`/learning`).
2. **Outcomes Written Back**: Bar chart (Apache ECharts) shows `SUCCESS` vs `FAILED` remediation outcomes grouped by service.
3. **Learned Rules & Rationale**: Explains why the agent chose specific actions based on historical outcomes.
4. **Interactive Memory Recall**: Search memory semantically by symptom description to preview what the agent will retrieve during future incidents.

---

## 🛠️ Summary of Demo Commands

| Command | Purpose |
| :--- | :--- |
| `./start.sh` | Starts CockroachDB check, Backend (:5091), Target App (:5093/:5094), Frontend (:5090) |
| `bash scripts/inject_incident.sh spike` | Injects traffic burst & latency spike into `checkout-api` |
| `bash scripts/inject_incident.sh db_lock` | Injects database connection saturation into `checkout-db` |
| `bash scripts/chaos_kill.sh` | Executes hard `kill -9` chaos test on the agent engine |
| `bash scripts/clean_incidents.sh` | Resets active incident workflows for fresh demo runs |
| `./stop.sh` | Gracefully shuts down all background services and free ports |