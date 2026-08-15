#!/usr/bin/env python3
"""
Builds the IncidentTwin Executive Presentation PDF using headless Chrome.
Includes high-contrast PPT-friendly styling, Mermaid architecture diagrams, and Thank You slide.
"""

import subprocess
import tempfile
import os
from pathlib import Path

HTML_CONTENT = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>IncidentTwin - Executive Presentation</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=Outfit:wght@500;600;700;800;900&family=JetBrains+Mono:wght@500;700&display=swap" rel="stylesheet">
  <script src="https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.min.js"></script>
  <script>
    mermaid.initialize({
      startOnLoad: true,
      theme: 'dark',
      themeVariables: {
        darkMode: true,
        background: '#111827',
        primaryColor: '#4f46e5',
        primaryTextColor: '#ffffff',
        primaryBorderColor: '#818cf8',
        lineColor: '#38bdf8',
        secondaryColor: '#0e7490',
        tertiaryColor: '#1f2937',
        fontFamily: 'Plus Jakarta Sans, sans-serif',
        fontSize: '14px'
      }
    });
  </script>
  <style>
    :root {
      --bg-color: #0b0f19;
      --card-bg: #131c2e;
      --card-border: #23324d;
      --accent-blue: #38bdf8;
      --accent-indigo: #818cf8;
      --accent-green: #34d399;
      --accent-amber: #fbbf24;
      --accent-rose: #f87171;
      --text-main: #ffffff;
      --text-muted: #cbd5e1;
      --text-dim: #94a3b8;
    }

    * {
      box-sizing: border-box;
      margin: 0;
      padding: 0;
    }

    body {
      background: var(--bg-color);
      font-family: 'Plus Jakarta Sans', sans-serif;
      color: var(--text-main);
      margin: 0;
      padding: 0;
      -webkit-font-smoothing: antialiased;
    }

    /* Standard 16:9 Presentation Slide */
    .slide {
      width: 1920px;
      height: 1080px;
      padding: 60px 80px;
      position: relative;
      overflow: hidden;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      page-break-after: always;
      break-after: page;
      background: #0b0f19;
      box-sizing: border-box;
    }

    .slide-content {
      position: relative;
      z-index: 1;
      height: 100%;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
    }

    /* Slide Header */
    .slide-header {
      margin-bottom: 24px;
    }

    .badge-pill {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      font-family: 'JetBrains Mono', monospace;
      font-size: 14px;
      font-weight: 700;
      color: #38bdf8;
      background: rgba(56, 189, 248, 0.15);
      border: 1px solid rgba(56, 189, 248, 0.4);
      padding: 6px 16px;
      border-radius: 9999px;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      margin-bottom: 12px;
    }

    .badge-pill.green {
      color: #34d399;
      background: rgba(52, 211, 153, 0.15);
      border-color: rgba(52, 211, 153, 0.4);
    }

    .badge-pill.indigo {
      color: #a5b4fc;
      background: rgba(129, 140, 248, 0.15);
      border-color: rgba(129, 140, 248, 0.4);
    }

    .slide-title {
      font-family: 'Outfit', sans-serif;
      font-size: 48px;
      font-weight: 800;
      letter-spacing: -0.02em;
      color: #ffffff;
      line-height: 1.15;
      margin-bottom: 8px;
    }

    .slide-subtitle {
      font-size: 20px;
      color: var(--text-muted);
      font-weight: 500;
      line-height: 1.45;
    }

    /* Footer */
    .slide-footer {
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding-top: 18px;
      border-top: 1px solid var(--card-border);
      font-size: 15px;
      color: var(--text-dim);
    }

    .brand-mark {
      font-family: 'Outfit', sans-serif;
      font-weight: 800;
      font-size: 16px;
      color: #ffffff;
      display: flex;
      align-items: center;
      gap: 10px;
    }

    .brand-dot {
      width: 10px;
      height: 10px;
      border-radius: 50%;
      background: var(--accent-blue);
      box-shadow: 0 0 12px var(--accent-blue);
    }

    /* Grids */
    .grid-2 {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 30px;
      flex: 1;
      align-items: stretch;
      margin-bottom: 20px;
    }

    .grid-3 {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 28px;
      flex: 1;
      align-items: stretch;
      margin-bottom: 20px;
    }

    .grid-4 {
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 24px;
      flex: 1;
      align-items: stretch;
      margin-bottom: 20px;
    }

    /* Presentation Cards */
    .card {
      background: var(--card-bg);
      border: 1px solid var(--card-border);
      border-radius: 20px;
      padding: 30px 32px;
      display: flex;
      flex-direction: column;
      justify-content: flex-start;
      position: relative;
    }

    .card::before {
      content: "";
      position: absolute;
      top: 0;
      left: 0;
      right: 0;
      height: 4px;
      background: linear-gradient(90deg, #6366f1, #38bdf8);
      border-top-left-radius: 20px;
      border-top-right-radius: 20px;
    }

    .card.green::before {
      background: linear-gradient(90deg, #10b981, #38bdf8);
    }

    .card.amber::before {
      background: linear-gradient(90deg, #f59e0b, #f43f5e);
    }

    .card-icon {
      font-size: 38px;
      margin-bottom: 14px;
      display: inline-block;
    }

    .card-h {
      font-family: 'Outfit', sans-serif;
      font-size: 24px;
      font-weight: 700;
      color: #ffffff;
      margin-bottom: 12px;
      line-height: 1.25;
    }

    .card-p {
      font-size: 16.5px;
      color: var(--text-muted);
      line-height: 1.6;
    }

    .card-p strong {
      color: #ffffff;
    }

    .metric-hero {
      font-family: 'Outfit', sans-serif;
      font-size: 64px;
      font-weight: 900;
      color: #38bdf8;
      line-height: 1;
      margin-bottom: 8px;
    }

    .metric-sub {
      font-size: 16px;
      color: var(--text-muted);
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.05em;
    }

    .pill-list {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-top: 18px;
    }

    .pill {
      font-family: 'JetBrains Mono', monospace;
      font-size: 13px;
      font-weight: 600;
      background: rgba(255, 255, 255, 0.07);
      border: 1px solid rgba(255, 255, 255, 0.15);
      padding: 6px 14px;
      border-radius: 8px;
      color: #e2e8f0;
    }

    .pill.highlight {
      background: rgba(99, 102, 241, 0.2);
      border-color: rgba(129, 140, 248, 0.5);
      color: #c7d2fe;
    }

    .pill.green {
      background: rgba(16, 185, 129, 0.2);
      border-color: rgba(52, 211, 153, 0.5);
      color: #a7f3d0;
    }

    /* Mermaid Containers */
    .mermaid-box {
      background: #111827;
      border: 1px solid var(--card-border);
      border-radius: 20px;
      padding: 24px;
      flex: 1;
      display: flex;
      align-items: center;
      justify-content: center;
      overflow: hidden;
      margin-bottom: 20px;
    }

    .mermaid {
      width: 100%;
      height: 100%;
      display: flex;
      justify-content: center;
      align-items: center;
    }

    .mermaid svg {
      width: 100% !important;
      max-height: 560px !important;
      height: auto !important;
    }

    @page {
      size: 1920px 1080px;
      margin: 0;
    }

    @media print {
      html, body {
        width: 1920px !important;
        height: auto !important;
        background: #0b0f19 !important;
        -webkit-print-color-adjust: exact !important;
        print-color-adjust: exact !important;
      }
      .slide {
        width: 1920px !important;
        height: 1080px !important;
        margin: 0 !important;
        padding: 60px 80px !important;
        page-break-after: always !important;
        break-after: page !important;
      }
      .slide:last-of-type, .slide:last-child {
        page-break-after: avoid !important;
        break-after: avoid !important;
      }
    }
  </style>
</head>
<body>

  <!-- SLIDE 1: Title & Executive Summary -->
  <section class="slide" id="slide-1">
    <div class="slide-content">
      <div class="slide-header">
        <span class="badge-pill indigo">⚡ Autonomous Site Reliability Engineering</span>
      </div>

      <div style="flex: 1; display: flex; flex-direction: column; justify-content: center; max-width: 1550px;">
        <h1 style="font-family: 'Outfit', sans-serif; font-size: 80px; font-weight: 900; line-height: 1.05; letter-spacing: -0.03em; margin-bottom: 20px; color: #ffffff;">
          IncidentTwin
        </h1>
        <p style="font-size: 28px; color: #94a3b8; font-weight: 500; line-height: 1.45; margin-bottom: 40px; max-width: 1300px;">
          Autonomous SRE Digital Twin for Cloud Microservices with Multi-Agent Swarm Intelligence, Zero-Loss State on CockroachDB & Self-Healing Cloud Mitigations.
        </p>

        <div style="display: flex; gap: 28px;">
          <div class="card" style="flex: 1; padding: 26px 32px; border-left: 4px solid #6366f1;">
            <div class="metric-hero">&lt; 30s</div>
            <div class="metric-sub">Mean Time To Detection & Triage</div>
          </div>
          <div class="card" style="flex: 1; padding: 26px 32px; border-left: 4px solid #06b6d4;">
            <div class="metric-hero">0 Loss</div>
            <div class="metric-sub">CockroachDB Raft Consensus State</div>
          </div>
          <div class="card" style="flex: 1; padding: 26px 32px; border-left: 4px solid #10b981;">
            <div class="metric-hero">100%</div>
            <div class="metric-sub">Human-in-the-Loop Safe Approval Gate</div>
          </div>
        </div>
      </div>

      <div class="slide-footer">
        <div class="brand-mark"><div class="brand-dot"></div> IncidentTwin • AWS & CockroachDB Cloud Architecture</div>
        <div>Next-Generation Autonomous Cloud Reliability</div>
      </div>
    </div>
  </section>

  <!-- SLIDE 2: The SRE Crisis -->
  <section class="slide" id="slide-2">
    <div class="slide-content">
      <div class="slide-header">
        <span class="badge-pill">🚨 The Problem</span>
        <h2 class="slide-title">The SRE Crisis: MTTR Latency in Modern Cloud</h2>
        <p class="slide-subtitle">Why traditional dashboards and static documentation break down during P1 outages.</p>
      </div>

      <div class="grid-3">
        <div class="card">
          <div class="card-icon">⚡</div>
          <h3 class="card-h">Telemetry Overload</h3>
          <p class="card-p">SREs are flooded with tens of thousands of raw logs, metrics, and trace spans across CloudWatch and APMs during critical outages, creating severe alert fatigue and delayed triage.</p>
          <div class="pill-list">
            <span class="pill">Alert Fatigue</span>
            <span class="pill">Context Switching</span>
          </div>
        </div>

        <div class="card">
          <div class="card-icon">📖</div>
          <h3 class="card-h">Static & Stale SOPs</h3>
          <p class="card-p">Standard Operating Procedures are buried across outdated Confluence pages and wikis, forcing on-call engineers into manual, error-prone trial-and-error diagnosis.</p>
          <div class="pill-list">
            <span class="pill">Outdated Runbooks</span>
            <span class="pill">Manual Diagnosis</span>
          </div>
        </div>

        <div class="card">
          <div class="card-icon">💥</div>
          <h3 class="card-h">Split-Brain State Loss</h3>
          <p class="card-p">Traditional in-memory agents lose their entire call stack, investigation history, and in-flight incident state when network partitions or regional worker node crashes occur.</p>
          <div class="pill-list">
            <span class="pill">Lost Context</span>
            <span class="pill">Process Failure</span>
          </div>
        </div>
      </div>

      <div class="slide-footer">
        <div class="brand-mark"><div class="brand-dot"></div> IncidentTwin • Problem Statement</div>
        <div>Industry Challenges Driving Autonomous SRE</div>
      </div>
    </div>
  </section>

  <!-- SLIDE 3: Multi-Agent AI & Swarm Orchestration -->
  <section class="slide" id="slide-3">
    <div class="slide-content">
      <div class="slide-header">
        <span class="badge-pill">🤖 Frontier AI & Multi-Agent Swarm</span>
        <h2 class="slide-title">Multi-Agent Swarm Intelligence on Amazon Bedrock</h2>
        <p class="slide-subtitle">A collaborative 4-agent LangGraph execution graph replacing brittle playbooks with autonomous reasoning.</p>
      </div>

      <div class="grid-4">
        <div class="card">
          <div class="card-icon">🚨</div>
          <h3 class="card-h">1. Anomaly Detector</h3>
          <p class="card-p">Ingests high-frequency OpenTelemetry MELT streams and CloudWatch alarms, performing statistical thresholding and blast-radius mapping.</p>
          <div class="pill-list">
            <span class="pill highlight">Signal Ingest</span>
            <span class="pill">Blast Radius</span>
          </div>
        </div>

        <div class="card">
          <div class="card-icon">🗺️</div>
          <h3 class="card-h">2. Context & Root Cause</h3>
          <p class="card-p">Queries live CMDB service dependencies in CockroachDB, isolates bottleneck nodes, and performs multi-metric correlation via Claude 3.5 Sonnet.</p>
          <div class="pill-list">
            <span class="pill highlight">Claude 3.5</span>
            <span class="pill">CMDB Topology</span>
          </div>
        </div>

        <div class="card">
          <div class="card-icon">🛠️</div>
          <h3 class="card-h">3. Mitigator & Gate</h3>
          <p class="card-p">Matches active symptoms against vector SOP runbooks, formulates a deterministic execution plan, and enforces a durable Human-in-the-Loop gate.</p>
          <div class="pill-list">
            <span class="pill highlight">Safe HITL</span>
            <span class="pill">SOP Synthesis</span>
          </div>
        </div>

        <div class="card">
          <div class="card-icon">🧠</div>
          <h3 class="card-h">4. Post-Mortem Learner</h3>
          <p class="card-p">Validates metric recovery post-fix, generates comprehensive post-mortems, and transactionally commits new vector rules into CockroachDB.</p>
          <div class="pill-list">
            <span class="pill green">pgvector Writeback</span>
            <span class="pill">Zero Repeat Bug</span>
          </div>
        </div>
      </div>

      <div class="slide-footer">
        <div class="brand-mark"><div class="brand-dot"></div> IncidentTwin • Agent Swarm Core</div>
        <div>LangGraph Cyclical DAG • Amazon Bedrock Claude 3.5 Sonnet</div>
      </div>
    </div>
  </section>

  <!-- SLIDE 4: Context Management & Zero-Loss State on CockroachDB -->
  <section class="slide" id="slide-4">
    <div class="slide-content">
      <div class="slide-header">
        <span class="badge-pill green">🛡️ Zero-Loss Distributed State</span>
        <h2 class="slide-title">Context Management & Resilience on CockroachDB</h2>
        <p class="slide-subtitle">Transactional state persistence ensures the multi-agent swarm survives process crashes and cloud failovers.</p>
      </div>

      <div class="grid-3">
        <div class="card green">
          <div class="card-icon">💾</div>
          <h3 class="card-h">ACID Checkpointing</h3>
          <p class="card-p">Every node transition in the LangGraph execution graph is committed into CockroachDB with ACID transactions. If an agent process is killed mid-flight, the replacement worker resumes from the exact checkpoint without losing context.</p>
          <div class="pill-list">
            <span class="pill green">Atomic State</span>
            <span class="pill">Crash Proof</span>
          </div>
        </div>

        <div class="card green">
          <div class="card-icon">🗺️</div>
          <h3 class="card-h">Live CMDB Topology</h3>
          <p class="card-p">Complete service topology, upstream/downstream dependencies, and real-time health signals (<code>ci_health</code>) are maintained in CockroachDB, powering instant topological blast-radius visual maps in the SRE UI.</p>
          <div class="pill-list">
            <span class="pill green">CMDB Topology</span>
            <span class="pill">Multi-Region Raft</span>
          </div>
        </div>

        <div class="card green">
          <div class="card-icon">🔄</div>
          <h3 class="card-h">ITSM State Reconciliation</h3>
          <p class="card-p">Bidirectional mirror of enterprise ServiceNow tickets (<code>snow_tickets</code>) stored natively in CockroachDB. Reconciles state across disparate platforms while guaranteeing local consistency during upstream outages.</p>
          <div class="pill-list">
            <span class="pill green">ServiceNow Sync</span>
            <span class="pill">Dual-Write Safe</span>
          </div>
        </div>
      </div>

      <div class="slide-footer">
        <div class="brand-mark"><div class="brand-dot"></div> IncidentTwin • CockroachDB State Engine</div>
        <div>Multi-Region Raft Consensus • Zero Split-Brain State</div>
      </div>
    </div>
  </section>

  <!-- SLIDE 5: Adaptive AI Memory & Continuous Learning -->
  <section class="slide" id="slide-5">
    <div class="slide-content">
      <div class="slide-header">
        <span class="badge-pill indigo">🧠 Adaptive Failure-Aware Memory</span>
        <h2 class="slide-title">Continuous Institutional Learning via pgvector</h2>
        <p class="slide-subtitle">IncidentTwin writes lessons learned back into high-dimensional vector memory, getting smarter with every outage.</p>
      </div>

      <div class="grid-3">
        <div class="card">
          <div class="card-icon">🔍</div>
          <h3 class="card-h">1536-dim Hybrid Vector Search</h3>
          <p class="card-p">Standard Operating Procedures (SOPs) and historical incident post-mortems are indexed as 1536-dimensional embeddings in CockroachDB Cloud via native <code>pgvector</code>, enabling sub-millisecond semantic retrieval.</p>
          <div class="pill-list">
            <span class="pill highlight">Amazon Titan Embeddings</span>
            <span class="pill">pgvector L2 Distance</span>
          </div>
        </div>

        <div class="card amber">
          <div class="card-icon">🚫</div>
          <h3 class="card-h">Negative Memory & Failure Avoidance</h3>
          <p class="card-p">Unlike generic RAG that only looks for keyword similarity, IncidentTwin filters out strategies tagged with <code>outcome = 'FAILED'</code>, explicitly preventing agents from re-attempting failed remediation playbooks.</p>
          <div class="pill-list">
            <span class="pill">Negative Guardrails</span>
            <span class="pill">Confidence Filtering</span>
          </div>
        </div>

        <div class="card green">
          <div class="card-icon">📈</div>
          <h3 class="card-h">Autonomous Rule Writebacks</h3>
          <p class="card-p">When human SREs approve a novel mitigation or provide override feedback, the Post-Mortem Learner automatically synthesizes a new remediation rule, storing it with semantic embeddings for immediate future recall.</p>
          <div class="pill-list">
            <span class="pill green">Institutional Memory</span>
            <span class="pill">Zero Repeat Failures</span>
          </div>
        </div>
      </div>

      <div class="slide-footer">
        <div class="brand-mark"><div class="brand-dot"></div> IncidentTwin • Vector Intelligence</div>
        <div>CockroachDB Cloud pgvector • Continuous Institutional Memory</div>
      </div>
    </div>
  </section>

  <!-- SLIDE 6: Technical Flow Architecture (Mermaid) -->
  <section class="slide" id="slide-6">
    <div class="slide-content">
      <div class="slide-header">
        <span class="badge-pill">🏗️ System Architecture</span>
        <h2 class="slide-title">End-to-End Technical Architecture</h2>
        <p class="slide-subtitle">Integrated data flow between Cloud Telemetry, LangGraph Swarm, CockroachDB Memory, and the SRE Command Center.</p>
      </div>

      <div class="mermaid-box">
        <div class="mermaid">
flowchart LR
    subgraph Ingest ["📊 1. Ingestion Layer"]
        CW["Amazon CloudWatch\n(p99 Alarms & Logs)"]
        EB["EventBridge / Webhooks\n(Incident Ingestion)"]
        SNOW["ServiceNow ITSM\n(Ticket Sync)"]
    end

    subgraph Swarm ["🤖 2. Multi-Agent Swarm (FastAPI + LangGraph)"]
        Detect["🚨 Anomaly Detector"]
        Context["🗺️ Context Agent"]
        Memory["🧠 Memory Agent (RAG)"]
        Mitigate["🛠️ Mitigator & HITL Gate"]
        Learner["📝 Post-Mortem Learner"]
    end

    subgraph StateStore ["🪳 3. CockroachDB Cloud (Durable Consensus)"]
        State["💾 workflow_state (Checkpoints)"]
        CMDB["🗺️ cmdb_services (Topology)"]
        Vec["🧠 pgvector (1536d Memory)"]
        Tickets["📑 snow_tickets (ITSM Mirror)"]
    end

    subgraph AI ["☁️ 4. AWS AI Core"]
        Bedrock["Amazon Bedrock\n(Claude 3.5 Sonnet)"]
        Titan["Amazon Titan\n(Text Embeddings)"]
    end

    subgraph UI ["💻 5. SRE Command Center"]
        Dashboard["React 18 Command Center\n(Live Topology & Approval)"]
    end

    CW --> EB --> Detect
    SNOW <--> Tickets --> Detect
    Detect --> State --> Context
    Context <--> CMDB
    Context --> Memory
    Memory <--> Titan
    Memory <--> Vec
    Memory --> Mitigate
    Mitigate <--> Bedrock
    Mitigate <--> Dashboard
    Mitigate --> Learner
    Learner --> Vec
    Learner --> State
        </div>
      </div>

      <div class="slide-footer">
        <div class="brand-mark"><div class="brand-dot"></div> IncidentTwin • Technical Flow Architecture</div>
        <div>LangGraph • CockroachDB Cloud • Amazon Bedrock</div>
      </div>
    </div>
  </section>

  <!-- SLIDE 7: Deployment Architecture (Mermaid) -->
  <section class="slide" id="slide-7">
    <div class="slide-content">
      <div class="slide-header">
        <span class="badge-pill green">☁️ Cloud Topology</span>
        <h2 class="slide-title">AWS & CockroachDB Deployment Architecture</h2>
        <p class="slide-subtitle">Production deployment topology spanning AWS App Runner, Amazon ECR, Amazon Bedrock, and CockroachDB Multi-Region Cloud.</p>
      </div>

      <div class="mermaid-box">
        <div class="mermaid">
flowchart LR
    subgraph Clients ["👥 SRE Operators & Telemetry Sources"]
        Browser["🌐 SRE Web Browser\n(HTTPS / WebSockets)"]
        Microservices["🎯 Target Microservices\n(checkout-api, inventory)"]
    end

    subgraph AWS_Cloud ["☁️ AWS Cloud Infrastructure (us-east-1)"]
        ECR["📦 Amazon ECR\n(Private incidenttwin-app:latest)"]
        AppRunner["🚀 AWS App Runner Service\n(FastAPI Backend + React 18 SPA)\nPort :8080 | HTTPS Managed TLS"]
        BedrockService["🧠 Amazon Bedrock\n(Claude 3.5 Sonnet & Titan)"]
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
        </div>
      </div>

      <div class="slide-footer">
        <div class="brand-mark"><div class="brand-dot"></div> IncidentTwin • Cloud Topology</div>
        <div>AWS App Runner • Amazon ECR • CockroachDB Serverless</div>
      </div>
    </div>
  </section>

  <!-- SLIDE 8: AWS + CockroachDB Cloud Synergy -->
  <section class="slide" id="slide-8">
    <div class="slide-content">
      <div class="slide-header">
        <span class="badge-pill green">🤝 Cloud Ecosystem Synergy</span>
        <h2 class="slide-title">Why AWS + CockroachDB Is the Ideal Stack</h2>
        <p class="slide-subtitle">Unmatched developer velocity, zero operational overhead, and multi-region fault tolerance.</p>
      </div>

      <div class="grid-3">
        <div class="card green">
          <div class="card-icon">🪳</div>
          <h3 class="card-h">CockroachDB Cloud Advantages</h3>
          <p class="card-p">
            • <strong>Unified Data & Vector Store</strong>: Transactional state and 1536d vector embeddings live in one single database engine.<br><br>
            • <strong>Zero Split-Brain Outages</strong>: Built-in Raft consensus guarantees ACID safety during regional cloud failovers.<br><br>
            • <strong>Elastic Serverless Scaling</strong>: Automatic scaling from 0 to peak without manual sharding or replica configuration.
          </p>
          <div class="pill-list">
            <span class="pill green">pgvector</span>
            <span class="pill green">Multi-Region ACID</span>
          </div>
        </div>

        <div class="card">
          <div class="card-icon">☁️</div>
          <h3 class="card-h">AWS Infrastructure Advantages</h3>
          <p class="card-p">
            • <strong>1-Click App Runner Deploy</strong>: Serverless container execution with automated TLS, auto-scaling, and health monitoring.<br><br>
            • <strong>Amazon Bedrock Intelligence</strong>: Enterprise-grade Claude 3.5 Sonnet inference with zero model training data retention.<br><br>
            • <strong>EventBridge Integration</strong>: Native event bus triggering incident swarm triage from CloudWatch telemetry alarms.
          </p>
          <div class="pill-list">
            <span class="pill highlight">AWS App Runner</span>
            <span class="pill highlight">Amazon Bedrock</span>
          </div>
        </div>

        <div class="card amber">
          <div class="card-icon">⚡</div>
          <h3 class="card-h">Operator Experience & Safety</h3>
          <p class="card-p">
            • <strong>Single-Port Unified Container</strong>: React 18 SPA and FastAPI backend run seamlessly inside a lightweight container.<br><br>
            • <strong>NL2SQL Query Agent</strong>: SREs query complex telemetry and database state in plain English.<br><br>
            • <strong>Built-in Chaos Simulator</strong>: Instant 1-click chaos injection to prove resilience in production rehearsals.
          </p>
          <div class="pill-list">
            <span class="pill">NL2SQL Assistant</span>
            <span class="pill">Chaos Ready</span>
          </div>
        </div>
      </div>

      <div class="slide-footer">
        <div class="brand-mark"><div class="brand-dot"></div> IncidentTwin • Platform Synergy</div>
        <div>AWS App Runner & CockroachDB Cloud Production Benefits</div>
      </div>
    </div>
  </section>

  <!-- SLIDE 9: Thank You & Live Demo Q&A -->
  <section class="slide" id="slide-9">
    <div class="slide-content">
      <div class="slide-header">
        <span class="badge-pill green">🚀 Live Application & Demonstration</span>
      </div>

      <div style="flex: 1; display: flex; flex-direction: column; justify-content: center; align-items: center; text-align: center;">
        <h1 style="font-family: 'Outfit', sans-serif; font-size: 76px; font-weight: 900; color: #ffffff; margin-bottom: 20px;">
          Thank You!
        </h1>
        <p style="font-size: 26px; color: #94a3b8; max-width: 1050px; line-height: 1.5; margin-bottom: 44px;">
          IncidentTwin unites <strong>Amazon Bedrock</strong> intelligence with <strong>CockroachDB Cloud</strong> distributed resilience to deliver the next generation of autonomous Site Reliability Engineering.
        </p>

        <div style="display: flex; gap: 24px; justify-content: center; width: 100%; max-width: 1400px;">
          <div class="card" style="flex: 1; padding: 24px 30px; text-align: left; border-left: 4px solid #38bdf8;">
            <div style="font-size: 13px; color: #94a3b8; font-weight: 700; text-transform: uppercase; margin-bottom: 6px;">Live Cloud Application</div>
            <div style="font-family: 'JetBrains Mono', monospace; font-size: 15px; color: #38bdf8; font-weight: 700;">https://xpv9fgm2cc.us-east-1.awsapprunner.com</div>
          </div>

          <div class="card" style="flex: 1; padding: 24px 30px; text-align: left; border-left: 4px solid #f87171;">
            <div style="font-size: 13px; color: #94a3b8; font-weight: 700; text-transform: uppercase; margin-bottom: 6px;">YouTube Demo Video</div>
            <div style="font-family: 'JetBrains Mono', monospace; font-size: 15px; color: #f87171; font-weight: 700;">https://youtu.be/kwHQFXjggWY</div>
          </div>

          <div class="card" style="flex: 1; padding: 24px 30px; text-align: left; border-left: 4px solid #10b981;">
            <div style="font-size: 13px; color: #94a3b8; font-weight: 700; text-transform: uppercase; margin-bottom: 6px;">Technology Core</div>
            <div style="font-family: 'JetBrains Mono', monospace; font-size: 15px; color: #34d399; font-weight: 700;">CockroachDB Cloud • AWS Bedrock</div>
          </div>
        </div>
      </div>

      <div class="slide-footer">
        <div class="brand-mark"><div class="brand-dot"></div> IncidentTwin • Autonomous SRE Command Center</div>
        <div>Live Demonstration & Technical Q&A</div>
      </div>
    </div>
  </section>

</body>
</html>
"""

def main():
    root = Path(__file__).resolve().parent.parent
    pdf_out = root / "docs" / "IncidentTwin_Presentation.pdf"
    desktop_pdf = Path("/Users/sameer_j/Desktop/IncidentTwin_Presentation.pdf")

    with tempfile.NamedTemporaryFile(suffix=".html", mode="w", delete=False) as f:
        f.write(HTML_CONTENT)
        temp_html_path = f.name

    chrome_cmd = [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "--headless",
        "--disable-gpu",
        "--no-pdf-header-footer",
        "--virtual-time-budget=6000",
        "--run-all-compositor-stages-before-draw",
        f"--print-to-pdf={pdf_out}",
        f"file://{temp_html_path}"
    ]

    print(f"==> Rendering PDF to {pdf_out}...")
    subprocess.run(chrome_cmd, check=True)
    
    # Also copy to desktop for user convenience
    if desktop_pdf.parent.exists():
        import shutil
        shutil.copyfile(pdf_out, desktop_pdf)
        print(f"==> Copied to {desktop_pdf}")

    os.remove(temp_html_path)
    print("==> Presentation PDF generation complete!")

if __name__ == "__main__":
    main()
