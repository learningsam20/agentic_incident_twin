"""Durable LangGraph-style workflow engine.

Every node execution is checkpointed to the CockroachDB workflow_state table
(agent_payload + current_node). If the process dies at any point, a fresh
container reads workflow_state and resumes from exactly where it stopped -
the core "agentic memory is durable" property of IncidentTwin.
"""
import asyncio
import json
import uuid
from typing import Any, Awaitable, Callable

from . import agent_telemetry, db, llm
from .config import settings
from .events import hub, publish_incident

CHECKPOINT_STATUS = ("RUNNING", "WAITING_APPROVAL", "RESUMED")


class WaitForApproval(Exception):
    pass


NodeHandler = Callable[["AgentContext"], Awaitable[str | None]]


class AgentContext:
    """State passed between nodes; outputs accumulate into ctx.outputs which is
    persisted as agent_payload after every node."""

    def __init__(self, incident: dict, workflow_id: str, outputs: dict | None = None):
        self.incident = incident
        self.workflow_id = workflow_id
        self.outputs: dict[str, Any] = outputs or {}
        self.approval: dict | None = None


class WorkflowEngine:
    def __init__(self) -> None:
        self._nodes: dict[str, NodeHandler] = {}

    def register(self, name: str):
        def deco(fn: NodeHandler):
            self._nodes[name] = fn
            return fn

        return deco

    def node_names(self) -> list[str]:
        return list(self._nodes.keys())

    # ---- persistence (the resiliency feature) ------------------------------
    async def _checkpoint(self, workflow_id: str, node: str, status: str, outputs: dict) -> None:
        await db.execute(
            "UPDATE workflow_state SET current_node=$1, status=$2, agent_payload=$3, last_updated=now() "
            "WHERE workflow_id=$4",
            node,
            status,
            _json_dumps(outputs),
            workflow_id,
        )

    async def create_workflow(self, incident_id: str, start_node: str) -> str:
        wf_id = str(uuid.uuid4())
        await db.execute(
            "INSERT INTO workflow_state (workflow_id, incident_id, current_node, status, agent_payload) "
            "VALUES ($1,$2,$3,'RUNNING','{}'::JSONB)",
            wf_id,
            incident_id,
            start_node,
        )
        return wf_id

    # ---- execution ----------------------------------------------------------
    async def run(self, workflow_id: str, start_node: str, incident: dict, initial_outputs: dict | None = None) -> None:
        """Execute the workflow from start_node, checkpointing after each node.
        Pauses when the approval node raises WaitForApproval. initial_outputs
        restores the durable checkpoint so resumed runs keep prior node state.
        Every node execution is emitted as a span into agent telemetry."""
        incident_id = incident.get("incident_id")
        await agent_telemetry.ensure_root(workflow_id, incident_id)
        ctx = AgentContext(incident, workflow_id, outputs=initial_outputs or {})
        node = start_node
        while node is not None:
            handler = self._nodes.get(node)
            if not handler:
                await agent_telemetry.log(workflow_id, incident_id, node, level="ERROR", message=f"no handler registered for node {node}")
                await self._checkpoint(workflow_id, node, "FAILED", ctx.outputs)
                return
            span_id = await agent_telemetry.start_span(workflow_id, incident_id, node, f"node.{node}", "INTERNAL")
            agent_telemetry.set_node_span(workflow_id, span_id)
            try:
                await hub.broadcast("workflow", {"workflow_id": workflow_id, "node": node, "status": "running"})
                next_node = await handler(ctx)
            except WaitForApproval:
                await agent_telemetry.end_span(span_id, "WAITING_APPROVAL")
                await agent_telemetry.log(workflow_id, incident_id, node, level="WARN", message="human approval required - workflow paused")
                await self._checkpoint(workflow_id, "approval", "WAITING_APPROVAL", ctx.outputs)
                await db.execute(
                    "UPDATE incidents SET status='WAITING_APPROVAL' WHERE incident_id=$1",
                    incident_id,
                )
                await publish_incident(incident_id)
                await hub.broadcast("approval_request", {
                    "workflow_id": workflow_id,
                    "incident_id": incident_id,
                    "approval": ctx.approval,
                    "node_trace": list(ctx.outputs.keys()),
                })
                return
            except Exception as exc:
                ctx.outputs["error"] = str(exc)
                await agent_telemetry.end_span(span_id, "ERROR", {"error": str(exc)})
                await agent_telemetry.log(workflow_id, incident_id, node, level="ERROR", message=f"node failed: {exc}")
                await self._checkpoint(workflow_id, node, "FAILED", ctx.outputs)
                await db.execute("UPDATE incidents SET status='FAILED', resolution_note=$2 WHERE incident_id=$1", incident_id, f"Workflow failed at step '{node}': {exc}")
                await publish_incident(incident_id)
                await hub.broadcast("workflow", {"workflow_id": workflow_id, "node": node, "status": "failed", "error": str(exc)})
                raise
            await agent_telemetry.end_span(span_id, "OK")
            if next_node is None:
                await agent_telemetry.end_span(workflow_id, "OK", {"outcome": "COMPLETED"})
                await self._checkpoint(workflow_id, "done", "COMPLETED", ctx.outputs)
                await hub.broadcast("workflow", {"workflow_id": workflow_id, "node": node, "status": "completed", "outputs": ctx.outputs.get(node)})
            else:
                await self._checkpoint(workflow_id, next_node, "RUNNING", ctx.outputs)
                await hub.broadcast("workflow", {"workflow_id": workflow_id, "node": node, "status": "done", "outputs": ctx.outputs.get(node)})
            node = next_node

    async def approve(self, workflow_id: str, override_script: str | None = None, cascade: bool = False) -> None:
        """Human clicked APPROVE: continue from the remediation node. The human
        may override the proposed command; the override is stored in the durable
        checkpoint so the remediation node executes exactly what was approved.
        cascade=True also resolves other open incidents sharing the root cause."""
        row = await db.fetchrow(
            "SELECT incident_id, agent_payload FROM workflow_state WHERE workflow_id=$1", workflow_id
        )
        if not row:
            return
        incident = await db.fetchrow("SELECT * FROM incidents WHERE incident_id=$1", row["incident_id"])
        payload = json.loads(row["agent_payload"]) if isinstance(row["agent_payload"], str) else (row["agent_payload"] or {})
        approval = payload.get("approval", {})
        approval["human_approved"] = True
        approval["decision"] = "APPROVED"
        approval["cascade"] = bool(cascade)
        if override_script and override_script.strip():
            approval["human_override"] = override_script.strip()
            # Learning input: record the operator's chosen command so the agent
            # can propose it for future incidents once it has been repeated a
            # few times on similar symptoms with a high success rate.
            await db.execute(
                "INSERT INTO approval_records "
                "(record_id, workflow_id, incident_id, service_id, symptom_description, recommended_script, override_script, outcome, embedding) "
                "VALUES ($1,$2,$3,$4,$5,$6,$7,'PENDING',$8::VECTOR)",
                str(uuid.uuid4()),
                workflow_id,
                row["incident_id"],
                incident["service_id"],
                incident["symptom_description"],
                approval.get("recommended_script") or "",
                override_script.strip(),
                llm.embed_sql(f"{incident['service_id']} {incident['symptom_description'] or ''} {override_script.strip()}"),
            )
        payload["approval"] = approval
        await db.execute(
            "UPDATE workflow_state SET status='RESUMED', current_node='remediation', agent_payload=$2, last_updated=now() "
            "WHERE workflow_id=$1",
            workflow_id,
            _json_dumps(payload),
        )
        await db.execute(
            "UPDATE incidents SET status='REMEDIATING' WHERE incident_id=$1",
            row["incident_id"],
        )
        await publish_incident(row["incident_id"])
        await hub.broadcast("workflow", {"workflow_id": workflow_id, "node": "approval", "status": "approved"})
        # Run remediation in the background so the approve endpoint returns
        # immediately (the UI stays responsive while validation executes).
        asyncio.create_task(self.run(workflow_id, "remediation", incident, payload))

    async def reject(self, workflow_id: str) -> None:
        """Human clicked REJECT: record the outcome so memory learns from it."""
        row = await db.fetchrow(
            "SELECT incident_id, agent_payload FROM workflow_state WHERE workflow_id=$1", workflow_id
        )
        if not row:
            return
        payload = json.loads(row["agent_payload"]) if isinstance(row["agent_payload"], str) else (row["agent_payload"] or {})
        await db.execute(
            "UPDATE workflow_state SET status='REJECTED', agent_payload=$2, last_updated=now() WHERE workflow_id=$1",
            workflow_id,
            _json_dumps(payload),
        )
        await db.execute(
            "UPDATE incidents SET status='REJECTED' WHERE incident_id=$1",
            row["incident_id"],
        )
        await publish_incident(row["incident_id"])
        await hub.broadcast("workflow", {"workflow_id": workflow_id, "node": "approval", "status": "rejected"})

    async def resume_interrupted(self) -> None:
        """On worker restart: pick up every workflow that was mid-flight and
        resume it from its checkpointed node. WAITING_APPROVAL workflows are
        re-advertised to the frontend so the human gateway re-appears."""
        rows = await db.fetch(
            "SELECT * FROM workflow_state WHERE status IN ($1,$2,$3)",
            "RUNNING",
            "RESUMED",
            "WAITING_APPROVAL",
        )
        for row in rows:
            incident = await db.fetchrow("SELECT * FROM incidents WHERE incident_id=$1", row["incident_id"])
            if not incident:
                continue
            payload = json.loads(row["agent_payload"]) if isinstance(row["agent_payload"], str) else row["agent_payload"]
            if row["status"] == "WAITING_APPROVAL":
                await hub.broadcast("approval_request", {
                    "workflow_id": row["workflow_id"],
                    "incident_id": row["incident_id"],
                    "approval": (payload or {}).get("approval"),
                    "node_trace": list((payload or {}).keys()),
                })
                continue
            await hub.broadcast("workflow", {
                "workflow_id": row["workflow_id"],
                "node": row["current_node"],
                "status": "resumed_from_checkpoint",
            })
            # RESUMED rows were mid-remediation (approve() already ran); RUNNING
            # rows were mid-node. Both resume from their checkpointed node.
            asyncio.create_task(self.run(row["workflow_id"], row["current_node"], incident, payload))

    def get_node(self, name: str) -> NodeHandler | None:
        return self._nodes.get(name)


def _json_dumps(obj) -> str:
    return json.dumps(obj, default=str)
