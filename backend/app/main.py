import asyncio
import json
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import auth, aws_sim, chat_store, db, knowledge, memory, servicenow_sim
from .agents import engine, related_incidents, resolve_related, trigger_incident
from .config import settings
from .events import hub
from .orchestrator import WorkflowEngine
from .seed import seed_if_empty
from .telemetry import historical_incident_telemetry, run_telemetry_generator, telemetry


class TriggerBody(BaseModel):
    service_id: str  # required: must specify which service triggered the incident
    reason: str = "manual trigger"
    severity: str = "SEV2"
    symptom: str | None = None


class IngestBody(BaseModel):
    type: str  # traces | metrics | logs
    data: list[dict] | None = None


class SnowTicketBody(BaseModel):
    service_id: str  # required: must specify which service the ticket is for
    short_description: str = "ServiceNow incident"
    description: str | None = None
    severity: str = "SEV2"
    priority: str = "P2"
    state: str = "new"
    assignment_group: str = "sre-ops"


class KnowledgeBody(BaseModel):
    category: str = "kb"  # runbook | sop | kb
    title: str
    content: str
    service_id: str | None = None
    tags: list[str] = []
    script: str | None = None


class ApproveBody(BaseModel):
    override_script: str | None = None
    cascade: bool = False  # also resolve other open incidents sharing the root cause


class ChatBody(BaseModel):
    question: str
    conversation_id: str | None = None


class LoginBody(BaseModel):
    username: str
    password: str


class ResolveRelatedBody(BaseModel):
    decision: str = "mark_all"  # mark_all | review


_DETECTOR_STATE_KEY = "detector_alarm_state"


async def _load_detector_state() -> dict[str, str]:
    row = await db.fetchrow("SELECT value FROM app_state WHERE key=$1", _DETECTOR_STATE_KEY)
    if not row or not row["value"]:
        return {}
    try:
        state = json.loads(row["value"])
        return state if isinstance(state, dict) else {}
    except Exception:
        return {}


async def _save_detector_state(state: dict[str, str]) -> None:
    await db.execute(
        "UPSERT INTO app_state (key, value, updated_at) VALUES ($1,$2,now())",
        _DETECTOR_STATE_KEY, json.dumps(state),
    )


async def _detector_loop() -> None:
    """Detector Agent: polls simulated CloudWatch alarms every N seconds and
    fires an EventBridge incident event on OK->ALARM transitions (CloudWatch
    alarm-state semantics: one incident per sustained event). The alarm state is
    persisted to CockroachDB (app_state) so a worker restart never re-fires an
    incident for an alarm that is still in ALARM."""
    # Durable across restarts: reload the last-seen alarm states from CRDB.
    alarm_state: dict[str, str] = await _load_detector_state()
    prune_count = 0
    while True:
        await asyncio.sleep(settings.cloudwatch_period_secs)
        try:
            alarms = await telemetry.alarm_evaluation()
            firing = {a["service"] for a in alarms}
            changed = False
            for alarm in alarms:
                svc = alarm["service"]
                if alarm_state.get(svc) == "ALARM":
                    continue  # already handled this sustained event
                alarm_state[svc] = "ALARM"
                changed = True
                await aws_sim.emit_incident_event(svc, alarm["alarm_name"], [alarm])
                await trigger_incident(svc, f"CloudWatch alarm {alarm['alarm_name']} fired")
            # anything no longer above threshold returns to OK
            for svc in list(alarm_state):
                if svc not in firing and alarm_state[svc] != "OK":
                    alarm_state[svc] = "OK"
                    changed = True
            if changed:
                await _save_detector_state(alarm_state)
        except Exception as exc:  # keep the poller alive
            print(f"[detector] error: {exc}")
        # periodic cleanup so the audit table doesn't grow forever (disabled by default via ENABLE_METRIC_PURGE=false)
        prune_count += 1
        if settings.enable_metric_purge and prune_count % 1800 == 0:
            try:
                await db.execute("DELETE FROM metric_samples WHERE ts < now() - INTERVAL '2 hours'")
            except Exception:
                pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.connect()
    await db.init_schema()
    await seed_if_empty()
    await auth.seed_users()
    # Backfill: episodes written before the rationale column existed (and any
    # future NULLs) get a readable reason so learned rules are self-explaining.
    await db.execute(
        "UPDATE incident_memory SET rationale = 'Historical ' || outcome || ' for ' || service_id || "
        "': observed \"' || COALESCE(symptom_description, 'a symptom') || '\", executed \"' || "
        "COALESCE(resolution_script, 'no script') || '\" -> ' || outcome "
        "WHERE rationale IS NULL OR rationale = ''"
    )
    # Older rationale text described the retrieval mechanism ("vector match of
    # ...") rather than the decision itself - rewrite it so the learned-rules
    # "why" reads as a reason, not a search implementation detail.
    await db.execute(
        "UPDATE incident_memory SET rationale = regexp_replace(rationale, '^vector match of ', '') "
        "WHERE rationale LIKE 'vector match of %'"
    )
    await engine.resume_interrupted()  # durability: resume any interrupted workflow
    detector = asyncio.create_task(_detector_loop())
    tele_gen = asyncio.create_task(run_telemetry_generator(15.0))
    yield
    detector.cancel()
    tele_gen.cancel()
    await db.close()


app = FastAPI(title="IncidentTwin Backend", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _clean(row: dict | None) -> dict | None:
    if row is None:
        return None
    return {k: (str(v) if hasattr(v, "__class__") and v.__class__.__module__.startswith("uuid") else v) for k, v in row.items()}


# --------------------------------------------------------------------------
# Telemetry ingest (the target app ships OTel MELT data here = CloudWatch sim)
# --------------------------------------------------------------------------
@app.post("/telemetry/ingest")
async def ingest(body: IngestBody):
    await telemetry.ingest(body.type, body.data or [])
    return {"ok": True}


@app.get("/api/telemetry/logs")
async def telemetry_logs(n: int = 50):
    return {"logs": telemetry.recent_logs(n)}


@app.get("/api/telemetry/traces")
async def telemetry_traces(n: int = 30):
    return {"traces": telemetry.recent_traces(n)}


@app.get("/api/telemetry/{service}")
async def telemetry_query(service: str, minutes: float = 120, incident_id: str | None = None):
    if incident_id:
        return await historical_incident_telemetry(incident_id)
    return {
        "summary": telemetry.summary(service, minutes),
        "metrics": {m: telemetry.series(service, m, minutes) for m in telemetry._metrics.get(service, {})},
        "impacted": await telemetry.impacted_metrics(service, minutes),
    }


# --------------------------------------------------------------------------
# Incidents & workflows
# --------------------------------------------------------------------------
@app.post("/api/incidents/trigger")
async def api_trigger(body: TriggerBody):
    return await trigger_incident(body.service_id, body.reason, body.severity, body.symptom)


@app.get("/api/incidents")
async def list_incidents(limit: int = 200, offset: int = 0, status: str | None = None):
    sql = "SELECT * FROM incidents"
    if status == "open":
        sql += " WHERE status NOT IN ('RESOLVED','FAILED','REJECTED')"
    elif status == "closed":
        sql += " WHERE status IN ('RESOLVED','FAILED','REJECTED')"
    sql += " ORDER BY created_at DESC LIMIT $1 OFFSET $2"
    rows = await db.fetch(sql, limit, offset)
    return [{
        "incident_id": str(r["incident_id"]),
        "service_id": r["service_id"],
        "status": r["status"],
        "severity": r["severity"],
        "symptom_description": r["symptom_description"],
        "source": r["source"],
        "external_ref": r["external_ref"],
        "inc_num": r["inc_num"],
        "resolution_script": r["resolution_script"],
        "resolution_note": r["resolution_note"],
        "created_at": str(r["created_at"]),
        "resolved_at": str(r["resolved_at"]) if r["resolved_at"] else None,
    } for r in rows]


@app.get("/api/incidents/{incident_id}")
async def get_incident(incident_id: str):
    row = await db.fetchrow("SELECT * FROM incidents WHERE incident_id=$1", incident_id)
    return _clean(row)


@app.get("/api/incidents/{incident_id}/detail")
async def incident_detail(incident_id: str):
    """One-stop incident detail view: incident + live ServiceNow ticket (pulled
    from the SNOW Table API, not just the local mirror) + durable workflow +
    CI health + related incidents grouped by root cause + the typed agent
    memory that informed this incident."""
    row = await db.fetchrow("SELECT * FROM incidents WHERE incident_id=$1", incident_id)
    if not row:
        return JSONResponse(status_code=404, content={"error": "not found"})

    incident = {
        "incident_id": str(row["incident_id"]),
        "service_id": row["service_id"],
        "status": row["status"],
        "severity": row["severity"],
        "symptom_description": row["symptom_description"],
        "source": row["source"],
        "external_ref": row["external_ref"],
        "resolution_script": row["resolution_script"],
        "resolution_note": row["resolution_note"],
        "created_at": str(row["created_at"]),
        "resolved_at": str(row["resolved_at"]) if row["resolved_at"] else None,
        "updated_at": str(row["updated_at"]) if row.get("updated_at") else None,
    }

    # Live ServiceNow sync: refresh the ticket from SNOW so the detail view is
    # in sync with the ITSM system (best-effort; falls back to the mirror).
    ticket = None
    if row["external_ref"]:
        try:
            ticket = await servicenow_sim.refresh_ticket(row["external_ref"])
        except Exception:
            ticket = await servicenow_sim.get_ticket(row["external_ref"])

    wf = await db.fetchrow(
        "SELECT workflow_id, current_node, status, agent_payload, created_at, last_updated "
        "FROM workflow_state WHERE incident_id=$1 ORDER BY last_updated DESC LIMIT 1",
        incident_id,
    )
    workflow = None
    if wf:
        payload = wf["agent_payload"]
        workflow = {
            "workflow_id": str(wf["workflow_id"]),
            "current_node": wf["current_node"],
            "status": wf["status"],
            "agent_payload": json.loads(payload) if isinstance(payload, str) else payload,
            "created_at": str(wf["created_at"]),
            "last_updated": str(wf["last_updated"]),
        }

    ci = await db.fetchrow("SELECT * FROM ci_health WHERE service_id=$1", row["service_id"])
    ci_health = (
        {
            "service_id": ci["service_id"],
            "status": ci["status"],
            "detail": ci["detail"],
            "checked_at": str(ci["checked_at"]),
        }
        if ci
        else None
    )

    related = await related_incidents(row)
    agent_memory = await memory.recall(
        row["symptom_description"] or f"incident on {row['service_id']}",
        row["service_id"],
        incident=row,
        limit=3,
    )
    return {
        "incident": incident,
        "snow_ticket": ticket,
        "workflow": workflow,
        "ci_health": ci_health,
        "related": related,
        "memory": agent_memory,
    }


@app.post("/api/incidents/{incident_id}/resolve_related")
async def api_resolve_related(incident_id: str, body: ResolveRelatedBody):
    """Human decision on the related-incident group. 'mark_all' closes every
    related incident (same root cause / dependency impact); 'review' keeps them
    open for the human. Either way every related CI is updated to HEALTHY."""
    result = await resolve_related(incident_id, body.decision)
    if "error" in result:
        return JSONResponse(status_code=404, content=result)
    return result


@app.get("/api/workflows")
async def list_workflows(limit: int = 30):
    return await aws_sim.list_recent_workflows(limit)


@app.get("/api/workflows/{workflow_id}")
async def get_workflow(workflow_id: str):
    row = await db.fetchrow("SELECT * FROM workflow_state WHERE workflow_id=$1", workflow_id)
    if not row:
        return JSONResponse(status_code=404, content={"error": "not found"})
    payload = row["agent_payload"]
    return {
        "workflow_id": str(row["workflow_id"]),
        "incident_id": str(row["incident_id"]) if row["incident_id"] else None,
        "current_node": row["current_node"],
        "status": row["status"],
        "agent_payload": json.loads(payload) if isinstance(payload, str) else payload,
        "created_at": str(row["created_at"]),
        "last_updated": str(row["last_updated"]),
    }


@app.post("/api/workflows/{workflow_id}/approve")
async def approve(workflow_id: str, body: ApproveBody | None = None):
    await engine.approve(
        workflow_id,
        body.override_script if body else None,
        cascade=(body.cascade if body else False),
    )
    return {"ok": True}


@app.post("/api/workflows/{workflow_id}/reject")
async def reject(workflow_id: str):
    await engine.reject(workflow_id)
    return {"ok": True}


@app.get("/api/workflows/{workflow_id}/telemetry")
async def workflow_telemetry(workflow_id: str):
    """Agent-run telemetry in the context of a specific workflow: the agent's own
    span tree (every node + tool execution), the tool log stream, and the app
    metrics correlated to the incident window."""
    try:
        row = await db.fetchrow("SELECT * FROM workflow_state WHERE workflow_id=$1", workflow_id)
        if not row:
            return JSONResponse(status_code=404, content={"error": "not found"})
        incident_id = str(row["incident_id"]) if row.get("incident_id") else None
        spans = await db.fetch(
            "SELECT span_id, trace_id, parent_span_id, node, name, kind, status, duration_ms, attributes, started_at, ended_at "
            "FROM agent_spans WHERE workflow_id=$1 ORDER BY started_at, name",
            workflow_id,
        )
        logs = await db.fetch(
            "SELECT node, tool, level, message, attributes, ts FROM agent_logs "
            "WHERE workflow_id=$1 ORDER BY ts",
            workflow_id,
        )

        def _safe_attr(a):
            if a is None:
                return {}
            if isinstance(a, (dict, list)):
                return a
            if isinstance(a, str):
                try:
                    return json.loads(a)
                except Exception:
                    return {"raw": a}
            return a

        # Correlated app metrics: the incident's service, sampled over the incident window.
        metrics: dict[str, list[list[float]]] = {}
        summary: dict[str, dict] = {}
        incident = None
        if incident_id:
            incident = await db.fetchrow("SELECT * FROM incidents WHERE incident_id=$1", incident_id)
            svc = incident["service_id"] if incident else None
            if svc:
                start = incident["created_at"]
                end = incident["resolved_at"] if incident.get("resolved_at") else datetime.now(timezone.utc)
                for name in ("request.duration", "http.server.request.count", "http.server.request.error"):
                    samples = await db.fetch(
                        "SELECT extract(epoch FROM ts)::float AS t, value FROM metric_samples "
                        "WHERE service_id=$1 AND metric_name=$2 AND ts BETWEEN $3 AND $4 ORDER BY ts",
                        svc, name, start, end,
                    )
                    metrics[name] = [[round(s["t"] * 1000, 0), s["value"]] for s in samples]
                vals = [v for _, v in metrics.get("request.duration", []) if v > 0]
                if vals:
                    summary["request.duration"] = {"count": len(vals), "max": round(max(vals), 2)}
        return {
            "workflow_id": workflow_id,
            "incident_id": incident_id,
            "service_id": incident["service_id"] if incident else None,
            "incident_status": incident["status"] if incident else None,
            "created_at": str(row["created_at"]),
            "spans": [
                {
                    "span_id": str(s["span_id"]) if s.get("span_id") else None,
                    "trace_id": str(s["trace_id"]) if s.get("trace_id") else None,
                    "parent_span_id": str(s["parent_span_id"]) if s.get("parent_span_id") else None,
                    "node": s["node"],
                    "name": s["name"],
                    "kind": s["kind"],
                    "status": s["status"],
                    "duration_ms": s["duration_ms"],
                    "attributes": _safe_attr(s["attributes"]),
                    "started_at": str(s["started_at"]),
                }
                for s in spans
            ],
            "logs": [
                {
                    "node": l["node"],
                    "tool": l["tool"],
                    "level": l["level"],
                    "message": l["message"],
                    "attributes": _safe_attr(l["attributes"]),
                    "ts": str(l["ts"]),
                }
                for l in logs
            ],
            "metrics": metrics,
            "metric_summary": summary,
        }
    except Exception as exc:
        print(f"[workflow_telemetry] error for {workflow_id}: {exc}")
        return JSONResponse(status_code=500, content={"error": str(exc), "workflow_id": workflow_id})


# --------------------------------------------------------------------------
# CMDB / dashboard
# --------------------------------------------------------------------------
@app.get("/api/cmdb")
async def cmdb():
    rows = await db.fetch("SELECT service_id, team_owner, dependencies FROM cmdb_services")
    return [{"service_id": r["service_id"], "team_owner": r["team_owner"], "dependencies": json.loads(r["dependencies"])} for r in rows]


# --------------------------------------------------------------------------
# ServiceNow integration (simulated): push via EventBridge + incremental pull
# --------------------------------------------------------------------------
async def _ingest_snow_ticket(ticket: dict) -> dict:
    """Shared ingest path for a ServiceNow ticket: emit the EventBridge event,
    create the incident (deduped by external_ref), mark the ticket pushed."""
    await servicenow_sim.emit_eventbridge(ticket, f"ServiceNow incident {ticket['ticket_number']}")
    result = await trigger_incident(
        ticket["service_id"],
        f"ServiceNow incident {ticket['ticket_number']} ({ticket['state']})",
        severity=ticket["severity"],
        symptom=ticket["short_description"],
        source="servicenow",
        external_ref=ticket["ticket_number"],
    )
    if not result.get("reused"):
        await servicenow_sim.mark_pushed(ticket["ticket_number"])
    return {"ticket": ticket, "incident": result}


@app.post("/api/servicenow/simulate")
async def servicenow_simulate(body: SnowTicketBody):
    """Simulate an incident being created in ServiceNow and PUSHED to
    IncidentTwin via EventBridge (the rest of the pipeline is unchanged)."""
    ticket = await servicenow_sim.create_ticket(
        service_id=body.service_id,
        short_description=body.short_description,
        description=body.description,
        severity=body.severity,
        priority=body.priority,
        state=body.state,
        assignment_group=body.assignment_group,
    )
    return await _ingest_snow_ticket(ticket)


@app.post("/api/servicenow/webhook")
async def servicenow_webhook(body: SnowTicketBody):
    """ServiceNow -> EventBridge webhook: ingest a ticket pushed by ServiceNow."""
    ticket = await servicenow_sim.create_ticket(
        service_id=body.service_id,
        short_description=body.short_description,
        description=body.description,
        severity=body.severity,
        priority=body.priority,
        state=body.state,
        assignment_group=body.assignment_group,
    )
    return await _ingest_snow_ticket(ticket)


@app.post("/api/servicenow/ingest")
async def servicenow_ingest_single(body: dict):
    """1-click ingest: ingest any specific ticket from the Inbox into an active IncidentTwin incident."""
    t_num = body.get("ticket_number")
    if not t_num:
        raise HTTPException(400, "ticket_number required")
    ticket = await servicenow_sim.get_ticket(t_num)
    if not ticket:
        # Check if it can be refreshed from live ServiceNow
        ticket = await servicenow_sim.refresh_ticket(t_num)
    if not ticket:
        raise HTTPException(404, f"ticket {t_num} not found")
    return await _ingest_snow_ticket(ticket)


@app.post("/api/servicenow/sync")
async def servicenow_sync():
    """Pull mode: incrementally fetch tickets updated after the last watermark
    (ServiceNow -> EventBridge -> CockroachDB), then advance the cursor.
    Idempotent: a ticket that already has an incident (open OR resolved) is only
    marked pushed - it never re-opens a second incident for the same event."""
    pulled = []
    skipped = []
    try:
        new_tickets = await servicenow_sim.list_new_tickets()
        to_ingest = []
        for ticket in new_tickets or []:
            if not ticket or not isinstance(ticket, dict):
                continue
            t_num = ticket.get("ticket_number")
            if not t_num:
                continue
            existing = await db.fetchrow(
                "SELECT 1 AS x FROM incidents WHERE external_ref=$1 LIMIT 1",
                t_num,
            )
            if existing is None:
                to_ingest.append(ticket)
                pulled.append(t_num)
            else:
                skipped.append(t_num)
            await servicenow_sim.mark_pushed(t_num)

        # Ingest tickets asynchronously without blocking the HTTP response
        for t in to_ingest:
            asyncio.create_task(_ingest_snow_ticket(t))

        watermark = await servicenow_sim.set_watermark()
        return {"pulled": pulled, "skipped_existing": skipped, "count": len(pulled), "last_pulled_at": watermark}
    except Exception as exc:
        print(f"[servicenow_sync] sync error: {exc}")
        watermark = await servicenow_sim.get_watermark()
        return {"pulled": pulled, "skipped_existing": skipped, "count": len(pulled), "last_pulled_at": watermark, "warning": str(exc)}


@app.get("/api/servicenow/tickets")
async def servicenow_tickets(limit: int = 100):
    return await servicenow_sim.list_tickets(limit)


@app.get("/api/inbox")
async def inbox():
    """The ops-manager inbox: ServiceNow tickets joined to their IncidentTwin
    incidents, served from CockroachDB and polled by the UI."""
    tickets = await servicenow_sim.list_tickets(limit=100)
    incidents = await db.fetch("SELECT incident_id, status, external_ref FROM incidents ORDER BY created_at DESC LIMIT 200")
    by_ref = {i["external_ref"]: i for i in incidents if i.get("external_ref")}
    items = [
        {
            **t,
            "incident_id": str(by_ref[t["ticket_number"]]["incident_id"]) if t["ticket_number"] in by_ref else None,
            "incident_status": by_ref[t["ticket_number"]]["status"] if t["ticket_number"] in by_ref else None,
        }
        for t in tickets
    ]
    return {
        "items": items,
        "unpulled": sum(1 for t in tickets if not t["pushed"]),
        "last_pulled_at": await servicenow_sim.get_watermark(),
    }


# --------------------------------------------------------------------------
# Knowledge base (runbooks / SOPs / KB) - vectorized for agent retrieval
# --------------------------------------------------------------------------
@app.get("/api/knowledge")
async def knowledge_list(category: str | None = None, service_id: str | None = None, offset: int = 0, limit: int = 100):
    items = await knowledge.list_entries(category=category, service_id=service_id, limit=limit, offset=offset)
    total = await knowledge.count(category=category, service_id=service_id)
    return {"items": items, "total": total, "offset": offset, "limit": limit}


@app.get("/api/knowledge/search")
async def knowledge_search(q: str, category: str | None = None, service_id: str | None = None, offset: int = 0, limit: int = 50):
    items = await knowledge.search(q, category=category, service_id=service_id, limit=limit, offset=offset)
    return {"items": items, "total": len(items), "offset": offset, "limit": limit}


@app.get("/api/knowledge/{kb_id}")
async def knowledge_get(kb_id: str):
    entry = await knowledge.get_entry(kb_id)
    if not entry:
        raise HTTPException(status_code=404, detail="knowledge entry not found")
    return entry


@app.post("/api/knowledge")
async def knowledge_add(body: KnowledgeBody):
    entry = await knowledge.add_entry(
        category=body.category,
        title=body.title,
        content=body.content,
        service_id=body.service_id,
        tags=body.tags,
        source="manual",
        script=body.script,
    )
    return entry


@app.get("/api/memory")
async def api_memory(service_id: str = "checkout-api", q: str | None = None):
    """Typed agent memory. With ?q= returns the full recall (contextual /
    episodic / semantic / historic / vector) for that query; without, a
    per-type inventory summary for the memory dashboard."""
    if q:
        return await memory.recall(q, service_id, limit=3)
    return await memory.summary(service_id)


@app.get("/api/dashboard/learning")
async def learning_dashboard():
    rows = await db.fetch(
        "SELECT service_id, outcome, count(*) AS n FROM incident_memory GROUP BY service_id, outcome ORDER BY service_id"
    )
    total = sum(r["n"] for r in rows)
    success = sum(r["n"] for r in rows if r["outcome"] == "SUCCESS")
    resolved = (await db.fetchrow("SELECT count(*) AS n FROM incidents WHERE status='RESOLVED'"))["n"]
    open_ = (await db.fetchrow("SELECT count(*) AS n FROM incidents WHERE status NOT IN ('RESOLVED','FAILED','REJECTED')"))["n"]
    # Learned rules with rationale: latest SUCCESS action per service, plus the
    # FAILED actions the agent learned to avoid, with a confidence estimate.
    learned = await db.fetch(
        """
        SELECT m.memory_id, m.incident_id, m.service_id, m.symptom_description, m.resolution_script,
               m.outcome, m.rationale, m.created_at
        FROM incident_memory m
        JOIN (
            SELECT service_id, outcome, max(created_at) AS latest
            FROM incident_memory GROUP BY service_id, outcome
        ) x ON x.service_id = m.service_id AND x.outcome = m.outcome AND x.latest = m.created_at
        ORDER BY m.service_id, m.outcome
        """
    )
    facts = await db.fetch(
        "SELECT fact_id, service_id, fact, category, rationale, confidence, source_incident, created_at "
        "FROM semantic_memory ORDER BY created_at DESC"
    )

    def _clean_svc(s: str | None) -> str:
        if not s or (len(str(s)) == 32 and all(c in "0123456789abcdefABCDEF" for c in str(s))):
            return "checkout-api"
        return str(s)

    def _rationale(r: dict) -> str:
        if r.get("rationale"):
            return r["rationale"]
        svc = _clean_svc(r.get("service_id"))
        return (
            f"Historical {r['outcome']} for {svc}: observed "
            f"'{r.get('symptom_description') or 'a symptom'}', executed "
            f"'{r.get('resolution_script') or 'no script'}' -> {r['outcome']}"
        )

    return {
        "memory_total": total,
        "memory_success": success,
        "semantic_facts": len(facts),
        "avoidance_rate": round(100.0 * success / total, 1) if total else 0.0,
        "incidents_resolved": resolved,
        "incidents_open": open_,
        "by_service": [{"service_id": _clean_svc(r["service_id"]), "outcome": r["outcome"], "n": r["n"]} for r in rows],
        "learned_rules": [
            {
                "memory_id": str(r["memory_id"]),
                "incident_id": str(r["incident_id"]) if r["incident_id"] else None,
                "service_id": _clean_svc(r["service_id"]),
                "symptom_description": r["symptom_description"],
                "resolution_script": r["resolution_script"],
                "outcome": r["outcome"],
                "rationale": _rationale(r),
                "kind": "episodic",
                "created_at": str(r["created_at"]),
            }
            for r in learned
        ]
        + [
            {
                "memory_id": str(f["fact_id"]),
                "incident_id": str(f["source_incident"]) if f.get("source_incident") else None,
                "service_id": _clean_svc(f["service_id"]),
                "symptom_description": f["fact"],
                "resolution_script": None,
                "outcome": f["category"],
                "rationale": f["rationale"],
                "confidence": f["confidence"],
                "kind": "semantic",
                "created_at": str(f["created_at"]),
            }
            for f in facts
        ],
    }


def _bearer(request: Request) -> str | None:
    authz = request.headers.get("authorization", "")
    if authz.lower().startswith("bearer "):
        return authz[7:].strip()
    return None


# --------------------------------------------------------------------------
# Auth (login screen)
# --------------------------------------------------------------------------
@app.post("/api/auth/login")
async def login(body: LoginBody):
    user = await auth.authenticate(body.username, body.password)
    if not user:
        return JSONResponse(status_code=401, content={"error": "invalid username or password"})
    token = await auth.create_session(user["user_id"])
    return {"token": token, "user": user}


@app.get("/api/auth/me")
async def auth_me(request: Request):
    user = await auth.get_user_by_token(_bearer(request))
    if not user:
        return JSONResponse(status_code=401, content={"error": "not authenticated"})
    return {"user": user}


@app.post("/api/auth/logout")
async def auth_logout(request: Request):
    await auth.delete_session(_bearer(request))
    return {"ok": True}


# --------------------------------------------------------------------------
# Query Agent tool dispatch: entity references (ticket / incident) resolve
# through their tool (ServiceNow lookup / incident lookup), and unclear input
# asks a clarifying question instead of guessing.
# --------------------------------------------------------------------------
_TOOL_BY_INTENT = {
    "memory": "memory.recall",
    "tickets": "snow.list",
    "knowledge": "kb.retrieve",
    "remediation": "ccloud.log",
    "metrics": "metrics.latency",
    "incidents": "sql.incidents",
    "generic": "chat.clarify",
}
async def _ticket_rows(ref: str) -> list[dict]:
    return await db.fetch(
        "SELECT * FROM snow_tickets WHERE ticket_number ILIKE $1 ORDER BY updated_at DESC",
        f"{ref}%",
    )


async def _incident_rows(ref: str) -> list[dict]:
    if ref.startswith("INC"):
        clause = "inc_num ILIKE $1 OR external_ref ILIKE $1"
    else:
        clause = "incident_id::text LIKE $1"
    return await db.fetch(
        f"SELECT * FROM incidents WHERE {clause} ORDER BY created_at DESC LIMIT 20",
        f"{ref}%",
    )


async def _related_episodes(service_id: str | None, limit: int = 3) -> list[dict]:
    if not service_id:
        return []
    return await db.fetch(
        "SELECT memory_id, service_id, symptom_description, resolution_script, outcome, created_at "
        "FROM incident_memory WHERE service_id = $1 ORDER BY created_at DESC LIMIT $2",
        service_id, limit,
    )


def _memory_refs(eps: list[dict]) -> list[dict]:
    return [
        {
            "type": "memory",
            "id": str(e["memory_id"]),
            "title": f"Past episode · {e['service_id']} · {e['outcome']}",
            "snippet": f"'{e['symptom_description']}' → '{e['resolution_script']}'",
            "meta": {"outcome": e["outcome"]},
        }
        for e in eps
    ]


async def _ticket_detail(t: dict) -> dict:
    refs: list[dict] = [{
        "type": "ticket", "id": t["ticket_number"], "title": f"{t['ticket_number']} · {t['service_id']}",
        "snippet": t["short_description"],
        "meta": {"state": t["state"], "severity": t["severity"], "priority": t["priority"]},
    }]
    answer = [f"ServiceNow ticket **{t['ticket_number']}** ({t['service_id']}):"]
    answer.append(f"- Summary: {t['short_description']}")
    if t.get("description"):
        answer.append(f"- Description: {t['description']}")
    answer.append(f"- State: **{t['state']}** · Severity: {t['severity']} · Priority: {t['priority']}")
    answer.append(f"- Assignment group: {t.get('assignment_group')} · Pushed to SNOW: {'yes' if t.get('pushed') else 'no'}")
    if t.get("root_cause"):
        answer.append(f"- Root cause: {t['root_cause']}")
    if t.get("work_notes"):
        answer.append(f"- Work notes: {t['work_notes']}")
    if t.get("updated_at"):
        answer.append(f"- Updated: {str(t['updated_at'])[:19]}")
    linked = await db.fetchrow(
        "SELECT incident_id, status, severity, resolution_script, resolution_note, created_at "
        "FROM incidents WHERE inc_num = $1 OR external_ref = $1 LIMIT 1", t["ticket_number"],
    )
    if linked:
        answer.append(f"- Linked incident: `{str(linked['incident_id'])[:8]}` · status **{linked['status']}**")
        refs.append({
            "type": "incident", "id": str(linked["incident_id"]),
            "title": f"incident {str(linked['incident_id'])[:8]} · {linked['status']}",
            "snippet": linked.get("resolution_note") or linked.get("resolution_script") or t["short_description"],
            "meta": {"status": linked["status"], "service": t["service_id"]},
        })
        if linked.get("resolution_script"):
            answer.append(f"- Resolution: `{linked['resolution_script']}`")
    eps = await _related_episodes(t["service_id"])
    if eps:
        answer.append(f"- Agent memory ({len(eps)} past episode(s) for {t['service_id']}):")
        for e in eps:
            answer.append(f"  - {e['outcome']}: '{e['symptom_description']}' → `{e['resolution_script']}`")
    else:
        answer.append("- No past episodes in agent memory for this service yet.")
    refs.extend(_memory_refs(eps))
    return {
        "intent": "ticket_detail", "tool": "snow.lookup",
        "answer": "\n".join(answer),
        "references": refs,
        "sql": None, "rows": [], "columns": [], "count": 1,
    }


def _ticket_clarify(ref: str, tickets: list[dict]) -> dict:
    top = tickets[:5]
    lines = [
        f"- **{r['ticket_number']}** · {r['service_id']} · {r['severity']} · {r['state']} · {(r['short_description'] or '')[:80]}"
        for r in top
    ]
    if len(tickets) > len(top):
        lines.append(f"- … and {len(tickets) - len(top)} more")
    refs = [{
        "type": "ticket", "id": r["ticket_number"], "title": r["ticket_number"],
        "snippet": r["short_description"],
        "meta": {"state": r["state"], "severity": r["severity"]},
    } for r in top]
    return {
        "intent": "ticket_detail", "tool": "snow.lookup",
        "answer": (
            f"`{ref}` is ambiguous - I found {len(tickets)} ServiceNow tickets whose number starts with it. "
            "Which one did you mean?\n" + "\n".join(lines)
            + "\nPaste the full number and I'll pull the ticket details from ServiceNow."
        ),
        "references": refs, "sql": None, "rows": [], "columns": [], "count": len(tickets),
    }


async def _incident_detail(i: dict) -> dict:
    wf = await db.fetchrow(
        "SELECT workflow_id, current_node, status FROM workflow_state "
        "WHERE incident_id = $1 ORDER BY last_updated DESC LIMIT 1", i["incident_id"],
    )
    eps = await _related_episodes(i.get("service_id"), 3)
    refs: list[dict] = [{
        "type": "incident", "id": str(i["incident_id"]),
        "title": i.get("inc_num") or str(i["incident_id"])[:8],
        "snippet": i.get("symptom_description"),
        "meta": {"status": i.get("status"), "severity": i.get("severity"), "service": i.get("service_id")},
    }]
    answer = [f"Incident **{i.get('inc_num') or str(i['incident_id'])[:8]}** ({i.get('service_id')}):"]
    answer.append(f"- Status: **{i['status']}** · Severity: {i.get('severity')} · Source: {i.get('source')}")
    answer.append(f"- Symptom: {i.get('symptom_description')}")
    answer.append(
        f"- Reported: {str(i.get('created_at'))[:19]}"
        + (f" · Resolved: {str(i['resolved_at'])[:19]}" if i.get("resolved_at") else "")
    )
    if wf:
        answer.append(f"- Agent workflow: node **{wf['current_node']}** · {wf['status']}")
    if i.get("resolution_script"):
        answer.append(f"- Resolution: `{i['resolution_script']}`" + (f" — {i.get('resolution_note')}" if i.get("resolution_note") else ""))
    if eps:
        answer.append(f"- Agent memory ({len(eps)} past episode(s) for {i.get('service_id')}):")
        for e in eps:
            answer.append(f"  - {e['outcome']}: '{e['symptom_description']}' → `{e['resolution_script']}`")
    refs.extend(_memory_refs(eps))
    return {
        "intent": "incident_detail", "tool": "incident.lookup",
        "answer": "\n".join(answer),
        "references": refs,
        "sql": None, "rows": [], "columns": [], "count": 1,
    }


def _incident_clarify(ref: str, incs: list[dict], is_uuid: bool) -> dict:
    top = incs[:5]
    lines = [
        f"- **{i.get('inc_num') or str(i['incident_id'])[:8]}** · {i['service_id']} · {i['status']} · {(i.get('symptom_description') or '')[:80]}"
        for i in top
    ]
    if len(incs) > len(top):
        lines.append(f"- … and {len(incs) - len(top)} more")
    return {
        "intent": "incident_detail", "tool": "incident.lookup",
        "answer": (
            f"`{ref}` matched {len(incs)} incidents:\n" + "\n".join(lines)
            + (f"\nPaste the full number and I'll pull the incident details." if not is_uuid else "\nPaste the full UUID and I'll pull the incident details.")
        ),
        "references": [], "sql": None, "rows": [], "columns": [], "count": len(incs),
    }


async def _entity_tool(ref: str) -> dict:
    """Resolve a ticket/incident reference through its tool, or clarify."""
    if ref.startswith("INC"):
        tickets = await _ticket_rows(ref)
        if tickets:
            if len(tickets) == 1:
                return await _ticket_detail(tickets[0])
            return _ticket_clarify(ref, tickets)
        incs = await _incident_rows(ref)
        if len(incs) == 1:
            return await _incident_detail(incs[0])
        if len(incs) > 1:
            return _incident_clarify(ref, incs, is_uuid=False)
        return {
            "intent": "not_found", "tool": "entity.lookup",
            "answer": (
                f"I couldn't find a ServiceNow ticket or incident matching `{ref}`. Try a full number like "
                "**INC0010017**, or ask 'list the latest tickets' / 'how many incidents are open?'."
            ),
            "references": [], "sql": None, "rows": [], "columns": [], "count": 0,
        }
    incs = await _incident_rows(ref)
    if len(incs) == 1:
        return await _incident_detail(incs[0])
    if len(incs) > 1:
        return _incident_clarify(ref, incs, is_uuid=True)
    return {
        "intent": "not_found", "tool": "incident.lookup",
        "answer": "I couldn't find an incident with that reference. Try 'list recent incidents' to browse.",
        "references": [], "sql": None, "rows": [], "columns": [], "count": 0,
    }


# --------------------------------------------------------------------------
# Cockroach Query Agent chat (per-user conversations)
# --------------------------------------------------------------------------
async def _chat_reply(question: str) -> dict:
    """Produce the query-agent reply for one question (no persistence)."""
    from . import llm

    q = (question or "").strip()
    if llm.is_greeting(q):
        return {
            "intent": "greeting",
            "tool": "chat.greeting",
            "answer": (
                "Hi! I'm the IncidentTwin ops assistant. I answer questions about incidents, "
                "ServiceNow tickets, the agent's learned memory, runbooks/SOPs, metrics and "
                "remediations - all read live from CockroachDB. Try: 'what did we learn for "
                "checkout-api?', 'how many incidents are open?', 'latest ServiceNow tickets', "
                "or 'show me the KB runbooks'."
            ),
            "references": [],
            "sql": None,
            "rows": [],
            "columns": [],
            "count": 0,
        }

    # Entity references (INC numbers, incident UUIDs) go through their tool:
    # ServiceNow lookup for tickets, incident lookup for incidents. Partial
    # references ask for clarification instead of guessing.
    ref = llm.extract_entity_ref(q)
    if ref:
        return await _entity_tool(ref)

    intent = llm.classify_intent(q)
    if intent == "generic":
        return {
            "intent": "generic",
            "tool": "chat.clarify",
            "answer": (
                "I'm not sure what you'd like to look up. I can help with:\n"
                "- **Incidents**: 'how many incidents are open?', 'show recent incidents', 'get INC0010017'\n"
                "- **ServiceNow tickets**: 'list the latest tickets'\n"
                "- **Agent memory**: 'what did we learn for checkout-api?'\n"
                "- **Knowledge base**: 'find the runbook for scaling', 'list the SOPs'\n"
                "- **Remediation**: 'recent remediations', 'scale the cluster'\n"
                "- **Metrics**: 'p99 latency by service'\n"
                "What would you like to look up?"
            ),
            "references": [],
            "sql": None,
            "rows": [],
            "columns": [],
            "count": 0,
        }
    svc = llm.detect_service(q)
    # A service-ish subject that isn't a known CMDB service: ask instead of
    # recalling the closest-but-unrelated memory (e.g. "learn about payment
    # gateway" must not answer with checkout-api episodes).
    unknown_svc = llm.detect_unknown_service(q)
    if unknown_svc and not svc:
        svcs = await db.fetch("SELECT service_id FROM cmdb_services ORDER BY service_id")
        known = ", ".join(f"`{r['service_id']}`" for r in svcs)
        return {
            "intent": "unknown_service",
            "tool": "chat.clarify",
            "answer": (
                f"I don't have a service called **'{unknown_svc}'** in the CMDB, so I have no "
                f"memory, runbooks, tickets or metrics for it. I do know: {known}.\n"
                "Which one did you want to look at?"
            ),
            "references": [], "sql": None, "rows": [], "columns": [], "count": 0,
        }
    limit = 4 if intent == "memory" else 3

    # Typed memory recall frames every answer with the evidence the agent has.
    recall = await memory.recall(q, svc, limit=limit)
    ep = recall["episodic"]
    facts = recall["semantic"]["learned_facts"]
    kbase = recall["semantic"]["knowledge_base"]
    hist = recall["historic"]

    recall_refs: list[dict] = []
    for h in ep:
        recall_refs.append({
            "type": "memory",
            "id": h["memory_id"],
            "title": f"Past episode · {h['service_id']} · {h['outcome']}",
            "snippet": f"On {h['created_at'][:10]}, the symptom '{h['symptom']}' was resolved by '{h['resolution_script']}'.",
            "meta": {"similarity": h["similarity"], "outcome": h["outcome"]},
        })
    for f in facts:
        recall_refs.append({
            "type": "fact",
            "id": f["fact_id"],
            "title": f"Learned rule · {f['service_id'] or 'all services'}",
            "snippet": f["fact"],
            "meta": {"confidence": f["confidence"], "rationale": f["rationale"]},
        })
    for k in kbase:
        recall_refs.append({
            "type": "knowledge",
            "id": k["kb_id"],
            "title": f"{k['title']} · {k['category']}",
            "snippet": (k["content"] or "")[:180],
            "meta": {"similarity": k["similarity"], "service_id": k.get("service_id")},
        })

    rows_out: list[list[str]] = []
    cols: list[str] = []
    sql: str | None = None
    sql_refs: list[dict] = []

    if intent == "knowledge":
        # Vector semantic search strictly for top 2-3 matching knowledge documents
        top_kbs = kbase[:3]
        refs = [
            {
                "type": "knowledge",
                "id": k["kb_id"],
                "title": f"{k['title']} · {k.get('category', 'kb').upper()}",
                "snippet": (k.get("content") or "")[:200],
                "meta": {"similarity": k.get("similarity"), "service_id": k.get("service_id")},
            }
            for k in top_kbs
        ]
        count = len(refs)
        cols = ["category", "title", "service", "content", "script"]
        rows_out = [
            [k.get("category", "kb"), k.get("title", ""), k.get("service_id") or "all", (k.get("content") or "")[:120], k.get("script") or ""]
            for k in top_kbs
        ]
        sql = f"-- Vector similarity search (<->) on CockroachDB knowledge_base (top {len(refs)} matches)"
    elif intent != "memory":
        sql = llm.query_agent_sql(q)
        sql = sql.strip().rstrip(";")
        if sql.upper().lstrip().startswith("SELECT"):
            try:
                rows = await db.fetch(sql)
                cols = list(rows[0].keys()) if rows else []
                rows_out = [[str(v) for v in r.values()] for r in rows]
                if intent == "incidents":
                    for r in rows:
                        sql_refs.append({
                            "type": "incident",
                            "id": r.get("incident_id"),
                            "title": r.get("external_ref") or (str(r.get("incident_id"))[:8] if r.get("incident_id") else "incident"),
                            "snippet": r.get("symptom_description"),
                            "meta": {"service": r.get("service_id"), "status": r.get("status"), "severity": r.get("severity")},
                        })
                elif intent == "tickets":
                    for r in rows:
                        sql_refs.append({
                            "type": "ticket",
                            "id": r.get("ticket_number"),
                            "title": r.get("ticket_number"),
                            "snippet": r.get("short_description"),
                            "meta": {"service": r.get("service_id"), "state": r.get("state"), "severity": r.get("severity")},
                        })
                elif intent == "remediation":
                    for r in rows:
                        sql_refs.append({
                            "type": "remediation",
                            "id": r.get("cluster_id"),
                            "title": f"{r.get('action')} → {r.get('target_vcpu')} vCPU",
                            "snippet": r.get("status"),
                            "meta": {"status": r.get("status")},
                        })
                elif intent == "metrics":
                    for r in rows:
                        if "p99_ms" in r or "metric_name" in r or "value" in r:
                            metric_n = r.get("metric_name") or "request.duration"
                            p99_val = r.get("p99_ms") or r.get("value") or "—"
                            sql_refs.append({
                                "type": "metric",
                                "id": f"{r.get('service_id')}:{metric_n}",
                                "title": f"{r.get('service_id')} · {metric_n}",
                                "snippet": f"p99 ≈ {p99_val} ms",
                                "meta": {"p99_ms": p99_val},
                            })
            except Exception as exc:
                return {"intent": intent, "answer": f"I ran into a problem answering that: {exc}", "references": recall_refs[:3], "sql": sql, "rows": [], "columns": [], "count": 0}
        refs = sql_refs + recall_refs[:3]
    else:
        refs = recall_refs[:4]

    # Deterministic, human-friendly synthesis grounded in the recall + rows.
    count = len(rows_out)
    ok = hist["outcomes"].get("SUCCESS", 0)
    failed = hist["outcomes"].get("FAILED", 0)
    scope = svc or "all services"
    ep_line = (
        f"I found {len(ep)} similar past episode(s); the closest matched '{ep[0]['symptom']}' → "
        f"'{ep[0]['resolution_script']}' ({round(ep[0]['similarity'] * 100)}% similar)."
        if ep else "No similar past episodes matched."
    )
    fact_line = (
        f"Learned rules: " + "; ".join(f"'{f['fact']}' ({round(f['confidence'] * 100)}% confident)" for f in facts)
        if facts else "No distilled facts yet (a successful remediation consolidates them)."
    )
    hist_line = f"Over the last 7 days for {scope}: {hist['incidents_7d']} incidents, {ok} SUCCESS / {failed} FAILED in memory."

    if intent == "memory":
        kb_line = (
            "; ".join(f"'{k['title']}' ({round(k['similarity'] * 100)}% relevant)" for k in kbase) if kbase
            else "No KB runbooks matched."
        )
        answer = (
            f"Here's what the agent remembers for {scope}. {hist_line} "
            f"{ep_line} {fact_line} Knowledge base: {kb_line}."
        )
    elif intent in ("tickets", "incidents"):
        noun = "incidents" if intent == "incidents" else "tickets"
        n = len(rows_out)
        first = rows_out[0] if rows_out else []
        if cols and "n" in cols and n:
            total = 0
            parts = []
            for r in rows_out:
                try:
                    cnt = int(r[cols.index("n")])
                except (ValueError, TypeError, IndexError):
                    cnt = 0
                total += cnt
                label = (
                    r[cols.index("status")] if "status" in cols
                    else r[cols.index("state")] if "state" in cols
                    else (r[0] if r else "?")
                )
                parts.append(f"{label} {cnt}")
            answer = (
                f"I found {total} {noun} by current state: " + ", ".join(parts) + "."
                + f" Backing that up, {hist_line} {ep_line}"
            )
            count = total
        else:
            answer = (
                f"I found {n} matching {noun if n != 1 else noun[:-1]}"
                + (f" (e.g. {', '.join(str(v) for v in first)})." if first else ". ")
                + f" Backing that up, {hist_line} {ep_line}"
            )
    elif intent == "metrics":
        answer = (
            f"Latest request latency (p99) by service: " + "; ".join(", ".join(str(v) for v in r) for r in rows_out)
            if rows_out else "No latency samples in the last 15 minutes."
        ) + f" {hist_line}"
    elif intent == "knowledge":
        if kbase:
            top_kb = kbase[0]
            sim_pct = round(top_kb.get("similarity", 0.8) * 100)
            kb_content = top_kb.get("content", "")
            kb_script = top_kb.get("script", "")
            answer = (
                f"**Recommended Procedure:** {top_kb['title']} ({top_kb.get('category', 'runbook').upper()} · {sim_pct}% match)\n\n"
                f"{kb_content}\n\n"
            )
            if kb_script:
                answer += f"**Remediation Action / Script:**\n```bash\n{kb_script}\n```\n\n"
            if len(kbase) > 1:
                other_titles = "; ".join(f"'{other['title']}'" for other in kbase[1:3])
                answer += f"Related Runbooks: {other_titles}. "
            answer += f"{hist_line}"
        else:
            row_dicts = [dict(zip(cols, r)) for r in rows_out]
            if row_dicts:
                first_kb = row_dicts[0]
                answer = (
                    f"**Knowledge Article:** {first_kb.get('title')} ({first_kb.get('category', 'kb').upper()})\n\n"
                    f"{first_kb.get('content', '')}\n\n"
                )
                if first_kb.get("script"):
                    answer += f"**Action / Script:**\n```bash\n{first_kb.get('script')}\n```\n\n"
                answer += f"{ep_line} {hist_line}"
            else:
                answer = f"No specific runbook found in the knowledge base for '{q}'. {ep_line} {hist_line}"
    else:
        answer = (
            f"For {scope}: {hist_line} {ep_line} {fact_line}"
            + (" Recent remediations: " + "; ".join(f"'{r['action']}' → {r['target_vcpu']} vCPU ({r['status']})" for r in hist["recent_remediations"][:3]) + "." if hist["recent_remediations"] else "")
        )

    return {
        "intent": intent,
        "tool": _TOOL_BY_INTENT.get(intent, "sql.incidents"),
        "answer": answer,
        "references": refs,
        "sql": sql,
        "rows": rows_out,
        "columns": cols,
        "count": count,
    }


@app.post("/api/chat")
async def chat(body: ChatBody, request: Request):
    """Cockroach Query Agent chatbot, persisted per user. Every question pulls
    the agent's typed memory recall as supporting context, runs a read-only SQL
    query for structured answers, and returns the answer plus references."""
    user = await auth.get_user_by_token(_bearer(request))
    if not user:
        return JSONResponse(status_code=401, content={"error": "authentication required"})

    q = (body.question or "").strip()
    if not q:
        return JSONResponse(status_code=422, content={"error": "question required"})

    conv_id = body.conversation_id
    if conv_id:
        conv = await chat_store.get_conversation(user["user_id"], conv_id)
        if not conv:
            return JSONResponse(status_code=404, content={"error": "conversation not found"})
    else:
        conv_id = await chat_store.create_conversation(user["user_id"], q[:80])

    await chat_store.add_message(conv_id, user["user_id"], "user", q)
    reply = await _chat_reply(q)
    await chat_store.add_message(
        conv_id,
        user["user_id"],
        "assistant",
        reply["answer"],
        intent=reply.get("intent"),
        tool=reply.get("tool"),
        sql=reply.get("sql"),
        cols=reply.get("columns"),
        rows=reply.get("rows"),
        references=reply.get("references"),
    )
    return {**reply, "conversation_id": conv_id}


@app.get("/api/chat/conversations")
async def chat_conversations(request: Request):
    user = await auth.get_user_by_token(_bearer(request))
    if not user:
        return JSONResponse(status_code=401, content={"error": "authentication required"})
    return await chat_store.list_conversations(user["user_id"])


@app.get("/api/chat/conversations/{conversation_id}")
async def chat_conversation_detail(conversation_id: str, request: Request):
    user = await auth.get_user_by_token(_bearer(request))
    if not user:
        return JSONResponse(status_code=401, content={"error": "authentication required"})
    conv = await chat_store.get_conversation(user["user_id"], conversation_id)
    if not conv:
        return JSONResponse(status_code=404, content={"error": "conversation not found"})
    return conv


@app.delete("/api/chat/conversations/{conversation_id}")
async def chat_conversation_delete(conversation_id: str, request: Request):
    user = await auth.get_user_by_token(_bearer(request))
    if not user:
        return JSONResponse(status_code=401, content={"error": "authentication required"})
    await chat_store.delete_conversation(user["user_id"], conversation_id)
    return {"ok": True}


@app.get("/api/health")
async def health():
    return {"status": "ok", "service": "incidenttwin-backend", "vector_dim": settings.vector_dim, "subscribers": hub.count}


# --------------------------------------------------------------------------
# WebSocket (live command center feed)
# --------------------------------------------------------------------------
@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    hub.subscribe(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        hub.unsubscribe(ws)
    except Exception:
        hub.unsubscribe(ws)


# --------------------------------------------------------------------------
# Production Frontend SPA Static File Serving
# --------------------------------------------------------------------------
_dist_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "dist"))
if os.path.exists(_dist_dir):
    _assets_dir = os.path.join(_dist_dir, "assets")
    if os.path.exists(_assets_dir):
        app.mount("/assets", StaticFiles(directory=_assets_dir), name="static-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        # Allow API, docs, and telemetry routes to pass through
        if full_path.startswith(("api", "docs", "redoc", "openapi.json", "telemetry", "ws")):
            raise HTTPException(status_code=404, detail="Not Found")
        file_path = os.path.join(_dist_dir, full_path)
        if full_path and os.path.isfile(file_path):
            return FileResponse(file_path)
        return FileResponse(os.path.join(_dist_dir, "index.html"))

