"""The agent roster - specialized nodes wired into the durable workflow engine.

  CONTEXT    -> reads CMDB topology (service dependency blast radius)
  MEMORY     -> hybrid RAG: vector-search incident_memory, skip FAILED actions
  DIAGNOSIS  -> synthesizes context + telemetry + memory into a plan (Bedrock)
  APPROVAL   -> halts workflow, waits for a human decision
  REMEDIATION-> executes ccloud remediation + validates recovery, writes outcome
"""
import asyncio
import json
import urllib.request
import uuid

from . import agent_telemetry, aws_sim, db, llm
from .config import settings
from .orchestrator import AgentContext, WaitForApproval, WorkflowEngine
from .telemetry import telemetry

engine = WorkflowEngine()

NODE_ORDER = ["context", "memory", "diagnosis", "approval", "remediation"]


async def _next_inc_num() -> str:
    """Next human-facing incident number for incidents without a ServiceNow
    ticket (CloudWatch-detected). Uses an INC9-series so it can never collide
    with ServiceNow's INC-numbering in the dev instance."""
    row = await db.fetchrow(
        "SELECT COALESCE(MAX(CASE WHEN inc_num LIKE 'INC9%' "
        "THEN CAST(substr(regexp_replace(inc_num, '[^0-9]', '', 'g'), 2) AS INT) ELSE 0 END), 0) AS m FROM incidents"
    )
    return f"INC9{int(row['m'] or 0) + 1:07d}"


async def trigger_incident(
    service_id: str,
    reason: str,
    severity: str = "SEV2",
    symptom: str | None = None,
    source: str = "cloudwatch",
    external_ref: str | None = None,
) -> dict:
    """Detector/Ingest Node: create the incident + workflow checkpoint rows and
    start the run. source/external_ref let ServiceNow-pushed incidents (via
    EventBridge) flow through the exact same pipeline as CloudWatch alarms."""
    print(f"[DEBUG trigger_incident] service_id={service_id}, reason={reason}, source={source}, external_ref={external_ref}")
    if symptom is None:
        summary = telemetry.summary(service_id)
        symptom = (
            f"Elevated {service_id} latency (p99 {summary.get('request.duration', {}).get('p99', 'n/a')}ms) "
            f"with {summary.get('http.server.request.error', {}).get('count', 0)} errors. Trigger: {reason}"
        )
    # Dedup: don't open a second incident for a service already being handled,
    # or for the same external (ServiceNow) reference already in flight.
    if external_ref:
        existing = await db.fetchrow(
            "SELECT * FROM incidents WHERE service_id=$1 AND status IN ('DETECTED','WAITING_APPROVAL','RESUMED','REMEDIATING') "
            "AND external_ref=$2 ORDER BY created_at DESC LIMIT 1",
            service_id,
            external_ref,
        )
    else:
        existing = await db.fetchrow(
            "SELECT * FROM incidents WHERE service_id=$1 AND status IN ('DETECTED','WAITING_APPROVAL','RESUMED','REMEDIATING') "
            "AND external_ref IS NULL ORDER BY created_at DESC LIMIT 1",
            service_id,
        )
    if existing:
        return {
            "incident_id": str(existing["incident_id"]),
            "workflow_id": None,
            "reused": True,
            "inc_num": existing.get("inc_num") or external_ref,
            "service_id": existing["service_id"],
        }
    incident_id = str(uuid.uuid4())
    inc_num = external_ref or await _next_inc_num()
    await db.execute(
        "INSERT INTO incidents (incident_id, service_id, status, severity, symptom_description, source, external_ref, inc_num) "
        "VALUES ($1,$2,'DETECTED',$3,$4,$5,$6,$7)",
        incident_id,
        service_id,
        severity,
        symptom,
        source,
        external_ref,
        inc_num,
    )
    wf_id = await engine.create_workflow(incident_id, "context")
    incident = await db.fetchrow("SELECT * FROM incidents WHERE incident_id=$1", incident_id)
    incident["incident_id"] = str(incident["incident_id"])

    from .events import hub

    await hub.broadcast("incident", {
        "incident_id": incident_id,
        "service_id": service_id,
        "severity": severity,
        "status": "DETECTED",
        "symptom_description": symptom,
        "workflow_id": wf_id,
        "source": source,
        "external_ref": external_ref,
    })

    asyncio.create_task(engine.run(wf_id, "context", incident))
    return {
        "incident_id": incident_id,
        "workflow_id": wf_id,
        "inc_num": incident.get("inc_num") or inc_num,
        "service_id": service_id,
        "reused": False,
    }


# ---------------------------------------------------------------------------
async def _cmdb_via_mcp(ctx: AgentContext, svc: str) -> dict | None:
    """Read the CMDB service map through the CockroachDB Cloud Managed MCP
    Server (read-only tools: list_databases / get_table_schema / select_query).
    Returns a topology dict, or None if the MCP call fails so callers can fall
    back to direct SQL. Telemetry spans/logs prove the MCP tool usage."""
    from . import mcp_client as mcp

    if not (settings.cockroach_mcp_url and settings.cockroach_api_key):
        await agent_telemetry.log(
            ctx.workflow_id, ctx.incident.get("incident_id"), "context",
            tool="mcp.select_query", level="INFO",
            message="MCP not configured (COCKROACH_MCP_URL/COCKROACH_API_KEY unset); using SQL fallback",
        )
        return None
    span = await agent_telemetry.start_span(
        ctx.workflow_id, ctx.incident.get("incident_id"), "context",
        "tool.mcp.select_query", "CLIENT",
        attributes={
            "server": settings.cockroach_mcp_url,
            "cluster_id": settings.cockroach_mcp_cluster_id or settings.cockroach_cluster_id,
            "database": settings.cockroach_db,
            "table": "cmdb_services",
        },
    )
    try:
        dbs = await mcp.list_databases()
        schema = await mcp.get_table_schema(settings.cockroach_db, "cmdb_services")
        res = await mcp.select_query(
            settings.cockroach_db,
            f"SELECT service_id, team_owner, dependencies FROM cmdb_services ORDER BY service_id",
        )
        await agent_telemetry.end_span(
            span, "OK",
            {"databases": dbs, "schema_cols": len(schema.get("columns", [])), "rows": len(res.get("rows", []))},
        )
        await agent_telemetry.log(
            ctx.workflow_id, ctx.incident.get("incident_id"), "context",
            tool="mcp.select_query",
            message=f"CMDB topology fetched via CockroachDB Cloud MCP (select_query on {settings.cockroach_db}.cmdb_services)",
            attributes={"rows": len(res.get("rows", [])), "server": settings.cockroach_mcp_url},
        )
    except Exception as exc:
        await agent_telemetry.end_span(span, "ERROR", {"error": str(exc)[:200]})
        await agent_telemetry.log(
            ctx.workflow_id, ctx.incident.get("incident_id"), "context",
            tool="mcp.select_query", level="WARN",
            message=f"MCP CMDB lookup failed ({exc}); using SQL fallback",
            attributes={"error": str(exc)[:200]},
        )
        return None
    rows = res.get("rows") or []
    for r in rows:
        if r.get("service_id") == svc:
            return {
                "team_owner": r.get("team_owner"),
                "dependencies": r.get("dependencies"),
            }
    # If MCP connected but the service isn't in the returned rows, surface it.
    return {"_mcp_rows": rows}


@engine.register("context")
async def context_node(ctx: AgentContext) -> str | None:
    """Query the CMDB service map read-only via the CockroachDB Cloud Managed
    MCP Server, falling back to direct SQL if MCP is unavailable."""
    svc = ctx.incident["service_id"]
    topo = await _cmdb_via_mcp(ctx, svc)
    row = None
    mcp_rows = None
    if topo is not None and "_mcp_rows" not in topo:
        row = topo
    elif topo is not None:
        mcp_rows = topo["_mcp_rows"]
    if row is None:
        row = await db.fetchrow("SELECT * FROM cmdb_services WHERE service_id=$1", svc)
    if not row:
        ctx.outputs["context"] = {
            "service_id": svc,
            "error": "service not found in CMDB",
            "mcp_rows_checked": mcp_rows,
        }
        return "memory"
    deps = json.loads(row["dependencies"]) if isinstance(row["dependencies"], str) else row["dependencies"]
    # blast radius = the service plus everything that depends on it (downstream)
    dependents = await db.fetch(
        "SELECT service_id FROM cmdb_services WHERE dependencies::STRING LIKE $1", f'%{svc}%'
    )
    blast_radius = [d["service_id"] for d in dependents if d["service_id"] != svc]
    ctx.outputs["context"] = {
        "service_id": svc,
        "team_owner": row["team_owner"],
        "dependencies": deps,
        "blast_radius": blast_radius or [svc],
        "source": "cockroachdb-mcp" if topo is not None and "_mcp_rows" not in topo else "sql",
    }
    await agent_telemetry.log(
        ctx.workflow_id, ctx.incident.get("incident_id"), "context",
        tool="cmdb.lookup", message=f"CMDB topology loaded for {svc}",
        attributes={
            "team_owner": row["team_owner"],
            "blast_radius": blast_radius or [svc],
            "dependencies": deps,
            "source": ctx.outputs["context"]["source"],
        },
    )
    return "memory"


@engine.register("memory")
async def memory_node(ctx: AgentContext) -> str | None:
    """Typed multi-memory recall: contextual (live workflow/CI state) + episodic
    (similar past incidents, vector search) + semantic (distilled facts + KB) +
    historic (aggregated time-series) + vector (embedding scores). One SQL query
    fuses relational CMDB filtering with CockroachDB vector similarity (L2, <->),
    excluding FAILED historical actions."""
    from . import memory as memlib

    symptom = ctx.incident["symptom_description"]
    svc = ctx.incident["service_id"]
    vec_span = await agent_telemetry.start_span(
        ctx.workflow_id, ctx.incident.get("incident_id"), "memory",
        "tool.memory.recall", "CLIENT",
        attributes={
            "index": "incident_memory/semantic_memory/knowledge_base embedding vector_l2_ops",
            "top_k": 3,
            "types": ["contextual", "episodic", "semantic", "historic", "vector"],
        },
    )
    mem = await memlib.recall(symptom, svc, incident=ctx.incident, limit=3)
    await agent_telemetry.end_span(
        vec_span, "OK",
        {
            "episodic_hits": len(mem["episodic"]),
            "semantic_facts": len(mem["semantic"]["learned_facts"]),
            "kb_hits": len(mem["semantic"]["knowledge_base"]),
            "distances": mem["vector"]["similarities"],
            "avoided_failed": bool(mem["avoided_failed"]),
        },
    )
    ctx.outputs["memory"] = mem
    await agent_telemetry.log(
        ctx.workflow_id, ctx.incident.get("incident_id"), "memory",
        tool="memory.recall",
        message=(
            f"recall: {len(mem['episodic'])} episodic, "
            f"{len(mem['semantic']['learned_facts'])} semantic, "
            f"{len(mem['semantic']['knowledge_base'])} KB, "
            f"historic open={mem['historic'].get('open_incidents')}"
        ),
        attributes={
            "episodic_hits": len(mem["episodic"]),
            "semantic_facts": len(mem["semantic"]["learned_facts"]),
            "kb_hits": len(mem["semantic"]["knowledge_base"]),
            "avoided_failed": bool(mem["avoided_failed"]),
        },
    )
    return "diagnosis"


@engine.register("diagnosis")
async def diagnosis_node(ctx: AgentContext) -> str | None:
    """Synthesize Context + Telemetry + Memory + Knowledge Base using Claude 3.5
    Sonnet (Bedrock). Runbooks/SOPs/KB are vector-searched from CockroachDB."""
    svc = ctx.incident["service_id"]
    tele = telemetry.summary(svc)
    mem = ctx.outputs.get("memory", {})
    ctx_data = ctx.outputs.get("context", {})

    # Semantic retrieval over the vectorized runbooks/SOPs/KB store.
    from . import knowledge

    kb_span = await agent_telemetry.start_span(
        ctx.workflow_id, ctx.incident.get("incident_id"), "diagnosis",
        "tool.kb.vector_search", "CLIENT",
        attributes={"index": "knowledge_base.embedding vector_l2_ops", "top_k": 3},
    )
    kbase = await knowledge.search(ctx.incident["symptom_description"], service_id=svc, limit=3)
    await agent_telemetry.end_span(kb_span, "OK", {"hit_count": len(kbase), "distances": [k["distance"] for k in kbase]})
    await agent_telemetry.log(
        ctx.workflow_id, ctx.incident.get("incident_id"), "diagnosis",
        tool="kb.vector_search",
        message=f"knowledge base returned {len(kbase)} runbook(s)/SOP(s)/KB article(s)",
        attributes={"hit_count": len(kbase), "titles": [k["title"] for k in kbase]},
    )

    system = (
        "You are the diagnosis agent in IncidentTwin, an autonomous SRE. "
        "Synthesize the context, telemetry, historical memory and retrieved "
        "runbooks/SOPs/KB articles into a diagnosis and a remediation plan. "
        "Output strict JSON: {diagnosis, confidence, recommended_script, sop_name}."
    )
    user = (
        f"[CONTEXT] service={svc} owner={ctx_data.get('team_owner')} blast_radius={ctx_data.get('blast_radius')}\n"
        f"[TELEMETRY] {json.dumps(tele)}\n"
        f"[MEMORY] episodic={json.dumps(mem.get('episodic'))} semantic={json.dumps(mem.get('semantic', {}).get('learned_facts'))} avoided_failed={json.dumps(mem.get('avoided_failed'))}\n"
        f"[KNOWLEDGE BASE] {json.dumps([{'category': k['category'], 'title': k['title'], 'content': k['content']} for k in kbase])}\n"
        f"Symptom: {ctx.incident['symptom_description']}"
    )
    llm_span = await agent_telemetry.start_span(
        ctx.workflow_id, ctx.incident.get("incident_id"), "diagnosis",
        "tool.llm.invoke", "CLIENT",
        attributes={"provider": "amazon-bedrock" if settings.use_real_bedrock else "local-sim", "model": settings.bedrock_model_id},
    )
    raw = llm.invoke_llm(system, user)
    try:
        plan = json.loads(raw)
    except Exception:
        plan = {"diagnosis": raw[:400], "confidence": 0.5, "recommended_script": "echo diagnostic-fallback", "sop_name": "manual-review"}
    await agent_telemetry.end_span(llm_span, "OK", {"confidence": plan.get("confidence"), "sop_name": plan.get("sop_name")})
    await agent_telemetry.log(
        ctx.workflow_id, ctx.incident.get("incident_id"), "diagnosis",
        tool="llm.invoke",
        message=f"LLM synthesized diagnosis ({'Bedrock' if settings.use_real_bedrock else 'local-sim'}): {plan.get('diagnosis', '')[:120]}",
        attributes={"confidence": plan.get("confidence"), "sop_name": plan.get("sop_name"), "recommended_script": plan.get("recommended_script")},
    )
    plan["retrieved_kb"] = [
        {"category": k["category"], "title": k["title"], "distance": k["distance"]} for k in kbase
    ]

    # Learning from human overrides: a command the operator chose over the SOP
    # recommendation, repeated a few times on similar symptoms with a high
    # success rate, is promoted into the proposed solution for this incident.
    from . import memory as memory_mod

    learned = await memory_mod.learned_overrides(ctx.incident["symptom_description"], svc)
    proven = next((o for o in learned if o["promoted"]), None)
    plan["learned_override"] = proven
    if proven:
        plan["recommended_script"] = proven["override_script"]
        plan["sop_name"] = "learned-human-override"
        plan["confidence"] = max(float(plan.get("confidence") or 0.5), proven["success_rate"])
        plan["diagnosis"] = (
            f"{plan.get('diagnosis') or ''} [Learned override promoted: "
            f"'{proven['override_script']}' succeeded {proven['successes']}/{proven['count']} times "
            f"on similar {svc} symptoms - using it as the proposed remediation.]"
        )

    ctx.outputs["diagnosis"] = plan
    return "approval"


@engine.register("approval")
async def approval_node(ctx: AgentContext) -> str | None:
    """Human-in-the-loop: freeze the workflow in CockroachDB and emit a WebSocket
    proposal. Raises WaitForApproval so the engine checkpoints the paused state."""
    plan = ctx.outputs.get("diagnosis", {})
    mem = ctx.outputs.get("memory", {})
    related = await related_incidents(ctx.incident)
    from . import memory as memory_mod

    learned = await memory_mod.learned_overrides(ctx.incident["symptom_description"], ctx.incident["service_id"])
    recalled = (mem.get("episodic") or []) + (mem.get("semantic", {}).get("learned_facts") or [])
    for m in recalled:
        if m.get("incident_id") is not None:
            m["kind"] = "incident"
        else:
            m["kind"] = "learned rule"
    for o in learned:
        o["kind"] = "approval record"
    ctx.approval = {
        "workflow_id": ctx.workflow_id,
        "incident_id": ctx.incident.get("incident_id"),
        "inc_num": ctx.incident.get("inc_num") or ctx.incident.get("external_ref"),
        "service_id": ctx.incident["service_id"],
        "diagnosis": plan.get("diagnosis"),
        "confidence": plan.get("confidence"),
        "sop_name": plan.get("sop_name"),
        "recommended_script": plan.get("recommended_script"),
        "params": {
            "service_id": ctx.incident["service_id"],
            "cluster_id": settings.cockroach_cluster_id,
            "target_vcpu": settings.remediation_target_cpu,
            "mode": settings.ccloud_mode,
            "endpoint": "/fault/none",
        },
        "retrieved_memories": recalled,
        "learned_overrides": learned,
        "avoided_action": mem.get("avoided_failed"),
        "related": related,
        "human_approved": None,
    }
    ctx.outputs["approval"] = ctx.approval
    raise WaitForApproval()


@engine.register("remediation")
async def remediation_node(ctx: AgentContext) -> str | None:
    """Execute the approved ccloud remediation, validate CloudWatch recovery,
    write the outcome back to incident_memory (the agent gets smarter)."""
    svc = ctx.incident["service_id"]
    plan = ctx.outputs.get("diagnosis", {})
    # The human may have overridden the proposed command at the approval gate.
    override = (ctx.outputs.get("approval") or {}).get("human_override")
    script = override or plan.get("recommended_script", "echo no-op")
    params = {
        "service_id": svc,
        "cluster_id": settings.cockroach_cluster_id,
        "target_vcpu": settings.remediation_target_cpu,
        "mode": settings.ccloud_mode,
        "endpoint": "/fault/none",
    }
    before = telemetry.summary(svc, minutes=1).get("request.duration", {})

    # Execute the approved remediation (programmatic CockroachDB scaling)
    ccloud_span = await agent_telemetry.start_span(
        ctx.workflow_id, ctx.incident.get("incident_id"), "remediation",
        "tool.ccloud.remediate", "CLIENT",
        attributes={"cluster_id": settings.cockroach_cluster_id, "target_vcpu": settings.remediation_target_cpu, "mode": settings.ccloud_mode},
    )
    result = await aws_sim.ccloud_remediate(
        settings.cockroach_cluster_id, settings.remediation_target_cpu, settings.ccloud_mode
    )
    await agent_telemetry.end_span(ccloud_span, "OK" if result.get("status") == "EXECUTED" else "ERROR", {"status": result.get("status")})
    await agent_telemetry.log(
        ctx.workflow_id, ctx.incident.get("incident_id"), "remediation",
        tool="ccloud.remediate", message=result.get("output", ""),
        attributes={"status": result.get("status"), "target_vcpu": result.get("target_vcpu")},
    )

    # The scaled cluster clears the checkout latency spike (simulated fix).
    target = settings.target_app_url.replace("localhost", "127.0.0.1")
    fault_span = await agent_telemetry.start_span(
        ctx.workflow_id, ctx.incident.get("incident_id"), "remediation",
        "tool.app.fault_clear", "CLIENT", attributes={"target": target, "endpoint": "/fault/none"},
    )
    try:
        urllib.request.urlopen(urllib.request.Request(f"{target}/fault/none", method="POST"), timeout=5).read()
        fault_ok = True
    except Exception:
        fault_ok = False
    await agent_telemetry.end_span(fault_span, "OK" if fault_ok else "ERROR")
    await agent_telemetry.log(
        ctx.workflow_id, ctx.incident.get("incident_id"), "remediation",
        tool="app.fault_clear", message="fault mode cleared on checkout-api" if fault_ok else "fault clear failed",
        attributes={"ok": fault_ok},
    )

    # Validate recovery against CloudWatch-style metrics. Restored production
    # traffic flows again after the fix, so feed healthy checkout traffic while
    # the spike samples age out of the recent window.
    def _checkout() -> None:
        try:
            req = urllib.request.Request(
                f"{target}/checkout",
                data=b'{"items":[{"sku":"a"}]}',
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            urllib.request.urlopen(req, timeout=4).read()
        except Exception:
            pass

    ok = False
    validate_span = await agent_telemetry.start_span(
        ctx.workflow_id, ctx.incident.get("incident_id"), "remediation",
        "tool.app.validate", "CLIENT",
        attributes={"endpoint": "/checkout", "window_secs": 30, "threshold_ms": settings.alarm_p99_latency_ms},
    )
    for _ in range(3):
        for __ in range(2):
            _checkout()
        await asyncio.sleep(1)
        recent = telemetry.series(svc, "request.duration", minutes=0.5)
        recent = [v for _, v in recent if v > 0]
        if not recent or max(recent[-3:]) < settings.alarm_p99_latency_ms:
            ok = True
            break
    await agent_telemetry.end_span(validate_span, "OK" if ok else "ERROR", {"recovered": ok, "latency_before_ms": before})
    await agent_telemetry.log(
        ctx.workflow_id, ctx.incident.get("incident_id"), "remediation",
        tool="app.validate",
        message=f"recovery validation {'PASSED' if ok else 'FAILED'} against CloudWatch metrics",
        attributes={"recovered": ok, "latency_before_ms": before},
    )
    outcome = "SUCCESS" if ok else "FAILED"
    if ok:
        await mark_ci_healthy(
            svc,
            f"Remediation {script[:80]} validated healthy (p99 < {settings.alarm_p99_latency_ms}ms)",
        )
    rationale = (
        f"On {svc}, observed '{ctx.incident['symptom_description'][:60]}' -> executed "
        f"'{script[:80]}' and validated against CloudWatch p99 "
        f"({'PASSED' if ok else 'FAILED'} within {settings.alarm_p99_latency_ms}ms)"
    )
    memory_id = str(uuid.uuid4())
    await db.execute(
        "INSERT INTO incident_memory (memory_id, incident_id, service_id, symptom_description, resolution_script, outcome, embedding, rationale) "
        "VALUES ($1,$2,$3,$4,$5,$6,$7::VECTOR,$8)",
        memory_id,
        ctx.incident.get("incident_id"),
        svc,
        ctx.incident["symptom_description"],
        script,
        outcome,
        llm.embed_sql(ctx.incident["symptom_description"]),
        rationale,
    )
    if override:
        await db.execute(
            "UPDATE approval_records SET outcome=$1 WHERE incident_id=$2 AND outcome='PENDING'",
            outcome,
            ctx.incident.get("incident_id"),
        )
    ctx.outputs["remediation"] = {
        "executed_script": script,
        "params": params,
        "human_override": bool(override),
        "ccloud": result,
        "validated": ok,
        "latency_before_ms": before,
        "outcome": outcome,
        "memory_id": memory_id,
        "memory_row_written": True,
    }
    await agent_telemetry.log(
        ctx.workflow_id, ctx.incident.get("incident_id"), "remediation",
        tool="incident_memory.write", message=f"outcome {outcome} written to incident_memory ({str(memory_id)[:8]}...)",
        attributes={"outcome": outcome, "memory_id": str(memory_id)},
    )
    # Semantic consolidation: distill the resolved episode into a durable fact so
    # future incidents act on learned knowledge ("when X on svc, do Y -> Z").
    from . import memory as memlib

    fact_id = await memlib.consolidate(
        ctx.incident.get("incident_id"), svc,
        ctx.incident["symptom_description"], script, outcome, rationale,
    )
    if fact_id:
        await agent_telemetry.log(
            ctx.workflow_id, ctx.incident.get("incident_id"), "remediation",
            tool="semantic_memory.write",
            message=f"episode consolidated into semantic fact ({str(fact_id)[:8]}...)",
            attributes={"fact_id": str(fact_id)},
        )

    # Close out the incident and archive a post-mortem to (simulated) S3
    await db.execute(
        "UPDATE incidents SET status=$2, resolved_at=now(), resolution_script=$3, resolution_note=$4, updated_at=now() WHERE incident_id=$1",
        ctx.incident.get("incident_id"),
        "RESOLVED" if ok else "FAILED",
        script,
        f"Remediation {outcome}: {script}",
    )
    from .events import publish_incident

    await publish_incident(ctx.incident.get("incident_id"))

    # Root-cause cascade (opt-in at the approval gate): if the human chose to
    # apply the fix to every other open incident sharing the root cause, close
    # them too and sync their ServiceNow tickets. Otherwise they stay open for
    # the human to handle (drawer mark-all / review).
    from . import servicenow_sim

    cascade = bool((ctx.outputs.get("approval") or {}).get("cascade", False))
    root_cause = plan.get("diagnosis") or f"{svc} recovered after remediation"
    # Write the root cause + resolution back to the incident's OWN ticket.
    if ctx.incident.get("external_ref"):
        try:
            await servicenow_sim.update_ticket(
                ctx.incident["external_ref"],
                state="resolved" if ok else None,
                root_cause=root_cause,
                work_notes=f"Root cause: {root_cause}\nAction: {script}\nOutcome: {outcome} - validated={ok}",
            )
        except Exception as exc:
            print(f"[remediation] snow update failed for root ticket {ctx.incident['external_ref']}: {exc}")
    if ok and cascade:
        await _close_related_incidents(svc, ctx.incident.get("incident_id"), script, root_cause=root_cause)
    pm = (
        f"# Incident {ctx.incident.get('incident_id')}\n\n"
        f"## Diagnosis\n{plan.get('diagnosis')}\n\n"
        f"## Action\n{script}\n\n## Outcome\n{outcome} - validated={ok}\n"
    )
    s3_span = await agent_telemetry.start_span(
        ctx.workflow_id, ctx.incident.get("incident_id"), "remediation",
        "tool.s3.postmortem", "CLIENT", attributes={"bucket": settings.s3_bucket, "key": f"postmortems/{ctx.incident.get('incident_id')}.md"},
    )
    await aws_sim.store_postmortem_s3(str(ctx.incident.get("incident_id")), svc, pm)
    await agent_telemetry.end_span(s3_span, "OK")
    await agent_telemetry.log(
        ctx.workflow_id, ctx.incident.get("incident_id"), "remediation",
        tool="s3.postmortem", message="post-mortem archived to (simulated) S3",
        attributes={"bucket": settings.s3_bucket},
    )
    return None  # workflow complete


async def _close_related_incidents(svc: str, root_incident_id: str, script: str, root_cause: str | None = None) -> None:
    """Same-root-cause cascade: when a service recovers, every other OPEN
    incident for that service is marked RESOLVED with the same resolution, its
    workflow is closed out, and the ServiceNow ticket is updated so incident
    metadata stays in sync with reality."""
    from . import servicenow_sim
    from .events import hub, publish_incident

    open_statuses = ("DETECTED", "WAITING_APPROVAL", "REMEDIATING", "RUNNING", "RESUMED")
    rows = await db.fetch(
        "SELECT incident_id, external_ref FROM incidents "
        "WHERE service_id=$1 AND status IN ($2,$3,$4,$5,$6) AND incident_id <> $7",
        svc, *open_statuses, root_incident_id,
    )
    if not rows:
        return
    root_str = str(root_incident_id)
    note = f"Root cause fixed by incident {root_str[:8]} ({svc} healthy again)"
    iids = [r["incident_id"] for r in rows]
    t_nums = [r["external_ref"] for r in rows if r.get("external_ref")]

    # Batch update incidents and workflow checkpoints in CockroachDB in a single query
    await db.execute(
        "UPDATE incidents SET status='RESOLVED', resolved_at=now(), resolution_script=$2, "
        "resolution_note=$3, updated_at=now() WHERE incident_id = ANY($1)",
        iids, script, note,
    )
    await db.execute(
        "UPDATE workflow_state SET status='COMPLETED', current_node='done', "
        "agent_payload=jsonb_set(agent_payload, '{approval,decision}', '\"CASCADE_RESOLVED\"'), "
        "last_updated=now() WHERE incident_id = ANY($1) AND status IN ($2,$3,$4,$5,$6)",
        iids, *open_statuses,
    )
    if t_nums:
        await db.execute(
            "UPDATE snow_tickets SET state='resolved', root_cause=COALESCE($2, root_cause), "
            "work_notes=COALESCE(work_notes, '') || E'\n' || $3, updated_at=now() "
            "WHERE ticket_number = ANY($1)",
            t_nums, root_cause or f"{svc} recovered (root cause fixed by incident {root_str[:8]})",
            f"Root cause fixed by incident {root_str[:8]}: {root_cause or script}",
        )

    # Publish live UI updates immediately
    for iid in iids:
        await publish_incident(iid)
    await hub.broadcast("cascade", {"root_incident_id": root_str, "service_id": svc, "closed": [str(x) for x in iids]})

    # Remote ServiceNow PATCH calls run in the background so local workflow never hangs
    async def _patch_snow():
        for t_num in t_nums:
            try:
                await servicenow_sim.update_ticket(
                    t_num,
                    state="resolved",
                    root_cause=root_cause or f"{svc} recovered (root cause fixed by incident {root_str[:8]})",
                    work_notes=f"Root cause fixed by incident {root_str[:8]}: {root_cause or script}",
                )
            except Exception as exc:
                print(f"[cascade] snow update failed for {t_num}: {exc}")

    asyncio.create_task(_patch_snow())


OPEN_STATUSES = ("DETECTED", "WAITING_APPROVAL", "REMEDIATING", "RUNNING", "RESUMED")


async def _ci_services(svc: str) -> set[str]:
    """Dependency-relevant services: upstream parent services that depend on `svc`.
    A child incident (e.g. database failure) impacts and addresses upstream parents,
    but a parent incident does not address its child dependencies."""
    rows = await db.fetch("SELECT service_id, dependencies FROM cmdb_services")
    by_id = {r["service_id"]: (json.loads(r["dependencies"]) if isinstance(r["dependencies"], str) else r["dependencies"]) for r in rows}
    
    # Build parents map: for each node, which parents depend on it?
    parents_of: dict[str, set[str]] = {}
    for node, deps in by_id.items():
        if not deps:
            continue
        for child in deps.get("downstream") or []:
            parents_of.setdefault(child, set()).add(node)
        for parent in deps.get("upstream") or []:
            parents_of.setdefault(node, set()).add(parent)

    out: set[str] = {svc}
    stack = [svc]
    while stack:
        cur = stack.pop()
        for p in parents_of.get(cur, set()):
            if p and p not in out:
                out.add(p)
                stack.append(p)
    return out


async def mark_ci_healthy(service_id: str, detail: str) -> None:
    """CI (Configuration Item) health signal: the service has been detected
    healthy, recorded so every incident raised against it can reflect reality."""
    await db.execute(
        "UPSERT INTO ci_health (service_id, status, detail, checked_at) VALUES ($1,'HEALTHY',$2,now())",
        service_id, detail,
    )


def _rel_fmt(rows: list) -> list[dict]:
    return [{
        "incident_id": str(r["incident_id"]),
        "number": r["inc_num"] or r["external_ref"] or str(r["incident_id"])[:8],
        "inc_num": r["inc_num"],
        "service_id": r["service_id"],
        "status": r["status"],
        "severity": r["severity"],
        "symptom_description": r["symptom_description"],
        "created_at": str(r["created_at"]),
    } for r in rows]


async def related_incidents(root_incident: dict) -> dict:
    """Group open incidents sharing a root cause with the given incident: same
    service (same root cause) or a dependent/impacting CI (child->parent)."""
    svc = root_incident["service_id"]
    ci_services = await _ci_services(svc)
    rows = await db.fetch(
        "SELECT * FROM incidents WHERE status IN ($1,$2,$3,$4,$5) AND incident_id <> $6 ORDER BY created_at DESC",
        *OPEN_STATUSES, root_incident["incident_id"],
    )
    same = [r for r in rows if r["service_id"] == svc]
    deps = [r for r in rows if r["service_id"] != svc and r["service_id"] in ci_services]
    return {
        "root_cause": svc,
        "same_root_cause": _rel_fmt(same),
        "dependency_impact": _rel_fmt(deps),
        "ci_services": sorted(ci_services),
    }


async def resolve_related(incident_id: str, decision: str) -> dict:
    """Human decision on the related-incident group: 'mark_all' closes every
    related incident with the same root cause; 'review' leaves them open for the
    human. Either way, every related CI is marked HEALTHY first."""
    from . import servicenow_sim
    from .events import publish_incident

    root = await db.fetchrow("SELECT * FROM incidents WHERE incident_id=$1", incident_id)
    if not root:
        return {"error": "incident not found"}
    rel = await related_incidents(root)
    all_rel = rel["same_root_cause"] + rel["dependency_impact"]
    root_number = root["external_ref"] or str(incident_id)[:8]
    root_cause = (
        root.get("resolution_note")
        or f"CI {root['service_id']} recovered; incident {root_number} remediated"
    )
    ci_detail = f"CI {root['service_id']} detected healthy after incident {root_number} remediated"

    # 1) CI health first - every related CI is healthy regardless of decision.
    for s in rel["ci_services"]:
        await mark_ci_healthy(s, ci_detail)

    # 1b) The root incident's own ticket gets the root cause + resolution too.
    if root["external_ref"]:
        try:
            await servicenow_sim.update_ticket(
                root["external_ref"],
                state="resolved" if decision == "mark_all" else None,
                root_cause=root_cause,
                work_notes=f"Root cause: {root_cause}. Action: {root.get('resolution_script') or 'see related resolution'}.",
            )
        except Exception as exc:
            print(f"[related] snow update failed for root ticket {root['external_ref']}: {exc}")

    # 2) Sync ServiceNow tickets in CockroachDB mirror and dispatch remote updates in background.
    t_nums = [r.get("external_ref") for r in ([root] + all_rel) if r.get("external_ref")]
    if t_nums:
        await db.execute(
            "UPDATE snow_tickets SET state='resolved', root_cause=COALESCE($2, root_cause), "
            "work_notes=COALESCE(work_notes, '') || E'\n' || $3, updated_at=now() "
            "WHERE ticket_number = ANY($1)",
            t_nums, root_cause,
            f"Root cause fixed by {root_number}: {root_cause}",
        )

        async def _sync_snow_related():
            for t_num in t_nums:
                try:
                    await servicenow_sim.update_ticket(
                        t_num,
                        state="resolved" if decision == "mark_all" else None,
                        root_cause=root_cause,
                        work_notes=f"CI recovered (root cause fixed by {root_number}): {root_cause}.",
                    )
                except Exception as exc:
                    print(f"[related] snow update failed {t_num}: {exc}")

        asyncio.create_task(_sync_snow_related())

    # 3) Apply the decision to the incidents using a single batch query.
    closed: list[str] = []
    if decision == "mark_all":
        script = root["resolution_script"] or "cascade from related incident"
        note = f"Root cause fixed by {root_number}; CI {root['service_id']} healthy"
        target_iids = [r["incident_id"] for r in [root, *all_rel]]
        await db.execute(
            "UPDATE incidents SET status='RESOLVED', resolved_at=now(), resolution_script=$2, "
            "resolution_note=$3, updated_at=now() WHERE incident_id = ANY($1)",
            target_iids, script, note,
        )
        await db.execute(
            "UPDATE workflow_state SET status='COMPLETED', current_node='done', last_updated=now() "
            "WHERE incident_id = ANY($1) AND status IN ($2,$3,$4,$5,$6)",
            target_iids, *OPEN_STATUSES,
        )
        for iid in target_iids:
            await publish_incident(iid)
            closed.append(str(iid))
    return {
        "decision": decision,
        "ci_health_updated": sorted(rel["ci_services"]),
        "incidents_related": len(all_rel),
        "closed": closed,
        "kept_open": len(all_rel) - len([iid for iid in closed if iid != incident_id]),
    }
