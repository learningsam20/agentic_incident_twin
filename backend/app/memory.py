"""Multi-type agent memory on CockroachDB.

The agent doesn't keep a single undifferentiated "context" blob - it recalls a
typed view of what it knows so the diagnosis can reason over the right kind of
evidence:

  contextual  - live, in-flight state (workflow node, CMDB owner/topology, CI
                health) that frames *this* decision
  episodic    - similar past incidents (vector search over incident_memory),
                ranked by embedding similarity with recency
  semantic    - distilled facts / learned rules (vector search over
                semantic_memory) plus runbooks/SOPs/KB articles (knowledge_base)
  historic    - aggregated time-series: incident counts, outcome mix, past
                remediations, and the p99 trend for the service
  vector      - the raw embedding machinery behind the retrievals (index,
                top-k, distances) so retrieval quality is observable

Episodes are written after remediation; on success they are consolidated into a
durable semantic fact so future incidents act on distilled knowledge instead of
re-deriving it.
"""
import json
import uuid

from . import db, llm
from .telemetry import telemetry

MAX_VEC = 8.0  # clamp large L2 distances when converting to a similarity score

# Vector distance thresholds for symptom-based retrieval. L2 distance in
# 768-D / 1536-D embedding space; lower = more similar. Only results meeting the
# threshold are surfaced so unrelated problem types (e.g., disk-space vs
# latency-spike) don't contaminate the recommendation.
EPISODIC_MAX_DISTANCE = 1.15  # past incidents: only similar past problems (similarity >= ~47%)
SEMANTIC_MAX_DISTANCE = 1.35  # KB/facts: only relevant facts & articles (similarity >= ~40%)

# Gating for promoting a human override into a proposed solution: it only
# becomes a recommendation after it has been repeated a few times AND has a
# high success rate - one lucky override is never proposed again.
OVERRIDE_MIN_REPEATS = 2
OVERRIDE_MIN_CONFIDENCE = 0.8
OVERRIDE_MAX_DISTANCE = 1.25  # override: tighter than general KB to ensure human-proven solutions match well


def _similarity(distance: float) -> float:
    """L2 distance -> bounded 0..1 similarity (1/(1+d)), so the UI can show a
    confidence % per retrieved memory."""
    return round(1.0 / (1.0 + min(float(distance), MAX_VEC)), 3)


async def _ci_health(service_id: str) -> dict | None:
    row = await db.fetchrow("SELECT * FROM ci_health WHERE service_id=$1", service_id)
    if not row:
        return None
    return {
        "service_id": row["service_id"],
        "status": row["status"],
        "detail": row["detail"],
        "checked_at": str(row["checked_at"]),
    }


async def contextual(service_id: str | None, incident: dict | None = None) -> dict:
    """Live state that frames the current decision."""
    row = None
    if service_id:
        row = await db.fetchrow(
            "SELECT service_id, team_owner, dependencies FROM cmdb_services WHERE service_id=$1", service_id
        )
    deps = {}
    if row:
        deps = json.loads(row["dependencies"]) if isinstance(row["dependencies"], str) else row["dependencies"]
    wf = None
    if incident and incident.get("incident_id"):
        r = await db.fetchrow(
            "SELECT workflow_id, current_node, status, last_updated FROM workflow_state "
            "WHERE incident_id=$1 ORDER BY last_updated DESC LIMIT 1",
            incident["incident_id"],
        )
        if r:
            wf = {
                "workflow_id": str(r["workflow_id"]),
                "current_node": r["current_node"],
                "status": r["status"],
                "last_updated": str(r["last_updated"]),
            }
    return {
        "service_id": service_id,
        "team_owner": row["team_owner"] if row else None,
        "dependencies": deps,
        "ci_health": (await _ci_health(service_id)) if service_id else None,
        "workflow": wf,
    }


async def episodic(query: str, service_id: str | None, limit: int = 3) -> tuple[list[dict], dict | None]:
    """Vector retrieval over incident_memory (episodic recall). service_id=None
    searches every service. Only returns episodes that are sufficiently similar
    (distance <= EPISODIC_MAX_DISTANCE) to avoid contamination from unrelated
    problem types on the same service."""
    emb = llm.embed_sql(query)
    rows = await db.fetch(
        "SELECT m.memory_id, m.incident_id, m.service_id, m.symptom_description, m.resolution_script, m.outcome, m.rationale, "
        "m.embedding <-> $2::VECTOR AS distance, m.created_at, i.inc_num, i.external_ref, i.status AS incident_status "
        "FROM incident_memory m LEFT JOIN incidents i ON i.incident_id = m.incident_id "
        "WHERE ($1::STRING IS NULL OR m.service_id = $1) AND m.outcome != 'FAILED' "
        "ORDER BY m.embedding <-> $2::VECTOR LIMIT $3",
        service_id, emb, limit * 2,  # fetch extra rows to filter by distance
    )
    hits = [
        {
            "memory_id": str(r["memory_id"]),
            "incident_id": str(r["incident_id"]) if r["incident_id"] else None,
            "service_id": r["service_id"],
            "symptom": r["symptom_description"],
            "resolution_script": r["resolution_script"],
            "outcome": r["outcome"],
            "rationale": r["rationale"],
            "similarity": _similarity(r["distance"]),
            "distance": round(float(r["distance"]), 4),
            "created_at": str(r["created_at"]),
            "inc_num": r["inc_num"],
            "external_ref": r["external_ref"],
            "incident_status": r["incident_status"],
        }
        for r in rows if float(r["distance"]) <= EPISODIC_MAX_DISTANCE
    ][:limit]
    avoided = await db.fetchrow(
        "SELECT symptom_description, resolution_script, outcome, embedding <-> $2::VECTOR AS distance "
        "FROM incident_memory WHERE ($1::STRING IS NULL OR service_id = $1) AND outcome = 'FAILED' "
        "ORDER BY embedding <-> $2::VECTOR LIMIT 1",
        service_id, emb,
    )
    return hits, (
        {
            "symptom": avoided["symptom_description"],
            "resolution_script": avoided["resolution_script"],
            "outcome": avoided["outcome"],
            "similarity": _similarity(avoided["distance"]),
        }
        if avoided and float(avoided["distance"]) <= EPISODIC_MAX_DISTANCE
        else None
    )


async def learned_overrides(query: str, service_id: str | None, limit: int = 8) -> list[dict]:
    """Human-approval overrides that have earned promotion into a proposed
    solution. A recorded override is only surfaced (and only reused as the
    recommended_script) once the SAME command has been repeated a few times on
    similar symptoms AND its success rate is high. Below that bar it stays a
    learning input - recorded but never proposed again."""
    emb = llm.embed_sql(query)
    rows = await db.fetch(
        "SELECT override_script, symptom_description, outcome, embedding <-> $2::VECTOR AS distance "
        "FROM approval_records WHERE ($1::STRING IS NULL OR service_id = $1) "
        "ORDER BY embedding <-> $2::VECTOR LIMIT $3",
        service_id, emb, limit,
    )
    near = [r for r in rows if float(r["distance"]) <= OVERRIDE_MAX_DISTANCE]
    grouped: dict[str, dict] = {}
    for r in near:
        script = r["override_script"].strip()
        g = grouped.setdefault(script, {"override_script": script, "count": 0, "successes": 0, "best_distance": float(r["distance"]), "symptom": r["symptom_description"]})
        g["count"] += 1
        if r["outcome"] == "SUCCESS":
            g["successes"] += 1
        g["best_distance"] = min(g["best_distance"], float(r["distance"]))
    out = []
    for g in grouped.values():
        success_rate = g["successes"] / g["count"] if g["count"] else 0.0
        out.append({
            "kind": "approval",
            "override_script": g["override_script"],
            "symptom": g["symptom"],
            "count": g["count"],
            "successes": g["successes"],
            "success_rate": round(success_rate, 3),
            "similarity": _similarity(g["best_distance"]),
            "promoted": g["count"] >= OVERRIDE_MIN_REPEATS and success_rate >= OVERRIDE_MIN_CONFIDENCE,
        })
    out.sort(key=lambda g: (-(1 if g["promoted"] else 0), -g["success_rate"], -g["count"]))
    return out


async def semantic(query: str, service_id: str | None, limit: int = 3) -> dict:
    """Vector retrieval over distilled semantic facts + the KB (runbooks/SOPs).
    service_id=None searches every service. Only surfaces facts and KB articles
    that are sufficiently similar (distance <= SEMANTIC_MAX_DISTANCE) to avoid
    contamination from unrelated categories."""
    emb = llm.embed_sql(query)
    facts = await db.fetch(
        "SELECT fact_id, service_id, fact, category, rationale, confidence, "
        "embedding <-> $2::VECTOR AS distance, created_at "
        "FROM semantic_memory WHERE ($1::STRING IS NULL OR service_id = $1 OR service_id IS NULL) "
        "ORDER BY embedding <-> $2::VECTOR LIMIT $3",
        service_id, emb, limit * 2,  # fetch extra rows to filter by distance
    )
    kb = await db.fetch(
        "SELECT kb_id, category, title, content, script, embedding <-> $2::VECTOR AS distance "
        "FROM knowledge_base WHERE ($1::STRING IS NULL OR service_id = $1 OR service_id IS NULL) "
        "ORDER BY embedding <-> $2::VECTOR LIMIT $3",
        service_id, emb, limit * 2,  # fetch extra rows to filter by distance
    )
    return {
        "learned_facts": [
            {
                "fact_id": str(r["fact_id"]),
                "service_id": r["service_id"],
                "fact": r["fact"],
                "category": r["category"],
                "rationale": r["rationale"],
                "confidence": r["confidence"],
                "similarity": _similarity(r["distance"]),
                "distance": round(float(r["distance"]), 4),
                "created_at": str(r["created_at"]),
            }
            for r in facts if float(r["distance"]) <= SEMANTIC_MAX_DISTANCE
        ][:limit],
        "knowledge_base": [
            {
                "kb_id": str(r["kb_id"]),
                "category": r["category"],
                "title": r["title"],
                "content": r["content"],
                "script": r["script"],
                "similarity": _similarity(r["distance"]),
            }
            for r in kb if float(r["distance"]) <= SEMANTIC_MAX_DISTANCE
        ][:limit],
    }


async def historic(service_id: str | None) -> dict:
    """Aggregated time-series evidence. service_id=None rolls up every service."""
    open_row = await db.fetchrow(
        "SELECT count(*) AS n FROM incidents WHERE ($1::STRING IS NULL OR service_id=$1) "
        "AND status NOT IN ('RESOLVED','FAILED','REJECTED')",
        service_id,
    )
    recent_row = await db.fetchrow(
        "SELECT count(*) AS n FROM incidents WHERE ($1::STRING IS NULL OR service_id=$1) "
        "AND created_at > now() - INTERVAL '7 days'",
        service_id,
    )
    outcomes = await db.fetch(
        "SELECT outcome, count(*) AS n FROM incident_memory WHERE ($1::STRING IS NULL OR service_id=$1) "
        "GROUP BY outcome",
        service_id,
    )
    remediations = await db.fetch(
        "SELECT action, target_vcpu, status, created_at FROM remediation_log ORDER BY created_at DESC LIMIT 5"
    )
    if service_id:
        p99 = [v for _, v in telemetry.series(service_id, "request.duration", minutes=15) if v > 0]
        p99_latest = round(max(p99), 1) if p99 else None
        p99_min = round(min(p99), 1) if p99 else None
    else:
        p99_latest = p99_min = None
    return {
        "open_incidents": open_row["n"],
        "incidents_7d": recent_row["n"],
        "outcomes": {r["outcome"]: r["n"] for r in outcomes},
        "recent_remediations": [
            {
                "action": r["action"],
                "target_vcpu": r["target_vcpu"],
                "status": r["status"],
                "created_at": str(r["created_at"]),
            }
            for r in remediations
        ],
        "p99_latest_ms": p99_latest,
        "p99_min_ms": p99_min,
    }


async def recall(query: str, service_id: str | None, incident: dict | None = None, limit: int = 3) -> dict:
    """Fused typed recall: contextual + episodic + semantic + historic + vector.
    service_id=None searches across every service (chat/global recall)."""
    episodes, avoided = await episodic(query, service_id, limit)
    facts = await semantic(query, service_id, limit)
    ctx = await contextual(service_id, incident)
    hist = await historic(service_id)
    return {
        "query": query,
        "contextual": ctx,
        "episodic": episodes,
        "avoided_failed": avoided,
        "semantic": facts,
        "historic": hist,
        "vector": {
            "index": "embedding vector_l2_ops",
            "top_k": limit,
            "similarities": [h["distance"] for h in episodes]
            + [h["distance"] for h in facts["learned_facts"]],
        },
    }


async def _success_rate(service_id: str) -> float:
    row = await db.fetchrow(
        "SELECT count(*) FILTER (WHERE outcome='SUCCESS') AS ok, count(*) AS n FROM incident_memory WHERE service_id=$1",
        service_id,
    )
    n = row["n"] or 0
    return (row["ok"] or 0) / n if n else 0.0


async def consolidate(
    incident_id: str,
    service_id: str,
    symptom: str,
    script: str,
    outcome: str,
    rationale: str,
) -> str | None:
    """Distill a resolved episode into a durable semantic fact: 'when <symptom>
    on <service>, <script> -> <outcome>'. Confidence blends how reliably the
    agent has succeeded on this service, so the UI can rank learned rules."""
    if outcome != "SUCCESS":
        return None
    fact = f"When '{symptom}' is observed on {service_id}, run '{script}' -> {outcome}."
    confidence = round(min(0.99, 0.5 + await _success_rate(service_id) * 0.4), 3)
    fact_id = str(uuid.uuid4())
    await db.execute(
        "INSERT INTO semantic_memory (fact_id, service_id, fact, category, source_incident, rationale, confidence, embedding) "
        "VALUES ($1,$2,$3,'learned',$4,$5,$6,$7::VECTOR)",
        fact_id,
        service_id,
        fact,
        incident_id,
        rationale,
        confidence,
        llm.embed_sql(f"{symptom} {script} {outcome}"),
    )
    return fact_id


async def summary(service_id: str) -> dict:
    """Per-type inventory counts for the memory dashboard, plus the most recent
    episodes so the panel shows real content even with no recall query."""
    episodic = await db.fetchrow("SELECT count(*) AS n FROM incident_memory WHERE service_id=$1", service_id)
    semantic = await db.fetchrow("SELECT count(*) AS n FROM semantic_memory WHERE service_id=$1", service_id)
    kb = await db.fetchrow("SELECT count(*) AS n FROM knowledge_base WHERE service_id=$1 OR service_id IS NULL", service_id)
    incidents = await db.fetchrow("SELECT count(*) AS n FROM incidents WHERE service_id=$1", service_id)
    ctx = await contextual(service_id)
    hist = await historic(service_id)
    recent = await db.fetch(
        "SELECT memory_id, service_id, symptom_description, resolution_script, outcome, rationale, created_at "
        "FROM incident_memory WHERE service_id=$1 ORDER BY created_at DESC LIMIT 5",
        service_id,
    )
    return {
        "service_id": service_id,
        "counts": {
            "episodic": episodic["n"],
            "semantic": semantic["n"],
            "knowledge": kb["n"],
            "historic_incidents": incidents["n"],
        },
        "contextual": ctx,
        "historic": hist,
        "recent_episodes": [
            {
                "memory_id": str(r["memory_id"]),
                "service_id": r["service_id"],
                "symptom": r["symptom_description"],
                "resolution_script": r["resolution_script"],
                "outcome": r["outcome"],
                "rationale": r["rationale"],
                "created_at": str(r["created_at"]),
            }
            for r in recent
        ],
    }
