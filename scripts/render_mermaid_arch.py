#!/usr/bin/env python3
"""
Renders a pure, strictly forward-flowing Mermaid architecture diagram with zero rank-inversion.
Order:
Tier 1: SRE UI, ServiceNow & Telemetry
Tier 2: Model Context Protocol (MCP) & FastAPI Orchestrator
Tier 3: 6-Agent LangGraph Swarm
Tier 4: Amazon Bedrock & Titan AI Core
Tier 5: CockroachDB Cloud Consensus Store (CLI, ACID State, pgvector, CMDB, ITSM Mirror)
Tier 6: Amazon S3 Immutable Archive
"""

import subprocess
import tempfile
import os
import shutil
from pathlib import Path

HTML_CONTENT = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>IncidentTwin - Forward-Flowing System Architecture</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@500;600;700;800&family=Outfit:wght@600;700;800;900&family=JetBrains+Mono:wght@500;700&display=swap" rel="stylesheet">
  <script src="https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.min.js"></script>
  <script>
    mermaid.initialize({
      startOnLoad: true,
      theme: 'neutral',
      flowchart: {
        curve: 'basis',
        nodeSpacing: 40,
        rankSpacing: 45,
        useMaxWidth: false,
        htmlLabels: true
      },
      themeVariables: {
        darkMode: false,
        background: '#ffffff',
        primaryColor: '#ffffff',
        primaryTextColor: '#0f172a',
        primaryBorderColor: '#0284c7',
        lineColor: '#0284c7',
        secondaryColor: '#ffffff',
        tertiaryColor: '#ffffff',
        fontFamily: 'Plus Jakarta Sans, sans-serif',
        fontSize: '15px',
        edgeLabelBackground: '#ffffff'
      }
    });
  </script>
  <style>
    * {
      box-sizing: border-box;
      margin: 0;
      padding: 0;
    }
    body {
      background: #ffffff;
      font-family: 'Plus Jakarta Sans', sans-serif;
      color: #0f172a;
      padding: 32px 44px;
      display: flex;
      flex-direction: column;
      align-items: center;
      min-width: 2200px;
      -webkit-font-smoothing: antialiased;
    }

    .title-banner {
      width: 100%;
      max-width: 2100px;
      font-family: 'Outfit', sans-serif;
      font-size: 28px;
      font-weight: 900;
      color: #0f172a;
      margin-bottom: 22px;
      padding-bottom: 12px;
      border-bottom: 2px solid #e2e8f0;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }
    .badge-group {
      display: flex;
      gap: 10px;
    }
    .badge {
      font-family: 'JetBrains Mono', monospace;
      font-size: 12.5px;
      font-weight: 700;
      padding: 5px 12px;
      border-radius: 9999px;
    }
    .badge.ui {
      background: #f1f5f9;
      border: 1.5px solid #64748b;
      color: #1e293b;
    }
    .badge.swarm {
      background: #d1fae5;
      border: 1.5px solid #10b981;
      color: #065f46;
    }
    .badge.crdb {
      background: #ede9fe;
      border: 1.5px solid #8b5cf6;
      color: #5b21b6;
    }
    .badge.aws {
      background: #fef3c7;
      border: 1.5px solid #f59e0b;
      color: #92400e;
    }

    .mermaid {
      background: #ffffff;
      width: 100%;
      max-width: 2100px;
      display: flex;
      justify-content: center;
    }

    .mermaid .node rect,
    .mermaid .node circle,
    .mermaid .node polygon {
      stroke-width: 2.2px !important;
      rx: 8px !important;
      ry: 8px !important;
    }
    .mermaid .edgeLabel {
      background-color: #ffffff !important;
      font-size: 13px !important;
      font-weight: 700 !important;
      color: #0369a1 !important;
      padding: 2px 6px !important;
      border: 1px solid #cbd5e1 !important;
      border-radius: 4px !important;
    }
    .mermaid .edgePath path {
      stroke: #0284c7 !important;
      stroke-width: 2.2px !important;
    }
    .mermaid marker path {
      fill: #0284c7 !important;
      stroke: #0284c7 !important;
    }
    .mermaid .node text {
      font-family: 'Plus Jakarta Sans', sans-serif !important;
      font-size: 14.5px !important;
      font-weight: 600 !important;
      line-height: 1.35 !important;
    }

    /* Color Classes */
    .mermaid .node.crdbNode rect {
      fill: #faf5ff !important;
      stroke: #7c3aed !important;
    }
    .mermaid .node.awsNode rect {
      fill: #fffbeb !important;
      stroke: #d97706 !important;
    }
    .mermaid .node.agentNode rect {
      fill: #ecfdf5 !important;
      stroke: #059669 !important;
    }
    .mermaid .node.snowNode rect {
      fill: #f0f9ff !important;
      stroke: #0284c7 !important;
    }
    .mermaid .node.uiNode rect {
      fill: #f8fafc !important;
      stroke: #334155 !important;
    }
    .mermaid .node.mcpNode rect {
      fill: #fefce8 !important;
      stroke: #ca8a04 !important;
    }
  </style>
</head>
<body>

  <div class="title-banner">
    <div>🪳 IncidentTwin: End-to-End System Architecture (Clean Forward Pipeline)</div>
    <div class="badge-group">
      <div class="badge ui">💻 UI & ServiceNow</div>
      <div class="badge swarm">🤖 6-Agent Swarm</div>
      <div class="badge crdb">🪳 CockroachDB (CLI & pgvector)</div>
      <div class="badge aws">☁️ AWS (Bedrock & S3)</div>
    </div>
  </div>

  <div class="mermaid">
flowchart TD
    %% ==========================================
    %% TIER 1: CLIENT UI & ENTERPRISE INGESTION
    %% ==========================================
    UI["💻 <b>React 18 SRE Command Center</b><br>• React Flow Blast Radius Topology<br>• 1-Click Interactive Approval Gateway"]:::uiNode
    CHAT["💬 <b>NL2SQL Chat Assistant</b><br>• Conversational SRE Queries"]:::uiNode
    SNOW["🎫 <b>ServiceNow Table API</b><br>• Incidents (incident)<br>• CI Graph (cmdb_ci)"]:::snowNode
    OTEL["📊 <b>CloudWatch & OpenTelemetry (MELT)</b><br>• p99 Latency Alarms<br>• Distributed Microservice Traces"]:::awsNode

    %% ==========================================
    %% TIER 2: PROTOCOL GATEWAY & MCP LAYER
    %% ==========================================
    MCP["🔌 <b>Model Context Protocol (MCP) & FastAPI Gateway (:8080)</b><br>• CockroachDB SQL CLI Toolset • ServiceNow REST Connectors • Telemetry Router"]:::mcpNode

    %% ==========================================
    %% TIER 3: 6-AGENT LANGGRAPH SWARM
    %% ==========================================
    A1["🚨 <b>1. Anomaly Detector Agent</b><br>Signal Ingestion & Statistical Triage"]:::agentNode
    A2["🗺️ <b>2. Context & Topology Agent</b><br>CMDB Graph Traversal & Blast Radius Isolation"]:::agentNode
    A3["🧠 <b>3. Memory & SOP Agent</b><br>Titan Embeddings & Negative RAG Recall"]:::agentNode
    A4["🛠️ <b>4. Diagnosis & Mitigator Agent</b><br>Bedrock Root-Cause Synthesis & Plan"]:::agentNode
    A5["🛡️ <b>5. Human Approval Gateway</b><br>Transactional 1-Click Approval Gate"]:::agentNode
    A6["📝 <b>6. Post-Mortem Learner Agent</b><br>SLA Recovery & Continuous Learning"]:::agentNode

    %% ==========================================
    %% TIER 4: BEDROCK AI REASONING & TITAN
    %% ==========================================
    BEDROCK["🧠 <b>Amazon Bedrock AI Core</b><br>• Foundation Model Multi-Agent Reasoning<br>• Root-Cause Synthesis & NL2SQL Engine"]:::awsNode
    TITAN["📐 <b>Amazon Titan Text Embeddings</b><br>• 1536-Dimensional Dense Vectors<br>• Embeds Anomalies & Runbooks"]:::awsNode

    %% ==========================================
    %% TIER 5: COCKROACHDB DISTRIBUTED STORAGE & CLI
    %% ==========================================
    CRDB_CLI["🪳 <b>CockroachDB SQL CLI & Consensus Engine</b><br>• Multi-Region Raft Cluster • Serializable ACID Transactions"]:::crdbNode
    T_STATE[("💾 <b>workflow_state Table</b><br>• ACID Checkpoints on Every Step<br>• 0 Lost State on Kill (-9)")]:::crdbNode
    T_MEM[("🧠 <b>incident_memory Table</b><br>• Native pgvector 1536d Index<br>• WHERE outcome != 'FAILED' Filter")]:::crdbNode
    T_CMDB[("🗺️ <b>cmdb_services Table</b><br>• Relational Topology Graph<br>• Upstream/Downstream CI Health")]:::crdbNode
    T_SNOW[("📑 <b>snow_tickets Table</b><br>• Local ITSM Mirror Database<br>• Offline Outage Resilience")]:::crdbNode

    %% ==========================================
    %% TIER 6: IMMUTABLE CLOUD ARCHIVES & DEPLOYMENT
    %% ==========================================
    S3["🗄️ <b>Amazon S3 Storage</b><br>• Immutable Post-Mortems (PDF/JSON)<br>• Telemetry Dumps & Audit Logs"]:::awsNode
    APPRUNNER["🚀 <b>AWS App Runner Container (:8080)</b><br>• Full-Stack Production Container<br>• Managed HTTPS TLS & Auto-Scaling"]:::awsNode

    %% ==========================================
    %% STRICT DOWNWARD FORWARD CONNECTIONS
    %% ==========================================
    %% Tier 1 -> Tier 2
    UI -->|Operator Action| MCP
    CHAT -->|Natural Language Query| MCP
    SNOW -->|Ticket Ingest Webhook| MCP
    OTEL -->|Telemetry Breach Stream| MCP

    %% Tier 2 -> Tier 3
    MCP -->|Dispatch Incident Workflow| A1

    %% Tier 3: Swarm Pipeline
    A1 -->|1. Triage Delta| A2
    A2 -->|2. Context Isolated| A3
    A3 -->|3. Filtered SOPs| A4
    A4 -->|4. Propose Plan| A5
    A5 -->|5. Operator Approved| A6

    %% Tier 3 -> Tier 4 (AI Calls)
    A3 -->|Generate Vector| TITAN
    A4 -->|Synthesize Root Cause| BEDROCK
    CHAT -->|Translate Query| BEDROCK

    %% Tier 3 -> Tier 5 (CockroachDB Persistence)
    A1 -->|Write ACID Checkpoint| T_STATE
    A2 -->|Query Blast Radius| T_CMDB
    A3 -->|pgvector L2 Distance Search| T_MEM
    A5 -->|Durable Pause Checkpoint| T_STATE
    A6 -->|Write Learned Embedding| T_MEM
    MCP -->|Sync Local Ticket Mirror| T_SNOW

    CRDB_CLI --- T_STATE
    CRDB_CLI --- T_MEM
    CRDB_CLI --- T_CMDB
    CRDB_CLI --- T_SNOW

    %% Tier 3 / 5 -> Tier 6 (S3 Archive & Deployment)
    A6 -->|Export Post-Mortem Report| S3
    APPRUNNER --- UI
  </div>

</body>
</html>
"""

def main():
    root = Path(__file__).resolve().parent.parent
    png_out = root / "docs" / "assets" / "incidenttwin_architecture_diagram.png"
    desktop_png = Path("/Users/sameer_j/Desktop/incidenttwin_architecture_diagram.png")

    with tempfile.NamedTemporaryFile(suffix=".html", mode="w", delete=False) as f:
        f.write(HTML_CONTENT)
        temp_html_path = f.name

    chrome_cmd = [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "--headless",
        "--disable-gpu",
        "--virtual-time-budget=7000",
        "--run-all-compositor-stages-before-draw",
        "--window-size=2200,1700",
        f"--screenshot={png_out}",
        f"file://{temp_html_path}"
    ]

    print(f"==> Rendering Clean Forward Pipeline Mermaid Architecture Diagram to {png_out}...")
    subprocess.run(chrome_cmd, check=True)

    if desktop_png.parent.exists():
        shutil.copyfile(png_out, desktop_png)
        print(f"==> Copied to {desktop_png}")

    os.remove(temp_html_path)
    print("==> Clean Architecture Diagram PNG generation complete!")

if __name__ == "__main__":
    main()
