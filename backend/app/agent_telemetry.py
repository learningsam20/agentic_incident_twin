"""Agent observability: emit OTel-shaped spans + logs for every workflow node
and tool execution, persisted to CockroachDB so each run is reviewable in the
context of a specific agent (workflow) and tool call.

Correlation model:
  trace_id   = the workflow UUID (32-hex OTel-style trace id)
  root span  = span_id == workflow_id, parent = NULL   (the workflow run)
  node spans = children of the root: context, memory, diagnosis, approval, remediation
  tool spans = children of the current node span: llm.invoke, memory.vector_search,
               ccloud.remediate, app.fault_clear, app.validate, s3.postmortem
"""
import json
import time
import uuid

from . import db

_node_span: dict[str, str] = {}   # workflow_id -> active node span id
_started: dict[str, float] = {}   # span_id -> monotonic start (for duration)


async def ensure_root(workflow_id: str, incident_id: str) -> None:
    """Idempotent: creates the workflow ROOT span once (survives restarts)."""
    workflow_id, incident_id = str(workflow_id), str(incident_id)
    row = await db.fetchrow("SELECT 1 AS x FROM agent_spans WHERE span_id=$1", workflow_id)
    if row:
        return
    await db.execute(
        "INSERT INTO agent_spans (span_id, trace_id, workflow_id, incident_id, parent_span_id, node, name, kind, status, attributes) "
        "VALUES ($1,$2,$3,$4,NULL,'workflow','workflow.run','ROOT','RUNNING','{}'::JSONB)",
        workflow_id,
        _trace_id(workflow_id),
        workflow_id,
        incident_id,
    )
    _started[workflow_id] = time.monotonic()


async def start_span(
    workflow_id: str,
    incident_id: str,
    node: str,
    name: str,
    kind: str = "INTERNAL",
    parent_span_id: str | None = None,
    attributes: dict | None = None,
) -> str:
    workflow_id, incident_id = str(workflow_id), str(incident_id)
    span_id = uuid.uuid4().hex
    parent = parent_span_id or workflow_id  # node/root spans hang off the workflow root
    if kind == "CLIENT":
        parent = _node_span.get(workflow_id) or parent  # tool spans hang off the current node
    await db.execute(
        "INSERT INTO agent_spans (span_id, trace_id, workflow_id, incident_id, parent_span_id, node, name, kind, status, attributes) "
        "VALUES ($1,$2,$3,$4,$5,$6,$7,$8,'RUNNING',$9::JSONB)",
        span_id,
        _trace_id(workflow_id),
        workflow_id,
        incident_id,
        parent,
        node,
        name,
        kind,
        _json(attributes or {}),
    )
    _started[span_id] = time.monotonic()
    return span_id


async def end_span(span_id: str, status: str = "OK", attributes: dict | None = None) -> None:
    span_id = str(span_id)
    duration_ms = round((time.monotonic() - _started.pop(span_id, time.monotonic())) * 1000, 2)
    await db.execute(
        "UPDATE agent_spans SET status=$2, duration_ms=$3, attributes=$4::JSONB, ended_at=now() WHERE span_id=$1",
        span_id,
        status,
        duration_ms,
        _json(attributes or {}),
    )


async def log(
    workflow_id: str,
    incident_id: str,
    node: str,
    tool: str | None = None,
    level: str = "INFO",
    message: str = "",
    attributes: dict | None = None,
) -> None:
    workflow_id, incident_id = str(workflow_id), str(incident_id)
    await db.execute(
        "INSERT INTO agent_logs (trace_id, workflow_id, incident_id, node, tool, level, message, attributes) "
        "VALUES ($1,$2,$3,$4,$5,$6,$7,$8::JSONB)",
        _trace_id(workflow_id),
        workflow_id,
        incident_id,
        node,
        tool,
        level,
        message,
        _json(attributes or {}),
    )


def set_node_span(workflow_id: str, span_id: str) -> None:
    _node_span[workflow_id] = span_id


def _trace_id(workflow_id: str) -> str:
    return workflow_id.replace("-", "")


def _json(obj) -> str:
    return json.dumps(obj, default=str)
