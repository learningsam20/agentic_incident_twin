#!/usr/bin/env python3
"""
Renders a publication-grade, white-background architecture diagram with explicit vector flow arrows.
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
  <title>IncidentTwin - System Architecture Diagram</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@500;600;700;800&family=Outfit:wght@600;700;800;900&family=JetBrains+Mono:wght@500;700&display=swap" rel="stylesheet">
  <style>
    * {
      box-sizing: border-box;
      margin: 0;
      padding: 0;
    }
    body {
      width: 1920px;
      height: 1080px;
      background: #ffffff;
      font-family: 'Plus Jakarta Sans', sans-serif;
      color: #0f172a;
      padding: 26px 40px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      overflow: hidden;
      position: relative;
      -webkit-font-smoothing: antialiased;
    }

    /* Header */
    .header {
      display: flex;
      justify-content: space-between;
      align-items: flex-end;
      border-bottom: 2px solid #e2e8f0;
      padding-bottom: 10px;
      z-index: 2;
    }
    .header h1 {
      font-family: 'Outfit', sans-serif;
      font-size: 30px;
      font-weight: 900;
      color: #0f172a;
      display: flex;
      align-items: center;
      gap: 10px;
      letter-spacing: -0.02em;
    }
    .header p {
      font-size: 14.5px;
      color: #475569;
      font-weight: 500;
      margin-top: 2px;
    }
    .badge-group {
      display: flex;
      gap: 10px;
    }
    .badge {
      font-family: 'JetBrains Mono', monospace;
      font-size: 12px;
      font-weight: 700;
      padding: 5px 14px;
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

    /* Main Architecture Layout */
    .arch-canvas {
      position: relative;
      flex: 1;
      margin: 14px 0;
      display: grid;
      grid-template-columns: 310px 1fr 330px;
      grid-template-rows: 1fr 220px;
      gap: 18px;
      z-index: 2;
    }

    /* Section Boxes */
    .section-box {
      background: #ffffff;
      border: 1.5px solid #cbd5e1;
      border-radius: 14px;
      padding: 16px;
      position: relative;
      display: flex;
      flex-direction: column;
      box-shadow: 0 4px 12px rgba(15, 23, 42, 0.03);
    }
    .section-box.ingest {
      grid-row: 1 / 3;
      justify-content: space-between;
    }
    .section-box.swarm {
      grid-column: 2 / 3;
      grid-row: 1 / 2;
    }
    .section-box.crdb {
      grid-column: 2 / 3;
      grid-row: 2 / 3;
      background: #faf5ff;
      border: 1.5px solid #a855f7;
    }
    .section-box.aws {
      grid-column: 3 / 4;
      grid-row: 1 / 3;
      justify-content: space-between;
    }

    .sec-title {
      font-family: 'Outfit', sans-serif;
      font-size: 14px;
      font-weight: 800;
      color: #0f172a;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      margin-bottom: 10px;
      display: flex;
      align-items: center;
      gap: 8px;
      border-bottom: 1.5px solid #e2e8f0;
      padding-bottom: 6px;
    }
    .sec-title.crdb-h {
      border-bottom-color: #d8b4fe;
      color: #581c87;
    }

    /* Node Cards */
    .node-card {
      background: #f8fafc;
      border: 1px solid #cbd5e1;
      border-radius: 10px;
      padding: 11px 13px;
      margin-bottom: 9px;
      position: relative;
    }
    .node-card:last-child {
      margin-bottom: 0;
    }
    .node-card.accent-aws {
      border-left: 4px solid #f59e0b;
    }
    .node-card.accent-snow {
      border-left: 4px solid #0284c7;
    }
    .node-card.accent-crdb {
      border-left: 4px solid #8b5cf6;
      background: #ffffff;
    }
    .node-card.accent-otel {
      border-left: 4px solid #e11d48;
    }

    .node-head {
      display: flex;
      align-items: center;
      gap: 7px;
      margin-bottom: 4px;
    }
    .node-icon {
      font-size: 17px;
    }
    .node-name {
      font-family: 'Outfit', sans-serif;
      font-size: 14px;
      font-weight: 800;
      color: #0f172a;
    }
    .node-text {
      font-size: 11.5px;
      color: #475569;
      line-height: 1.4;
    }
    .tag-row {
      display: flex;
      gap: 5px;
      margin-top: 5px;
    }
    .tag {
      font-family: 'JetBrains Mono', monospace;
      font-size: 10.5px;
      font-weight: 700;
      background: #f1f5f9;
      border: 1px solid #cbd5e1;
      padding: 2px 6px;
      border-radius: 4px;
      color: #334155;
    }
    .tag.purple {
      background: #ede9fe;
      border-color: #c4b5fd;
      color: #6b21a8;
    }
    .tag.amber {
      background: #fef3c7;
      border-color: #fde68a;
      color: #92400e;
    }
    .tag.sky {
      background: #e0f2fe;
      border-color: #bae6fd;
      color: #0369a1;
    }

    /* Swarm Layout */
    .swarm-layout {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      grid-template-rows: 1fr 1fr;
      gap: 12px;
      flex: 1;
    }
    .agent-box {
      background: #ffffff;
      border: 1.5px solid #94a3b8;
      border-radius: 10px;
      padding: 10px 12px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      position: relative;
    }
    .agent-box::before {
      content: "";
      position: absolute;
      top: 0;
      left: 0;
      right: 0;
      height: 3.5px;
      background: linear-gradient(90deg, #0284c7, #10b981);
      border-top-left-radius: 10px;
      border-top-right-radius: 10px;
    }
    .agent-title {
      font-family: 'Outfit', sans-serif;
      font-size: 14px;
      font-weight: 800;
      color: #0f172a;
      display: flex;
      align-items: center;
      gap: 6px;
      margin-bottom: 2px;
    }
    .agent-sub {
      font-size: 11px;
      color: #0284c7;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      margin-bottom: 3px;
    }
    .agent-desc {
      font-size: 11.5px;
      color: #475569;
      line-height: 1.35;
    }

    /* CockroachDB Grid */
    .crdb-grid {
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 12px;
      flex: 1;
    }
    .crdb-card {
      background: #ffffff;
      border: 1.5px solid #c084fc;
      border-radius: 10px;
      padding: 10px 12px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
    }
    .crdb-head {
      font-family: 'JetBrains Mono', monospace;
      font-size: 12.5px;
      font-weight: 800;
      color: #581c87;
      margin-bottom: 3px;
    }
    .crdb-desc {
      font-size: 11.5px;
      color: #6b21a8;
      line-height: 1.35;
    }

    /* Flow Connectors Row */
    .flow-badge {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-size: 11px;
      font-weight: 700;
      color: #2563eb;
      background: #eff6ff;
      border: 1px solid #bfdbfe;
      padding: 3px 8px;
      border-radius: 6px;
      margin-top: 4px;
    }

    /* Footer */
    .footer {
      display: flex;
      justify-content: space-between;
      align-items: center;
      border-top: 2px solid #e2e8f0;
      padding-top: 10px;
      font-size: 13px;
      color: #64748b;
      z-index: 2;
    }
    .footer-left {
      display: flex;
      align-items: center;
      gap: 8px;
      color: #1e293b;
      font-weight: 700;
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
      <h1>🪳 IncidentTwin: System Architecture Diagram</h1>
      <p>Multi-Agent Swarm Orchestration with CockroachDB Distributed Memory, AWS Bedrock AI Core & ServiceNow ITSM</p>
    </div>
    <div class="badge-group">
      <div class="badge crdb">🪳 CockroachDB (pgvector & ACID)</div>
      <div class="badge aws">☁️ AWS (Bedrock & App Runner)</div>
      <div class="badge snow">🎫 ServiceNow ITSM</div>
    </div>
  </div>

  <!-- MAIN CANVAS -->
  <div class="arch-canvas">

    <!-- 1. INGESTION & ITSM (LEFT) -->
    <div class="section-box ingest">
      <div>
        <div class="sec-title">🚨 1. Ingestion & ITSM</div>

        <div class="node-card accent-aws">
          <div class="node-head">
            <span class="node-icon">📊</span>
            <span class="node-name">Amazon CloudWatch</span>
          </div>
          <p class="node-text">Real-time p99 latency threshold alarms, CPU/Memory telemetry, and EventBridge trigger bus.</p>
          <div class="tag-row">
            <span class="tag amber">p99 Alarms</span>
            <span class="tag amber">EventBridge</span>
          </div>
          <div class="flow-badge">➔ Triggers Swarm DAG</div>
        </div>

        <div class="node-card accent-snow">
          <div class="node-head">
            <span class="node-icon">🎫</span>
            <span class="node-name">ServiceNow Table API</span>
          </div>
          <p class="node-text">Bidirectional incident sync, Configuration Item (CI) normalization, and automated state updates.</p>
          <div class="tag-row">
            <span class="tag sky">REST Table API</span>
            <span class="tag sky">CI Graph</span>
          </div>
          <div class="flow-badge">➔ Syncs with snow_tickets</div>
        </div>

        <div class="node-card accent-otel">
          <div class="node-head">
            <span class="node-icon">🎯</span>
            <span class="node-name">OpenTelemetry (MELT)</span>
          </div>
          <p class="node-text">Live metrics and distributed traces from microservices (<code>checkout-api</code>, <code>inventory</code>).</p>
          <div class="tag-row">
            <span class="tag">OTel Stream</span>
            <span class="tag">Trace Spans</span>
          </div>
          <div class="flow-badge">➔ High-Frequency Stream</div>
        </div>
      </div>

      <div class="node-card" style="background: #f1f5f9; border-color: #cbd5e1; margin-top: 8px;">
        <div class="node-head">
          <span class="node-icon">👥</span>
          <span class="node-name">SRE Command Center</span>
        </div>
        <p class="node-text">React 18 SPA with React Flow blast-radius map, Apache ECharts, and 1-click Approval Gateway.</p>
      </div>
    </div>

    <!-- 2. 6-AGENT SWARM (CENTER TOP) -->
    <div class="section-box swarm">
      <div class="sec-title">🤖 2. 6-Agent LangGraph Swarm (FastAPI Runtime Orchestrator)</div>
      
      <div class="swarm-layout">
        <!-- 1. Detector -->
        <div class="agent-box">
          <div>
            <div class="agent-title">🚨 Anomaly Detector</div>
            <div class="agent-sub">Step 1: Signal Triage</div>
            <p class="agent-desc">Ingests CloudWatch & OTel telemetry alarms, flags threshold breaches, and starts the DAG.</p>
          </div>
          <div class="flow-badge">➔ 1. Checkpoints State in CRDB</div>
        </div>

        <!-- 2. Context -->
        <div class="agent-box">
          <div>
            <div class="agent-title">🗺️ Context Agent</div>
            <div class="agent-sub">Step 2: CMDB Traversal</div>
            <p class="agent-desc">Traverses CockroachDB CMDB dependency trees to isolate faulty nodes and cascade impact.</p>
          </div>
          <div class="flow-badge">➔ 2. Queries cmdb_services</div>
        </div>

        <!-- 3. Memory -->
        <div class="agent-box">
          <div>
            <div class="agent-title">🧠 Memory & SOP</div>
            <div class="agent-sub">Step 3: pgvector Recall</div>
            <p class="agent-desc">Searches 1536d vector memory for SOPs while filtering out historically failed mitigations.</p>
          </div>
          <div class="flow-badge">➔ 3. Titan Vectors & Negative RAG</div>
        </div>

        <!-- 4. Mitigator -->
        <div class="agent-box">
          <div>
            <div class="agent-title">🛠️ Mitigator Agent</div>
            <div class="agent-sub">Step 4: Bedrock Synthesis</div>
            <p class="agent-desc">Synthesizes remediation runbooks with Bedrock models and pauses at the Human Approval Gate.</p>
          </div>
          <div class="flow-badge">➔ 4. Proposes Remediation Plan</div>
        </div>

        <!-- 5. Learner -->
        <div class="agent-box">
          <div>
            <div class="agent-title">📝 Post-Mortem Learner</div>
            <div class="agent-sub">Step 5: Continuous Learning</div>
            <p class="agent-desc">Validates SLA recovery, archives S3 post-mortems, and transactionally commits new vector rules.</p>
          </div>
          <div class="flow-badge">➔ 5. pgvector Memory Writeback</div>
        </div>

        <!-- 6. NL2SQL -->
        <div class="agent-box">
          <div>
            <div class="agent-title">💬 NL2SQL Query Agent</div>
            <div class="agent-sub">SRE Assistant</div>
            <p class="agent-desc">Translates conversational operator queries into verified CockroachDB SQL queries.</p>
          </div>
          <div class="flow-badge">➔ Dynamic SQL Introspection</div>
        </div>
      </div>
    </div>

    <!-- 3. COCKROACHDB DATA & CONSENSUS ENGINE (CENTER BOTTOM) -->
    <div class="section-box crdb">
      <div class="sec-title crdb-h">🪳 3. CockroachDB Cloud (Distributed Memory & Multi-Region Consensus)</div>

      <div class="crdb-grid">
        <div class="crdb-card">
          <div>
            <div class="crdb-head">💾 workflow_state</div>
            <p class="crdb-desc">ACID serializable checkpoints on every node. Hard-killing worker (<code>kill -9</code>) produces <strong>0 lost state</strong>.</p>
          </div>
          <div class="flow-badge" style="background: #f3e8ff; border-color: #d8b4fe; color: #7e22ce;">Raft Consensus Checkpoint</div>
        </div>

        <div class="crdb-card">
          <div>
            <div class="crdb-head">🧠 incident_memory</div>
            <p class="crdb-desc">Native <code>pgvector</code> 1536d index storing SOPs & historical post-mortems with outcome tags.</p>
          </div>
          <div class="flow-badge" style="background: #f3e8ff; border-color: #d8b4fe; color: #7e22ce;">VECTOR(1536) & Negative RAG</div>
        </div>

        <div class="crdb-card">
          <div>
            <div class="crdb-head">🗺️ cmdb_services</div>
            <p class="crdb-desc">Relational dependency graph, upstream/downstream topology, and real-time CI health metrics.</p>
          </div>
          <div class="flow-badge" style="background: #f3e8ff; border-color: #d8b4fe; color: #7e22ce;">Topology Blast Radius</div>
        </div>

        <div class="crdb-card">
          <div>
            <div class="crdb-head">📑 snow_tickets</div>
            <p class="crdb-desc">Bidirectional local mirror of enterprise ServiceNow tickets for offline resilience & consistency.</p>
          </div>
          <div class="flow-badge" style="background: #f3e8ff; border-color: #d8b4fe; color: #7e22ce;">ITSM Dual-Write Mirror</div>
        </div>
      </div>
    </div>

    <!-- 4. AWS CLOUD SERVICES (RIGHT) -->
    <div class="section-box aws">
      <div>
        <div class="sec-title">☁️ 4. AWS Infrastructure</div>

        <div class="node-card accent-aws">
          <div class="node-head">
            <span class="node-icon">🧠</span>
            <span class="node-name">Amazon Bedrock</span>
          </div>
          <p class="node-text">Foundation models for agent reasoning, SOP synthesis, and Amazon Titan 1536-dim embeddings.</p>
          <div class="tag-row">
            <span class="tag amber">Foundation Models</span>
            <span class="tag amber">Titan Embeddings</span>
          </div>
          <div class="flow-badge" style="background: #fffbeb; border-color: #fde68a; color: #b45309;">AI Reasoning Core</div>
        </div>

        <div class="node-card accent-aws">
          <div class="node-head">
            <span class="node-icon">🚀</span>
            <span class="node-name">AWS App Runner</span>
          </div>
          <p class="node-text">Serverless container runtime hosting FastAPI + React 18 SPA on port <code>:8080</code> with managed TLS.</p>
          <div class="tag-row">
            <span class="tag amber">Port :8080</span>
            <span class="tag amber">Live HTTPS</span>
          </div>
          <div class="flow-badge" style="background: #fffbeb; border-color: #fde68a; color: #b45309;">Full-Stack Hosting</div>
        </div>

        <div class="node-card accent-aws">
          <div class="node-head">
            <span class="node-icon">📦</span>
            <span class="node-name">Amazon ECR</span>
          </div>
          <p class="node-text">Private container repository holding hardened multi-stage <code>linux/amd64</code> images.</p>
          <div class="tag-row">
            <span class="tag amber">incidenttwin-app</span>
            <span class="tag amber">IAM Roles</span>
          </div>
        </div>

        <div class="node-card accent-aws">
          <div class="node-head">
            <span class="node-icon">🗄️</span>
            <span class="node-name">Amazon S3</span>
          </div>
          <p class="node-text">Immutable storage archiving structured incident post-mortems, telemetry dumps, and audit logs.</p>
          <div class="tag-row">
            <span class="tag amber">Post-Mortem Bucket</span>
            <span class="tag amber">Audit Trail</span>
          </div>
        </div>
      </div>

      <div class="node-card" style="background: #f1f5f9; border-color: #cbd5e1; margin-top: 8px;">
        <div class="node-head">
          <span class="node-icon">⚡</span>
          <span class="node-name">Live Endpoint</span>
        </div>
        <p class="node-text" style="font-family: 'JetBrains Mono', monospace; font-size: 11px; color: #0284c7;">https://xpv9fgm2cc.us-east-1.awsapprunner.com</p>
      </div>
    </div>

  </div>

  <!-- FOOTER -->
  <div class="footer">
    <div class="footer-left">
      <div class="dot"></div>
      <span>IncidentTwin • Autonomous Site Reliability Engineering Digital Twin</span>
    </div>
    <div>Multi-Region Distributed SQL • Amazon Bedrock AI • 1-Click Human Approval Gateway • Live on AWS App Runner</div>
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
        "--window-size=1920,1080",
        f"--screenshot={png_out}",
        f"file://{temp_html_path}"
    ]

    print(f"==> Rendering White-Background Architecture Diagram to {png_out}...")
    subprocess.run(chrome_cmd, check=True)

    if desktop_png.parent.exists():
        shutil.copyfile(png_out, desktop_png)
        print(f"==> Copied to {desktop_png}")

    os.remove(temp_html_path)
    print("==> Architecture Diagram PNG generation complete!")

if __name__ == "__main__":
    main()
