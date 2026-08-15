#!/usr/bin/env python3
"""
Renders a pure, detailed, crystal-clear Mermaid diagram with large readable nodes on a white background.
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
  <title>IncidentTwin - Mermaid Architecture Diagram</title>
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
        rankSpacing: 55,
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
        fontSize: '18px',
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
      width: 2200px;
      height: 1400px;
      background: #ffffff;
      font-family: 'Plus Jakarta Sans', sans-serif;
      color: #0f172a;
      padding: 30px 48px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      overflow: hidden;
      -webkit-font-smoothing: antialiased;
    }

    /* Header */
    .header {
      display: flex;
      justify-content: space-between;
      align-items: flex-end;
      border-bottom: 2px solid #e2e8f0;
      padding-bottom: 12px;
      margin-bottom: 12px;
    }
    .header-left h1 {
      font-family: 'Outfit', sans-serif;
      font-size: 34px;
      font-weight: 900;
      color: #0f172a;
      display: flex;
      align-items: center;
      gap: 12px;
      letter-spacing: -0.02em;
    }
    .header-left p {
      font-size: 16px;
      color: #475569;
      font-weight: 500;
      margin-top: 3px;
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
    .badge.swarm {
      background: #d1fae5;
      border: 1.5px solid #10b981;
      color: #065f46;
    }

    /* Diagram Container */
    .mermaid-container {
      background: #ffffff;
      border: 2px solid #cbd5e1;
      border-radius: 16px;
      padding: 24px 30px;
      flex: 1;
      display: flex;
      align-items: center;
      justify-content: center;
      box-shadow: 0 4px 16px rgba(0, 0, 0, 0.03);
    }

    .mermaid {
      width: 100%;
      height: 100%;
      display: flex;
      align-items: center;
      justify-content: center;
    }

    .mermaid svg {
      width: 100% !important;
      height: 100% !important;
      max-height: 1180px !important;
    }

    /* Custom Styling for Mermaid SVG elements */
    .mermaid .node rect,
    .mermaid .node circle,
    .mermaid .node polygon {
      stroke-width: 2.5px !important;
      rx: 10px !important;
      ry: 10px !important;
    }
    .mermaid .edgeLabel {
      background-color: #ffffff !important;
      font-size: 14px !important;
      font-weight: 700 !important;
      color: #0369a1 !important;
      padding: 3px 8px !important;
      border: 1px solid #cbd5e1 !important;
      border-radius: 6px !important;
    }
    .mermaid .edgePath path {
      stroke: #0284c7 !important;
      stroke-width: 2.5px !important;
    }
    .mermaid marker path {
      fill: #0284c7 !important;
      stroke: #0284c7 !important;
    }
    .mermaid .node text {
      font-family: 'Plus Jakarta Sans', sans-serif !important;
      font-size: 16px !important;
      font-weight: 600 !important;
      line-height: 1.4 !important;
    }

    /* Color classes */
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

    /* Footer */
    .footer {
      display: flex;
      justify-content: space-between;
      align-items: center;
      border-top: 2px solid #e2e8f0;
      padding-top: 10px;
      margin-top: 10px;
      font-size: 14px;
      color: #64748b;
      font-weight: 500;
    }
    .footer-brand {
      color: #1e293b;
      font-weight: 700;
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: #10b981;
      box-shadow: 0 0 8px rgba(16, 185, 129, 0.6);
    }
  </style>
</head>
<body>

  <!-- HEADER -->
  <div class="header">
    <div class="header-left">
      <h1>🪳 IncidentTwin: Multi-Agent Architecture Diagram</h1>
      <p>Detailed Interactions: CockroachDB Cloud, AWS Infrastructure, 6-Agent LangGraph Swarm & ServiceNow ITSM</p>
    </div>
    <div class="badge-group">
      <div class="badge crdb">🪳 CockroachDB (pgvector & ACID)</div>
      <div class="badge aws">☁️ AWS (Bedrock & App Runner)</div>
      <div class="badge swarm">🤖 6-Agent LangGraph Swarm</div>
      <div class="badge snow">🎫 ServiceNow ITSM</div>
    </div>
  </div>

  <!-- MERMAID DIAGRAM -->
  <div class="mermaid-container">
    <div class="mermaid">
flowchart TD
    %% ==========================================
    %% 1. INGESTION SOURCES
    %% ==========================================
    CW["📊 <b>Amazon CloudWatch</b><br>• p99 Latency Alarms<br>• EventBridge Rule Trigger"]:::awsNode
    OTEL["🎯 <b>OpenTelemetry (MELT)</b><br>• Distributed Traces<br>• High-Frequency Stream"]:::snowNode
    SNOW["🎫 <b>ServiceNow Table API</b><br>• Incidents (incident)<br>• CI Graph (cmdb_ci)"]:::snowNode

    %% ==========================================
    %% 2. 6-AGENT SWARM
    %% ==========================================
    A1["🚨 <b>1. Anomaly Detector Agent</b><br>Signal Ingest & Statistical Triage"]:::agentNode
    A2["🗺️ <b>2. Context & Topology Agent</b><br>CMDB Blast Radius & Isolation"]:::agentNode
    A3["🧠 <b>3. Memory & SOP Agent</b><br>pgvector Recall & Failure Filter"]:::agentNode
    A4["🛠️ <b>4. Mitigator Agent</b><br>Bedrock Root-Cause & Plan Synthesis"]:::agentNode
    A5["🛡️ <b>5. Human Approval Gateway</b><br>Transactional 1-Click HITL Gate"]:::agentNode
    A6["📝 <b>6. Post-Mortem Learner Agent</b><br>SLA Recovery & Vector Writeback"]:::agentNode
    CHAT["💬 <b>NL2SQL Query Assistant</b><br>Conversational SRE Assistant"]:::uiNode

    %% ==========================================
    %% 3. COCKROACHDB TABLES
    %% ==========================================
    T_STATE[("💾 <b>workflow_state Table</b><br>• ACID Serializable Checkpoints<br>• 0 Lost State on Worker Kill (-9)")]:::crdbNode
    T_MEM[("🧠 <b>incident_memory Table</b><br>• Native pgvector 1536d Index<br>• WHERE outcome != 'FAILED' Filter")]:::crdbNode
    T_CMDB[("🗺️ <b>cmdb_services Table</b><br>• Relational Topology Graph<br>• Upstream/Downstream CI Health")]:::crdbNode
    T_SNOW[("📑 <b>snow_tickets Table</b><br>• Local Bidirectional ITSM Mirror<br>• Offline Outage Resilience")]:::crdbNode

    %% ==========================================
    %% 4. AWS SERVICES & SRE UI
    %% ==========================================
    B_REASON["🧠 <b>Amazon Bedrock AI Core</b><br>• Foundation Model Multi-Agent Reasoning<br>• Zero Data Retention Security"]:::awsNode
    B_TITAN["📐 <b>Amazon Titan Embeddings</b><br>• 1536-Dimensional Dense Vectors"]:::awsNode
    S3["🗄️ <b>Amazon S3 Storage</b><br>• Immutable Post-Mortems & Logs"]:::awsNode
    DASH["💻 <b>React 18 SRE Command Center</b><br>• React Flow Topology Map<br>• Apache ECharts Live MELT Stream"]:::uiNode

    %% ==========================================
    %% CONNECTIONS & FLOWS
    %% ==========================================
    %% Ingest to Agent 1
    CW -->|p99 Alarm Breach| A1
    OTEL -->|Telemetry Spans| A1
    SNOW -->|Ticket Ingest| T_SNOW
    T_SNOW -->|Normalized Ticket| A1

    %% Agent Swarm Pipeline
    A1 -->|1. Triage Delta| A2
    A2 -->|2. Isolated Context| A3
    A3 -->|3. Filtered Playbooks| A4
    A4 -->|4. Propose Mitigation| A5
    A5 -->|5. Operator Approval| A6

    %% Agent to CockroachDB
    A1 -.->|ACID Checkpoint| T_STATE
    A2 <-->|CMDB Traversal| T_CMDB
    A3 <-->|Vector L2 Search| T_MEM
    A5 -.->|Durable Pause| T_STATE
    A6 -->|Write Learned Embedding| T_MEM
    CHAT <-->|Dynamic SQL Execution| T_CMDB
    CHAT <-->|Query State| T_STATE

    %% Agent to AWS
    A3 <-->|1536d Embeddings| B_TITAN
    A4 <-->|Root-Cause Synthesis| B_REASON
    A6 -->|Archive Report| S3
    A6 -->|Resolve Ticket| SNOW
    CHAT <-->|NL2SQL Reasoning| B_REASON

    %% UI Integration
    A5 <-->|WebSocket Approval Stream| DASH
    T_CMDB -->|Live Topology Map| DASH
    </div>
  </div>

  <!-- FOOTER -->
  <div class="footer">
    <div class="footer-brand">
      <div class="dot"></div>
      <span>IncidentTwin • Autonomous Site Reliability Engineering Digital Twin</span>
    </div>
    <div>Live Production Application on AWS App Runner: https://xpv9fgm2cc.us-east-1.awsapprunner.com</div>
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
        "--window-size=2200,1400",
        f"--screenshot={png_out}",
        f"file://{temp_html_path}"
    ]

    print(f"==> Rendering Clean Pure Mermaid Architecture Diagram to {png_out}...")
    subprocess.run(chrome_cmd, check=True)

    if desktop_png.parent.exists():
        shutil.copyfile(png_out, desktop_png)
        print(f"==> Copied to {desktop_png}")

    os.remove(temp_html_path)
    print("==> Pure Mermaid Architecture Diagram PNG generation complete!")

if __name__ == "__main__":
    main()
