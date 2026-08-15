import { useState } from 'react';
import { Link } from 'react-router-dom';

interface FAQItem {
  question: string;
  answer: string;
  category: 'architecture' | 'memory' | 'remediation' | 'aws';
}

const FAQS: FAQItem[] = [
  {
    category: 'architecture',
    question: 'How does IncidentTwin achieve zero-loss crash resilience?',
    answer: 'IncidentTwin checkpoints the agent graph execution state into CockroachDB (workflow_state table) using atomic ACID transactions after every single node (context, memory, diagnosis, approval). If the worker container crashes or is killed by Kubernetes OOM (or chaos kill -9), the restarted process reads the active checkpoint and resumes mid-flight with zero state loss.',
  },
  {
    category: 'memory',
    question: 'How does the Memory Agent avoid repeating past failed actions?',
    answer: 'During the memory recall phase, the agent executes a hybrid vector search using CockroachDB\'s native VECTOR(1536) index with the <-> (L2 distance) operator over incident_memory. Crucially, the query enforces WHERE outcome != \'FAILED\' for recommendations, while explicitly identifying the nearest FAILED action to surface it as an "Avoided Action" warning in the approval gateway.',
  },
  {
    category: 'remediation',
    question: 'What is Blast-Radius Cascade Resolution?',
    answer: 'When a root cause is remediated (e.g. database connection pool exhaustion), multiple upstream services and tickets may have been triggered by that single event. When an operator clicks "Approve & also resolve related", IncidentTwin executes the fix and in an atomic batch query updates all correlated same-root-cause incidents to RESOLVED, marks CIs as HEALTHY, and asynchronously resolves corresponding ServiceNow tickets.',
  },
  {
    category: 'aws',
    question: 'What AWS services are integrated with IncidentTwin?',
    answer: 'IncidentTwin integrates with Amazon Bedrock (Claude 3.5 Sonnet for reasoning and Titan for vector embeddings), Amazon CloudWatch (p99 latency alarms and metric streams), Amazon EventBridge (incident event routing), Amazon S3 (post-mortem document archives), and AWS App Runner / ECS Fargate for containerized execution.',
  },
  {
    category: 'architecture',
    question: 'What is the Managed CockroachDB MCP Server?',
    answer: 'IncidentTwin connects to the Model Context Protocol (MCP) server running against CockroachDB Cloud. This allows the Context Agent to safely introspect table schemas, query live CMDB service dependencies, and retrieve cluster health without hardcoded queries.',
  },
  {
    category: 'memory',
    question: 'What is the difference between Episodic and Semantic Memory?',
    answer: 'Episodic Memory (incident_memory) stores concrete historical incident traces, symptoms, and validated execution outcomes. Semantic Memory (semantic_memory) stores generalized domain rules, synthesized operating principles, and operator override patterns that are promoted after repeated successful human validations.',
  },
];

export default function HelpPage() {
  const [activeTab, setActiveTab] = useState<'features' | 'howto' | 'integrations' | 'faq'>('features');
  const [search, setSearch] = useState('');
  const [openFaq, setOpenFaq] = useState<number | null>(null);

  const filteredFaqs = FAQS.filter(
    (f) =>
      f.question.toLowerCase().includes(search.toLowerCase()) ||
      f.answer.toLowerCase().includes(search.toLowerCase()) ||
      f.category.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div className="dash" style={{ maxWidth: 1200, margin: '0 auto', paddingBottom: 40 }}>
      {/* Hero Header */}
      <div className="panel" style={{ background: 'linear-gradient(135deg, rgba(105, 51, 255, 0.12) 0%, rgba(0, 196, 141, 0.08) 100%)', border: '1px solid var(--accent)' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 16 }}>
          <div>
            <h1 style={{ fontSize: 24, fontWeight: 700, margin: 0, color: 'var(--text)' }}>
              IncidentTwin Documentation &amp; Help Center
            </h1>
            <p style={{ margin: '6px 0 0 0', color: 'var(--text-muted)', fontSize: 13 }}>
              Autonomous SRE Command Center powered by <b>CockroachDB Cloud</b> and <b>AWS Cloud Operations</b>.
            </p>
          </div>
          <div className="btn-row" style={{ margin: 0 }}>
            <Link to="/" className="btn approve" style={{ textDecoration: 'none' }}>
              ⚡ Open Command Center
            </Link>
            <Link to="/query" className="btn ghost" style={{ textDecoration: 'none' }}>
              💬 Cockroach Query Agent
            </Link>
          </div>
        </div>
      </div>

      {/* Navigation Tabs */}
      <div className="feed-tabs" style={{ margin: '16px 0', borderBottom: '1px solid var(--border)' }}>
        <button
          className={`tab ${activeTab === 'features' ? 'active' : ''}`}
          onClick={() => setActiveTab('features')}
          style={{ fontSize: 13, padding: '8px 16px' }}
        >
          🌟 Key Features
        </button>
        <button
          className={`tab ${activeTab === 'howto' ? 'active' : ''}`}
          onClick={() => setActiveTab('howto')}
          style={{ fontSize: 13, padding: '8px 16px' }}
        >
          🛠️ How-To Guide
        </button>
        <button
          className={`tab ${activeTab === 'integrations' ? 'active' : ''}`}
          onClick={() => setActiveTab('integrations')}
          style={{ fontSize: 13, padding: '8px 16px' }}
        >
          🔌 Cloud Integrations
        </button>
        <button
          className={`tab ${activeTab === 'faq' ? 'active' : ''}`}
          onClick={() => setActiveTab('faq')}
          style={{ fontSize: 13, padding: '8px 16px' }}
        >
          ❓ FAQ &amp; Troubleshooting
        </button>
      </div>

      {/* TAB 1: KEY FEATURES */}
      {activeTab === 'features' && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(350px, 1fr))', gap: 16 }}>
          <div className="card">
            <div style={{ fontSize: 20, marginBottom: 6 }}>🛡️ Zero-Loss Durable State</div>
            <div className="muted" style={{ fontSize: 12, lineHeight: 1.6 }}>
              Every node in the 6-agent LangGraph workflow is saved in CockroachDB. Even if the container is killed with <code>kill -9</code> during a live incident, the restarted agent recovers the exact checkpoint and awaits human approval.
            </div>
            <div style={{ marginTop: 10 }}>
              <span className="mem-oc learned">ACID Checkpoint</span>
              <span className="mem-oc success">Auto-Resume</span>
            </div>
          </div>

          <div className="card">
            <div style={{ fontSize: 20, marginBottom: 6 }}>🧠 Hybrid Vector RAG</div>
            <div className="muted" style={{ fontSize: 12, lineHeight: 1.6 }}>
              Combines relational SQL filters (by service and tier) with high-dimensional <code>VECTOR(1536)</code> L2 distance indexing to find past resolutions while <b>actively filtering out previously failed actions</b>.
            </div>
            <div style={{ marginTop: 10 }}>
              <span className="mem-oc semantic">Bedrock Embeddings</span>
              <span className="mem-oc failed">Failure Avoidance</span>
            </div>
          </div>

          <div className="card">
            <div style={{ fontSize: 20, marginBottom: 6 }}>🗺️ Topological Blast Radius</div>
            <div className="muted" style={{ fontSize: 12, lineHeight: 1.6 }}>
              Uses the CockroachDB Managed MCP Server to inspect live CMDB service graphs, identifying upstream and downstream dependencies in real time on an interactive React Flow map.
            </div>
            <div style={{ marginTop: 10 }}>
              <span className="mem-oc learned">Managed MCP</span>
              <span className="mem-oc approval">React Flow</span>
            </div>
          </div>

          <div className="card">
            <div style={{ fontSize: 20, marginBottom: 6 }}>⚡ 1-Click Human Approval Gateway</div>
            <div className="muted" style={{ fontSize: 12, lineHeight: 1.6 }}>
              Presents human operators with synthesized diagnoses, Bedrock confidence scores, and executable runbooks with optional script overrides and multi-incident cascade resolution.
            </div>
            <div style={{ marginTop: 10 }}>
              <span className="mem-oc approval">Human in the Loop</span>
              <span className="mem-oc success">Cascade Batch</span>
            </div>
          </div>

          <div className="card">
            <div style={{ fontSize: 20, marginBottom: 6 }}>🎫 ServiceNow Synchronizer</div>
            <div className="muted" style={{ fontSize: 12, lineHeight: 1.6 }}>
              Bidirectionally pulls incidents from the ServiceNow Table API, normalizes reference sys_ids into clean Configuration Item display names, and provides 1-click direct ingestion.
            </div>
            <div style={{ marginTop: 10 }}>
              <span className="mem-oc learned">Table API</span>
              <span className="mem-oc semantic">CI Normalizer</span>
            </div>
          </div>

          <div className="card">
            <div style={{ fontSize: 20, marginBottom: 6 }}>📊 Continuous Learning Dashboard</div>
            <div className="muted" style={{ fontSize: 12, lineHeight: 1.6 }}>
              Tracks historical remediation success vs. failure ratios, displays learned operational rules with natural language explanations, and provides interactive semantic vector memory recall.
            </div>
            <div style={{ marginTop: 10 }}>
              <span className="mem-oc success">Apache ECharts</span>
              <span className="mem-oc learned">Memory Recall</span>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: HOW-TO GUIDE */}
      {activeTab === 'howto' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div className="panel">
            <div className="panel-title">1. Triggering an Incident for Live Testing</div>
            <div className="muted" style={{ fontSize: 12, marginBottom: 8 }}>
              Inject synthetic traffic bursts or database resource exhaustion into the target environment:
            </div>
            <pre className="script">
              # Inject latency spike into checkout-api (CloudWatch alarm simulation)
              bash scripts/inject_incident.sh spike

              # Inject database pool exhaustion into checkout-db
              bash scripts/inject_incident.sh db_lock
            </pre>
          </div>

          <div className="panel">
            <div className="panel-title">2. Running the Zero-Loss Chaos Failover Test</div>
            <div className="muted" style={{ fontSize: 12, marginBottom: 8 }}>
              Demonstrate that IncidentTwin never loses agent state when processes terminate unexpectedly:
            </div>
            <pre className="script">
              # 1. Trigger an incident and wait for it to reach the Approval Gateway
              bash scripts/inject_incident.sh spike

              # 2. Hard-kill the running agent worker process with kill -9
              bash scripts/chaos_kill.sh

              # 3. Observe the supervisor instantly reboot the container and resume the workflow from CockroachDB!
            </pre>
          </div>

          <div className="panel">
            <div className="panel-title">3. Ingesting &amp; Remediating ServiceNow Incidents</div>
            <div className="muted" style={{ fontSize: 12, lineHeight: 1.6 }}>
              1. Open the <b>ServiceNow Inbox</b> tab in the navigation menu (<code>/inbox</code>).<br />
              2. Click <b>⚡ Ingest &amp; Remediate</b> on any incoming ticket.<br />
              3. The ticket will instantly create an active incident in CockroachDB, trigger the Bedrock LangGraph workflow, and navigate you directly to the Command Center.<br />
              4. Review the diagnosis in the Human Approval Gateway and click <b>Approve &amp; also resolve related</b>.
            </div>
          </div>

          <div className="panel">
            <div className="panel-title">4. Deploying to AWS in 1 Click</div>
            <pre className="script">
              # Authenticate AWS CLI and trigger automated App Runner build and deployment
              aws configure
              bash scripts/deploy_aws.sh
            </pre>
          </div>
        </div>
      )}

      {/* TAB 3: CLOUD INTEGRATIONS */}
      {activeTab === 'integrations' && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(350px, 1fr))', gap: 16 }}>
          <div className="card">
            <div style={{ fontSize: 18, fontWeight: 600, marginBottom: 4 }}>🪳 CockroachDB Cloud</div>
            <div className="muted" style={{ fontSize: 12, lineHeight: 1.6 }}>
              • <b>Distributed Vector Indexing</b>: 1536-dimensional L2 vector index for RAG.<br />
              • <b>Transactional Checkpoints</b>: ACID state persistence for multi-agent workflows.<br />
              • <b>Managed MCP Server</b>: Schema discovery and CMDB graph exploration.<br />
              • <b>Multi-Region Resilience</b>: Zero data loss and high-availability database cluster.
            </div>
          </div>

          <div className="card">
            <div style={{ fontSize: 18, fontWeight: 600, marginBottom: 4 }}>☁️ Amazon Bedrock</div>
            <div className="muted" style={{ fontSize: 12, lineHeight: 1.6 }}>
              • <b>Anthropic Claude 3.5 Sonnet</b>: Synthesizes complex telemetry and diagnostic SOPs.<br />
              • <b>Titan Multimodal Embeddings</b>: Generates 1536-dimensional symptom embeddings.<br />
              • <b>Zero Data Retention</b>: Enterprise-grade generative AI orchestration.
            </div>
          </div>

          <div className="card">
            <div style={{ fontSize: 18, fontWeight: 600, marginBottom: 4 }}>📊 Amazon CloudWatch &amp; OTel</div>
            <div className="muted" style={{ fontSize: 12, lineHeight: 1.6 }}>
              • <b>Alarms &amp; Metrics</b>: Tracks p99 latency thresholds and error rates.<br />
              • <b>Live Telemetry Stream</b>: Real-time OTel Metrics, Events, Logs, and Traces (MELT).<br />
              • <b>Post-Remediation Validation</b>: Verifies recovery against live metric streams.
            </div>
          </div>

          <div className="card">
            <div style={{ fontSize: 18, fontWeight: 600, marginBottom: 4 }}>🎫 ServiceNow ITSM</div>
            <div className="muted" style={{ fontSize: 12, lineHeight: 1.6 }}>
              • <b>Table API Sync</b>: Live bidirectional incident and change management.<br />
              • <b>CI Relationship Mapping</b>: Translates ServiceNow CMDB reference sys_ids.<br />
              • <b>Automated Closure</b>: Updates work notes, root cause, and state to resolved.
            </div>
          </div>

          <div className="card">
            <div style={{ fontSize: 18, fontWeight: 600, marginBottom: 4 }}>📦 Amazon S3</div>
            <div className="muted" style={{ fontSize: 12, lineHeight: 1.6 }}>
              • <b>Post-Mortem Archiving</b>: Automatically formats and writes post-incident reports.<br />
              • <b>Audit Trail</b>: Immutable storage of incident timelines and remediation scripts.
            </div>
          </div>

          <div className="card">
            <div style={{ fontSize: 18, fontWeight: 600, marginBottom: 4 }}>⚡ Amazon EventBridge</div>
            <div className="muted" style={{ fontSize: 12, lineHeight: 1.6 }}>
              • <b>Incident Event Bus</b>: Routes CloudWatch alarm events to agent webhooks.<br />
              • <b>Microservice Notification</b>: Decoupled event propagation across AWS services.
            </div>
          </div>
        </div>
      )}

      {/* TAB 4: FAQ */}
      {activeTab === 'faq' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div className="panel" style={{ padding: 12 }}>
            <input
              className="inp"
              style={{ width: '100%' }}
              placeholder="Search FAQ questions or topics (e.g. crash, vector, cascade, bedrock)..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>

          {filteredFaqs.map((faq, idx) => (
            <div
              key={idx}
              className="panel"
              style={{ padding: '14px 16px', cursor: 'pointer' }}
              onClick={() => setOpenFaq(openFaq === idx ? null : idx)}
            >
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <div style={{ fontWeight: 600, fontSize: 14, color: 'var(--text)' }}>
                  {faq.question}
                </div>
                <span style={{ fontSize: 14, color: 'var(--text-muted)', marginLeft: 8 }}>
                  {openFaq === idx ? '▲' : '▼'}
                </span>
              </div>
              {openFaq === idx && (
                <div style={{ marginTop: 10, fontSize: 13, lineHeight: 1.6, color: 'var(--text-muted)', borderTop: '1px solid var(--border)', paddingTop: 10 }}>
                  {faq.answer}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
