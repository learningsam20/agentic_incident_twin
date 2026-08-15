#!/usr/bin/env python3
"""
Generates a presentation-grade, clean SVG/HTML architecture diagram with crisp vector connectors.
Explicitly illustrates interactions between CockroachDB Cloud, AWS Services, the 6-Agent LangGraph Swarm, and ServiceNow.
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
  <title>IncidentTwin - Multi-Agent Cloud Architecture Diagram</title>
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
      background: #080c14;
      font-family: 'Plus Jakarta Sans', sans-serif;
      color: #ffffff;
      padding: 32px 48px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      overflow: hidden;
      position: relative;
      -webkit-font-smoothing: antialiased;
    }

    /* Ambient Background Lighting */
    .glow-crdb {
      position: absolute;
      bottom: 40px;
      left: 30%;
      width: 500px;
      height: 300px;
      background: radial-gradient(circle, rgba(105, 51, 255, 0.12) 0%, rgba(8, 12, 20, 0) 70%);
      pointer-events: none;
    }
    .glow-aws {
      position: absolute;
      top: 60px;
      right: 40px;
      width: 450px;
      height: 400px;
      background: radial-gradient(circle, rgba(255, 153, 0, 0.09) 0%, rgba(8, 12, 20, 0) 70%);
      pointer-events: none;
    }

    /* Header */
    .header {
      display: flex;
      justify-content: space-between;
      align-items: flex-end;
      border-bottom: 1px solid #1e293b;
      padding-bottom: 14px;
      z-index: 2;
    }
    .header h1 {
      font-family: 'Outfit', sans-serif;
      font-size: 32px;
      font-weight: 900;
      color: #ffffff;
      display: flex;
      align-items: center;
      gap: 12px;
    }
    .header p {
      font-size: 15px;
      color: #94a3b8;
      margin-top: 4px;
    }
    .badge-group {
      display: flex;
      gap: 10px;
    }
    .badge {
      font-family: 'JetBrains Mono', monospace;
      font-size: 12.5px;
      font-weight: 700;
      padding: 5px 14px;
      border-radius: 9999px;
    }
    .badge.crdb {
      background: rgba(105, 51, 255, 0.16);
      border: 1px solid rgba(105, 51, 255, 0.5);
      color: #c4b5fd;
    }
    .badge.aws {
      background: rgba(255, 153, 0, 0.16);
      border: 1px solid rgba(255, 153, 0, 0.5);
      color: #fde68a;
    }
    .badge.snow {
      background: rgba(14, 165, 233, 0.16);
      border: 1px solid rgba(14, 165, 233, 0.5);
      color: #7dd3fc;
    }

    /* Main Architecture Canvas */
    .arch-canvas {
      position: relative;
      flex: 1;
      margin: 20px 0;
      display: grid;
      grid-template-columns: 320px 1fr 340px;
      grid-template-rows: 1fr 200px;
      gap: 20px;
      z-index: 2;
    }

    /* Section Boxes */
    .section-box {
      background: #0f1626;
      border: 1px solid #1e293b;
      border-radius: 16px;
      padding: 18px;
      position: relative;
      display: flex;
      flex-direction: column;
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
      background: linear-gradient(135deg, #11152c, #141b36);
      border: 1px solid rgba(105, 51, 255, 0.4);
    }
    .section-box.aws {
      grid-column: 3 / 4;
      grid-row: 1 / 3;
      justify-content: space-between;
    }

    .sec-title {
      font-family: 'Outfit', sans-serif;
      font-size: 15px;
      font-weight: 800;
      color: #f8fafc;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      margin-bottom: 12px;
      display: flex;
      align-items: center;
      gap: 8px;
      border-bottom: 1px solid #1e293b;
      padding-bottom: 8px;
    }
    .sec-title.crdb-h {
      border-bottom-color: rgba(105, 51, 255, 0.3);
      color: #e0e7ff;
    }

    /* Card Items */
    .node-card {
      background: #131d31;
      border: 1px solid #23334d;
      border-radius: 10px;
      padding: 12px 14px;
      margin-bottom: 10px;
      position: relative;
    }
    .node-card:last-child {
      margin-bottom: 0;
    }
    .node-card.accent-aws {
      border-left: 4px solid #ff9900;
    }
    .node-card.accent-snow {
      border-left: 4px solid #38bdf8;
    }
    .node-card.accent-crdb {
      border-left: 4px solid #6933ff;
      background: #161c36;
    }
    .node-card.accent-otel {
      border-left: 4px solid #f43f5e;
    }

    .node-head {
      display: flex;
      align-items: center;
      gap: 8px;
      margin-bottom: 4px;
    }
    .node-icon {
      font-size: 18px;
    }
    .node-name {
      font-family: 'Outfit', sans-serif;
      font-size: 14.5px;
      font-weight: 700;
      color: #ffffff;
    }
    .node-text {
      font-size: 12px;
      color: #94a3b8;
      line-height: 1.4;
    }
    .tag-row {
      display: flex;
      gap: 6px;
      margin-top: 6px;
    }
    .tag {
      font-family: 'JetBrains Mono', monospace;
      font-size: 11px;
      font-weight: 600;
      background: rgba(255, 255, 255, 0.06);
      border: 1px solid rgba(255, 255, 255, 0.12);
      padding: 2px 7px;
      border-radius: 4px;
      color: #cbd5e1;
    }

    /* Swarm Grid */
    .swarm-layout {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      grid-template-rows: 1fr 1fr;
      gap: 12px;
      flex: 1;
    }
    .agent-box {
      background: #142036;
      border: 1px solid #233550;
      border-radius: 10px;
      padding: 12px 14px;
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
      height: 3px;
      background: linear-gradient(90deg, #38bdf8, #10b981);
      border-top-left-radius: 10px;
      border-top-right-radius: 10px;
    }
    .agent-title {
      font-family: 'Outfit', sans-serif;
      font-size: 14px;
      font-weight: 800;
      color: #ffffff;
      display: flex;
      align-items: center;
      gap: 6px;
      margin-bottom: 4px;
    }
    .agent-sub {
      font-size: 11px;
      color: #38bdf8;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      margin-bottom: 4px;
    }
    .agent-desc {
      font-size: 11.5px;
      color: #94a3b8;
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
      background: #171d3d;
      border: 1px solid rgba(105, 51, 255, 0.4);
      border-radius: 10px;
      padding: 10px 12px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
    }
    .crdb-head {
      font-family: 'JetBrains Mono', monospace;
      font-size: 12.5px;
      font-weight: 700;
      color: #e0e7ff;
      margin-bottom: 4px;
    }
    .crdb-desc {
      font-size: 11px;
      color: #a5b4fc;
      line-height: 1.35;
    }

    /* Dynamic SVG Overlay for Clean Connectors */
    .svg-overlay {
      position: absolute;
      top: 0;
      left: 0;
      width: 100%;
      height: 100%;
      pointer-events: none;
      z-index: 10;
    }

    /* Footer */
    .footer {
      display: flex;
      justify-content: space-between;
      align-items: center;
      border-top: 1px solid #1e293b;
      padding-top: 12px;
      font-size: 13px;
      color: #64748b;
      z-index: 2;
    }
    .footer-left {
      display: flex;
      align-items: center;
      gap: 8px;
      color: #cbd5e1;
      font-weight: 600;
    }
    .dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: #10b981;
      box-shadow: 0 0 8px #10b981;
    }
  </style>
</head>
<body>

  <div class="glow-crdb"></div>
  <div class="glow-aws"></div>

  <!-- HEADER -->
  <div class="header">
    <div>
      <h1>🪳 IncidentTwin: End-to-End System Architecture</h1>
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
            <span class="tag">p99 Alarms</span>
            <span class="tag">EventBridge</span>
          </div>
        </div>

        <div class="node-card accent-snow">
          <div class="node-head">
            <span class="node-icon">🎫</span>
            <span class="node-name">ServiceNow Table API</span>
          </div>
          <p class="node-text">Bidirectional incident sync, Configuration Item (CI) normalization, and automated state updates.</p>
          <div class="tag-row">
            <span class="tag">REST Table API</span>
            <span class="tag">CI Graph</span>
          </div>
        </div>

        <div class="node-card accent-otel">
          <div class="node-head">
            <span class="node-icon">🎯</span>
            <span class="node-name">OpenTelemetry (MELT)</span>
          </div>
          <p class="node-text">Live metrics and distributed traces from microservices (<code>checkout-api</code>, <code>inventory</code>).</p>
          <div class="tag-row">
            <span class="tag">OTel Stream</span>
            <span class="tag">Trace Context</span>
          </div>
        </div>
      </div>

      <div class="node-card" style="background: #09101d; border-color: #1e293b; margin-top: 10px;">
        <div class="node-head">
          <span class="node-icon">👥</span>
          <span class="node-name">SRE Command Center</span>
        </div>
        <p class="node-text">React 18 SPA with React Flow blast-radius map, Apache ECharts, and 1-click Approval Gateway.</p>
      </div>
    </div>

    <!-- 2. 6-AGENT SWARM (CENTER TOP) -->
    <div class="section-box swarm">
      <div class="sec-title">🤖 2. 6-Agent LangGraph Swarm (FastAPI Runtime)</div>
      
      <div class="swarm-layout">
        <!-- 1. Detector -->
        <div class="agent-box">
          <div>
            <div class="agent-title">🚨 Anomaly Detector</div>
            <div class="agent-sub">Signal Triage</div>
            <p class="agent-desc">Ingests CloudWatch & OTel telemetry alarms, flags threshold breaches, and starts the DAG.</p>
          </div>
          <div class="tag" style="align-self: flex-start;">CloudWatch Trigger</div>
        </div>

        <!-- 2. Context -->
        <div class="agent-box">
          <div>
            <div class="agent-title">🗺️ Context Agent</div>
            <div class="agent-sub">Topology Traversal</div>
            <p class="agent-desc">Traverses CockroachDB CMDB dependency trees to isolate faulty nodes and cascade impact.</p>
          </div>
          <div class="tag" style="align-self: flex-start;">cmdb_services</div>
        </div>

        <!-- 3. Memory -->
        <div class="agent-box">
          <div>
            <div class="agent-title">🧠 Memory & SOP</div>
            <div class="agent-sub">pgvector Recall</div>
            <p class="agent-desc">Searches 1536d vector memory for SOPs while filtering out historically failed mitigations.</p>
          </div>
          <div class="tag" style="align-self: flex-start;">Negative RAG Filter</div>
        </div>

        <!-- 4. Mitigator -->
        <div class="agent-box">
          <div>
            <div class="agent-title">🛠️ Mitigator Agent</div>
            <div class="agent-sub">Bedrock Synthesis</div>
            <p class="agent-desc">Synthesizes remediation runbooks with Bedrock models and pauses at the Human Approval Gate.</p>
          </div>
          <div class="tag" style="align-self: flex-start;">Amazon Bedrock</div>
        </div>

        <!-- 5. Learner -->
        <div class="agent-box">
          <div>
            <div class="agent-title">📝 Post-Mortem Learner</div>
            <div class="agent-sub">Continuous Learning</div>
            <p class="agent-desc">Validates SLA recovery, archives S3 post-mortems, and transactionally commits new vector rules.</p>
          </div>
          <div class="tag" style="align-self: flex-start;">pgvector Writeback</div>
        </div>

        <!-- 6. NL2SQL -->
        <div class="agent-box">
          <div>
            <div class="agent-title">💬 NL2SQL Query Agent</div>
            <div class="agent-sub">SRE Assistant</div>
            <p class="agent-desc">Translates conversational operator queries into verified CockroachDB SQL queries.</p>
          </div>
          <div class="tag" style="align-self: flex-start;">information_schema</div>
        </div>
      </div>
    </div>

    <!-- 3. COCKROACHDB DATA & CONSENSUS ENGINE (CENTER BOTTOM) -->
    <div class="section-box crdb">
      <div class="sec-title crdb-h">🪳 3. CockroachDB Cloud (Distributed Memory & Multi-Region Consensus)</div>

      <div class="crdb-grid">
        <div class="crdb-card">
          <div class="crdb-head">💾 workflow_state</div>
          <p class="crdb-desc">ACID serializable checkpoints on every node. Hard-killing the worker (<code>kill -9</code>) produces <strong>0 lost state</strong>.</p>
          <span class="tag" style="margin-top: 6px; background: rgba(105, 51, 255, 0.2); border-color: rgba(105, 51, 255, 0.4);">Raft Consensus</span>
        </div>

        <div class="crdb-card">
          <div class="crdb-head">🧠 incident_memory</div>
          <p class="crdb-desc">Native <code>pgvector</code> 1536d vector index storing SOPs & historical post-mortems with outcome classification.</p>
          <span class="tag" style="margin-top: 6px; background: rgba(105, 51, 255, 0.2); border-color: rgba(105, 51, 255, 0.4);">VECTOR(1536)</span>
        </div>

        <div class="crdb-card">
          <div class="crdb-head">🗺️ cmdb_services</div>
          <p class="crdb-desc">Relational dependency graph, upstream/downstream topology, and real-time Configuration Item health metrics.</p>
          <span class="tag" style="margin-top: 6px; background: rgba(105, 51, 255, 0.2); border-color: rgba(105, 51, 255, 0.4);">Relational Graph</span>
        </div>

        <div class="crdb-card">
          <div class="crdb-head">📑 snow_tickets</div>
          <p class="crdb-desc">Bidirectional local mirror of enterprise ServiceNow tickets for offline resilience and transactional consistency.</p>
          <span class="tag" style="margin-top: 6px; background: rgba(105, 51, 255, 0.2); border-color: rgba(105, 51, 255, 0.4);">ITSM Mirror</span>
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
            <span class="tag">Foundation Models</span>
            <span class="tag">Titan Embeddings</span>
          </div>
        </div>

        <div class="node-card accent-aws">
          <div class="node-head">
            <span class="node-icon">🚀</span>
            <span class="node-name">AWS App Runner</span>
          </div>
          <p class="node-text">Serverless container runtime hosting FastAPI + React 18 SPA on port <code>:8080</code> with managed TLS.</p>
          <div class="tag-row">
            <span class="tag">Port :8080</span>
            <span class="tag">Live HTTPS</span>
          </div>
        </div>

        <div class="node-card accent-aws">
          <div class="node-head">
            <span class="node-icon">📦</span>
            <span class="node-name">Amazon ECR</span>
          </div>
          <p class="node-text">Private container repository holding hardened multi-stage <code>linux/amd64</code> images.</p>
          <div class="tag-row">
            <span class="tag">incidenttwin-app</span>
            <span class="tag">IAM Roles</span>
          </div>
        </div>

        <div class="node-card accent-aws">
          <div class="node-head">
            <span class="node-icon">🗄️</span>
            <span class="node-name">Amazon S3</span>
          </div>
          <p class="node-text">Immutable storage archiving structured incident post-mortems, telemetry dumps, and audit logs.</p>
          <div class="tag-row">
            <span class="tag">Post-Mortem Bucket</span>
            <span class="tag">Audit Trail</span>
          </div>
        </div>
      </div>

      <div class="node-card" style="background: #09101d; border-color: #1e293b; margin-top: 10px;">
        <div class="node-head">
          <span class="node-icon">⚡</span>
          <span class="node-name">Live Endpoint</span>
        </div>
        <p class="node-text" style="font-family: 'JetBrains Mono', monospace; font-size: 11px; color: #38bdf8;">https://xpv9fgm2cc.us-east-1.awsapprunner.com</p>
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

    print(f"==> Rendering Clean Architecture Diagram to {png_out}...")
    subprocess.run(chrome_cmd, check=True)

    if desktop_png.parent.exists():
        shutil.copyfile(png_out, desktop_png)
        print(f"==> Copied to {desktop_png}")

    os.remove(temp_html_path)
    print("==> Architecture Diagram PNG generation complete!")

if __name__ == "__main__":
    main()
