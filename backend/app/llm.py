"""Intelligence layer.

Deterministic local LLM + embedding simulation so the whole demo runs with zero
AWS credentials. If USE_REAL_BEDROCK=true and credentials exist, real Amazon
Bedrock (Claude 3.5 Sonnet / Titan embeddings) is used instead.
"""
import hashlib
import json
import math
import re
from .config import settings


def embed(text: str, dim: int | None = None) -> list[float]:
    """Deterministic, normalized pseudo-embedding (bag-of-hashed-ngrams).
    Dimension matches settings.vector_dim so the CockroachDB VECTOR index is used."""
    dim = dim or settings.vector_dim
    vec = [0.0] * dim
    tokens = re.findall(r"[a-z0-9_]+", (text or "").lower())
    for tok in tokens:
        for gram in (tok[i : i + 3] for i in range(max(1, len(tok) - 2))):
            h = int(hashlib.sha256(gram.encode()).hexdigest(), 16)
            vec[h % dim] += 1.0 if (h >> 8) % 2 else -1.0
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [x / norm for x in vec]


def embed_sql(text: str, dim: int | None = None) -> str:
    return "[" + ",".join(f"{v:.6f}" for v in embed(text, dim)) + "]"


def _bedrock_invoke(system: str, user: str) -> str:
    import boto3
    from botocore.config import Config

    client = boto3.client("bedrock-runtime", region_name=settings.aws_region, config=Config(retries={"max_attempts": 2}))
    body = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": 2000,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }
    resp = client.invoke_model(modelId=settings.bedrock_model_id, contentType="application/json", accept="application/json", body=bytes(json.dumps(body), "utf-8"))
    data = json.loads(resp["body"].read().decode())
    return data["content"][0]["text"]


def invoke_llm(system: str, user: str) -> str:
    if settings.use_real_bedrock or not settings.simulate:
        try:
            return _bedrock_invoke(system, user)
        except Exception as exc:  # fall back to the KB-aware local synthesis
            return _simulate_synthesis(system, user)
    return _simulate_synthesis(system, user)


def _simulate_synthesis(system: str, user: str) -> str:
    """Deterministic, context-aware diagnosis synthesis (local Claude stand-in).
    SOP selection is driven by the runbooks/SOPs/KB retrieved from the
    vectorized knowledge base, so the retrieval step is observable end-to-end.

    Important: when the incident is not for the checkout/Cockroach workload, a
    generic latency spike must not default to a cluster-scale recommendation.
    """
    telemetry = user.split("[TELEMETRY]")[1].split("[MEMORY]")[0] if "[TELEMETRY]" in user else ""
    memory = user.split("[MEMORY]")[1].split("[CONTEXT]")[0] if "[MEMORY]" in user else ""
    context = user.split("[CONTEXT]")[1] if "[CONTEXT]" in user else ""
    kb = user.split("[KNOWLEDGE BASE]")[1].split("Symptom:")[0] if "[KNOWLEDGE BASE]" in user else ""

    kb_titles = re.findall(r'"title":\s*"([^"]+)"', kb)
    kb_sop = next((t for t in kb_titles if t.upper().startswith("SOP")), None)
    m = re.search(r"service=([A-Za-z0-9_.-]+)", context or "")
    service = (m.group(1) if m else "").lower()
    symptom = (user.split("Symptom:", 1)[1] if "Symptom:" in user else "").lower()

    latency_ms = 900.0
    m = re.search(r"p99[=:]?\s*([\d.]+)", telemetry)
    if m:
        latency_ms = float(m.group(1))

    service_is_checkout = bool(service and (service.startswith("checkout") or service.startswith("cockroach") or service.endswith("-db") or "db" in service.split("-")))
    symptom_points_db = any(w in symptom for w in ("cockroach", "database", "connection pool", "db connection", "deadlock", "query timeout", "slow queries", "latency spike"))
    db_related = service_is_checkout or symptom_points_db

    if db_related and latency_ms > 600:
        verdict, script, sop = (
            "Capacity saturation on the checkout database connection pool. Latency blowup with no client errors points to backend resource exhaustion.",
            "UPDATE app_state SET value = 'healthy', updated_at = now() WHERE key = 'checkout_api_mode';",
            "SOP-009: Apply Safe DB Remediation",
        )
    elif db_related and latency_ms > 300:
        verdict, script, sop = (
            "Degraded checkout latency with intermittent errors. Likely connection-pool contention between API and query path.",
            "UPDATE app_state SET value = 'degraded', updated_at = now() WHERE key = 'checkout_api_mode';",
            "SOP-008: Refresh Checkout App State",
        )
    elif db_related:
        verdict, script, sop = (
            "Transient latency spike; metrics recovering. Recommend validating DB health before closing.",
            "SELECT value FROM app_state WHERE key = 'checkout_api_mode';",
            "SOP-001: Validate Database Health",
        )
    else:
        verdict, script, sop = (
            f"{service or 'This service'} is not matching the Cockroach cluster-scale pattern; isolate the service-level dependency issue first and inspect upstream timeouts, retries, and rate limits before any cluster resize.",
            "curl -fsS http://127.0.0.1:5094/health || echo 'service-level triage required'",
            "SOP-000: Isolate Service Dependency Fault",
        )

    # Prefer the SOP actually retrieved from the vectorized knowledge base.
    if kb_sop and db_related:
        sop = kb_sop
        verdict += f" (selected runbook/SOP from knowledge base: {kb_sop})"

    if "FAILED" in memory:
        verdict += " Historical action for the same symptom failed (restart did not help) - explicitly avoiding it."

    return json.dumps(
        {
            "diagnosis": verdict,
            "confidence": round(min(0.99, 0.55 + latency_ms / 2000), 2),
            "recommended_script": script,
            "sop_name": sop,
        }
    )


# ---------------------------------------------------------------------------
# Cockroach Query Agent: natural language -> read-only SQL over our schema.
# With real Bedrock, the LLM generates the SQL; otherwise a deterministic
# intent matcher covers the common ops questions.
# ---------------------------------------------------------------------------
_SCHEMA_PROMPT = """You are the CockroachDB query agent for IncidentTwin. The database has:
incidents(incident_id UUID, service_id STRING, status STRING, severity STRING, symptom_description STRING, source STRING, external_ref STRING, created_at, resolved_at, resolution_script STRING, resolution_note STRING)
workflow_state(workflow_id UUID, incident_id UUID, current_node STRING, status STRING, agent_payload JSONB, created_at, last_updated)
incident_memory(memory_id UUID, service_id STRING, symptom_description STRING, resolution_script STRING, outcome STRING, rationale STRING, created_at)
snow_tickets(ticket_number STRING, service_id STRING, short_description STRING, state STRING, severity STRING, priority STRING, work_notes STRING, pushed BOOL)
knowledge_base(kb_id UUID, category STRING, title STRING, content STRING, service_id STRING, script STRING)
metric_samples(service_id STRING, metric_name STRING, value FLOAT, ts TIMESTAMPTZ)
remediation_log(cluster_id STRING, action STRING, target_vcpu INT, status STRING)

Return ONLY a single read-only SELECT SQL statement. Never SELECT *, never modify data."""


def query_agent_sql(question: str) -> str:
    """Generate a read-only SQL statement for the question. Uses real Bedrock
    when available, else a deterministic intent matcher."""
    if settings.use_real_bedrock or not settings.simulate:
        try:
            return _bedrock_invoke(_SCHEMA_PROMPT, f"Question: {question}").strip().strip(";")
        except Exception:
            pass
    return _match_sql(question)


def _match_sql(q: str) -> str:
    q = (q or "").lower()
    if any(w in q for w in ("memory", "learn", "learned", "rule", "avoided", "outcome", "resolution", "fact")):
        return (
            "SELECT kind, service_id, summary, outcome, rationale, created_at FROM ("
            "SELECT 'episodic' AS kind, service_id, symptom_description AS summary, outcome, rationale, created_at "
            "FROM incident_memory "
            "UNION ALL "
            "SELECT 'semantic' AS kind, service_id, fact AS summary, category AS outcome, rationale, created_at "
            "FROM semantic_memory"
            ") m ORDER BY created_at DESC LIMIT 10"
        )
    if any(w in q for w in ("ticket", "inbox", "snow", "servicenow")):
        return "SELECT ticket_number, service_id, short_description, state, severity, priority FROM snow_tickets ORDER BY updated_at DESC LIMIT 20"
    if any(w in q for w in ("how to", "how do", "how can", "solve", "fix", "resolve", "troubleshoot", "diagnose", "sop", "runbook", "playbook", "procedure", "knowledge", "kb")):
        return "SELECT category, title, service_id, content, script FROM knowledge_base ORDER BY created_at DESC LIMIT 20"
    if any(w in q for w in ("remediation", "scale", "ccloud", "target_vcpu", "cluster")):
        return "SELECT cluster_id, action, target_vcpu, status, created_at FROM remediation_log ORDER BY created_at DESC LIMIT 20"
    if any(w in q for w in ("p99", "latency", "metric", "request.duration")):
        return (
            "SELECT service_id, metric_name, round(max(value)::numeric, 1) AS p99_ms "
            "FROM metric_samples WHERE metric_name='request.duration' AND ts > now() - INTERVAL '15 minutes' "
            "GROUP BY service_id, metric_name ORDER BY p99_ms DESC"
        )
    if any(w in q for w in ("status", "open", "resolved", "pending", "failed", "waiting")):
        return "SELECT status, count(*) AS n FROM incidents GROUP BY status ORDER BY n DESC"
    if any(w in q for w in ("incident", "show", "list", "all", "recent", "active", "open")):
        return (
            "SELECT incident_id, external_ref, service_id, status, severity, symptom_description, created_at "
            "FROM incidents ORDER BY created_at DESC LIMIT 20"
        )
    # default: incidents by service / severity
    return "SELECT service_id, count(*) AS incidents, string_agg(DISTINCT status, ',') AS statuses FROM incidents GROUP BY service_id ORDER BY incidents DESC"


_GREETINGS = ("hi", "hello", "hey", "how are you", "thanks", "thank you", "thanks!", "bye", "good morning", "good afternoon", "good evening", "yo", "greetings", "what can you do", "help", "what do you do")


def is_greeting(q: str) -> bool:
    q = (q or "").lower().strip().strip("?!.")
    return q in _GREETINGS or q in ("", "hi there", "hello there", "hey there", "what's up", "whats up")


SERVICE_ALIASES = {
    "checkout-api": ["checkout api", "checkout-api", "checkout"],
    "checkout-db": ["checkout db", "checkout database", "checkoutdb", "checkout-db"],
    "inventory-service": ["inventory service", "inventory-service", "inventory", "stock"],
    "ledger-api": ["ledger api", "ledger-api", "ledger", "payments"],
    "api-gateway": ["api gateway", "api-gateway"],
    "web-storefront": ["web storefront", "web-storefront", "storefront"],
}
_SVC_PATTERN = re.compile(r"[a-z][a-z0-9_-]*-(?:api|service|db|storefront)")
_UNKNOWN_SVC_RE = re.compile(
    r"(?:^|\s)(?:the\s+)?([a-z]+(?: [a-z]+){0,3} (?:gateways?|payment|payments|billing|wallet))(?=\s|$)"
)
_FILLER_RE = re.compile(r"^(?:the|a|an|about|for|of|on|my|our|this|learn|tell|me|show|give|list|what|is|are|get|look|how|does|do|used|there|works|work|many)\s+")
_NON_SVC_MENTIONS = {"the", "a", "an", "about", "for", "of", "on", "api", "db",
                     "gateway", "payment", "payments", "service", "this", "what"}


def _strip_fillers(s: str) -> str:
    prev = None
    while prev != s:
        prev = s
        s = _FILLER_RE.sub("", s)
    return s


def detect_service(q: str) -> str | None:
    """Return a canonical CMDB service id if the question names one (by id,
    hyphenated pattern, or alias). Longer aliases win so "checkout db" resolves
    to checkout-db instead of matching the single word "checkout" first."""
    q = (q or "").lower()
    m = _SVC_PATTERN.search(q)
    if m and m.group(0) in SERVICE_ALIASES:
        return m.group(0)
    aliases = sorted(
        ((a, svc) for svc, list_ in SERVICE_ALIASES.items() for a in list_),
        key=lambda pair: len(pair[0]),
        reverse=True,
    )
    for a, svc in aliases:
        if a in q:
            return svc
    return None


def detect_unknown_service(q: str) -> str | None:
    """If the question names a service-ish subject that is NOT a known service,
    return the cleaned raw mention so the agent can ask for clarification
    instead of hallucinating context around a service it has never seen."""
    q = (q or "").lower()
    if detect_service(q):
        return None
    m = _UNKNOWN_SVC_RE.search(q)
    if not m:
        return None
    mention = _strip_fillers(re.sub(r"\s+", " ", m.group(1)).strip())
    mention = mention.strip(" .,:;!?")
    if mention in _NON_SVC_MENTIONS:
        return None
    return mention or None


_TICKET_REF_RE = re.compile(r"(?i)(?:inc|sn)[-_]?(\d{3,})")
_UUID_REF_RE = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b")


def extract_entity_ref(q: str) -> str | None:
    """Pull an entity reference out of a question: a ServiceNow ticket number
    (INC... / inc0010017) or an incident UUID. Returns a normalized ref:
    'INC' + digits, or the lowercase UUID. None if the question doesn't name one."""
    q = q or ""
    m = _UUID_REF_RE.search(q)
    if m:
        return m.group(0).lower()
    m = _TICKET_REF_RE.search(q)
    if m:
        return f"INC{m.group(1)}"
    return None


def classify_intent(q: str) -> str:
    """Human-readable intent label for a question."""
    q = (q or "").lower()
    # Troubleshooting / how-to / procedures take highest priority
    if any(w in q for w in ("how to", "how do", "how can", "how would", "solve", "fix", "resolve", "troubleshoot", "diagnose", "sop", "runbook", "playbook", "procedure", "guide", "steps", "remedy")):
        return "knowledge"
    if any(w in q for w in ("memory", "learn", "learned", "rule", "avoided", "outcome", "resolution", "fact", "recall")):
        return "memory"
    if any(w in q for w in ("ticket", "inbox", "snow", "servicenow", "push", "pull")):
        return "tickets"
    if any(w in q for w in ("knowledge", "kb", "wiki", "doc", "docs")):
        return "knowledge"
    if any(w in q for w in ("remediation", "scale", "ccloud", "target_vcpu", "cluster", "resize")):
        return "remediation"
    if any(w in q for w in ("p99", "latency", "metric", "request.duration", "qps", "throughput", "cpu", "disk utilization")):
        return "metrics"
    if any(w in q for w in ("incident", "how many", "count", "show", "list", "open", "status", "resolved", "waiting", "active", "recent", "all")):
        return "incidents"
    return "generic"
