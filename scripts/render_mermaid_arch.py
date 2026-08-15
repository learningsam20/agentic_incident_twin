#!/usr/bin/env python3
"""
Renders a clean, pure Mermaid DAG architecture diagram without subgraph box-overlap issues.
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
  <title>IncidentTwin - End-to-End System Architecture</title>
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
        nodeSpacing: 45,
        rankSpacing: 50,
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
        fontSize: '16px',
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
      padding: 36px 48px;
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
      font-size: 30px;
      font-weight: 900;
      color: #0f172a;
      margin-bottom: 24px;
      padding-bottom: 14px;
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
      font-size: 13px;
      font-weight: 700;
      padding: 6px 14px;
      border-radius: 9999px;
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
    .badge.snow {
      background: #e0f2fe;
      border: 1.5px solid #0284c7;
      color: #0369a1;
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
      rx: 10px !important;
      ry: 10px !important;
    }
    .mermaid .edgeLabel {
      background-color: #ffffff !important;
      font-size: 13.5px !important;
      font-weight: 700 !important;
      color: #0369a1 !important;
      padding: 3px 8px !important;
      border: 1px solid #cbd5e1 !important;
      border-radius: 6px !important;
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
      font-size: 15px !important;
      font-weight: 600 !important;
      line-height: 1.4 !important;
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
  </style>
</head>
<body>

  <div class="title-banner">
    <div>🪳 IncidentTwin: End-to-End System Architecture Diagram</div>
    <div class="badge-group">
      <div class="badge crdb">🪳 CockroachDB (pgvector & ACID)</div>
      <div class="badge aws">☁️ AWS (Bedrock & App Runner)</div>
      <div class="badge snow">🎫 ServiceNow ITSM</div>
    </div>
  </div>

  <div class="mermaid">
flowchart TD
    %% ==========================================
    %% INGESTION SOURCES
    %% ==========================================
    CW["📊 <b>Amazon CloudWatch</b><br>• p99 Latency Alarms<br>• Container CPU/Memory & Logs"]:::awsNode
    OTEL["🎯 <b>OpenTelemetry Stream (MELT)</b><br>• Microservice Spans (checkout-api)<br>• High-Frequency Telemetry (:5091)"]:::snowNode
    SNOW["🎫 <b>ServiceNow Table API</b><br>• Incidents (incident)<br>• CI Graph (cmdb_ci)"]:::snowNode

    %% ==========================================
    %% 6-AGENT SWARM
    %% ==========================================
    A1["🚨 <b>1. Anomaly Detector Agent</b><br>Signal Ingest & Statistical Triage"]:::agentNode
    A2["🗺️ <b>2. Context & Topology Agent</b><br>CMDB Graph Traversal & Blast Radius"]:::agentNode
    A3["🧠 <b>3. Memory & SOP Agent</b><br>pgvector Semantic Recall & Negative Filter"]:::agentNode
    A4["🛠️ <b>4. Diagnosis & Mitigator Agent</b><br>Bedrock Root-Cause & Plan Synthesis"]:::agentNode
    A5["🛡️ <b>5. Human Approval Gateway</b><br>Transactional 1-Click HITL Gate"]:::agentNode
    A6["📝 <b>6. Post-Mortem Learner Agent</b><br>SLA Recovery & Vector Writeback"]:::agentNode
    A_SQL["💬 <b>NL2SQL Query Assistant</b><br>Conversational SRE Assistant"]:::uiNode

    %% ==========================================
    %% COCKROACHDB TABLES
    %% ==========================================
    T_STATE[("💾 <b>workflow_state Table</b><br>• ACID Serializable Checkpoints<br>• 0 Lost State on Worker Kill (-9)")]:::crdbNode
    T_MEM[("🧠 <b>incident_memory Table</b><br>• Native pgvector 1536d Index<br>• WHERE outcome != 'FAILED' Filter")]:::crdbNode
    T_CMDB[("🗺️ <b>cmdb_services Table</b><br>• Relational Topology Graph<br>• Upstream/Downstream CI Health")]:::crdbNode
    T_SNOW[("📑 <b>snow_tickets Table</b><br>• Local Bidirectional ITSM Mirror<br>• Offline Outage Resilience")]:::crdbNode

    %% ==========================================
    %% AWS SERVICES & SRE UI
    %% ==========================================
    B_REASON["🧠 <b>Amazon Bedrock AI Core</b><br>• Foundation Model Reasoning<br>• Zero Data Retention Security"]:::awsNode
    B_TITAN["📐 <b>Amazon Titan Embeddings</b><br>• 1536-Dimensional Vectors"]:::awsNode
    APPRUNNER["🚀 <b>AWS App Runner Service</b><br>• Full-Stack Container (:8080)<br>• Managed HTTPS TLS & Auto-Scale"]:::awsNode
    S3["🗄️ <b>Amazon S3 Storage</b><br>• Immutable Post-Mortems & Logs"]:::awsNode
    DASH["💻 <b>React 18 SRE Command Center</b><br>• React Flow Topology Map<br>• Apache ECharts Live MELT Stream"]:::uiNode

    %% ==========================================
    %% FLOW CONNECTIONS
    %% ==========================================
    CW -->|p99 Alarm Breach| A1
    OTEL -->|Telemetry Spans| A1
    SNOW <-->|Bidirectional Sync| T_SNOW
    T_SNOW -->|Ticket Ingest| A1

    A1 -->|1. Triage Delta| A2
    A2 -->|2. Isolated Context| A3
    A3 -->|3. Filtered Playbooks| A4
    A4 -->|4. Propose Plan| A5
    A5 -->|5. Operator Approval| A6

    A1 -.->|ACID Checkpoint| T_STATE
    A2 <-->|CMDB Traversal| T_CMDB
    A3 <-->|Vector L2 Search| T_MEM
    A3 <-->|1536d Embeddings| B_TITAN
    A4 <-->|Root-Cause Synthesis| B_REASON
    A5 -.->|Durable Pause| T_STATE
    A5 <-->|WebSocket Approval Stream| DASH
    A6 -->|Write Learned Embedding| T_MEM
    A6 -->|Archive S3 Post-Mortem| S3
    A6 -->|Resolve Ticket| SNOW

    T_CMDB -->|Live Topology Data| DASH
    A_SQL <-->|NL2SQL Reasoning| B_REASON
    A_SQL <-->|Dynamic SQL Execution| T_CMDB
    APPRUNNER --- DASH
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
        "--window-size=2200,1650",
        f"--screenshot={png_out}",
        f"file://{temp_html_path}"
    ]

    print(f"==> Rendering Clean Pure Mermaid Architecture Diagram to {png_out}...")
    subprocess.run(chrome_cmd, check=True)

    if desktop_png.parent.exists():
        shutil.copyfile(png_out, desktop_png)
        print(f"==> Copied to {desktop_png}")

    os.remove(temp_html_path)
    print("==> Architecture Diagram PNG generation complete!")

if __name__ == "__main__":
    main()
