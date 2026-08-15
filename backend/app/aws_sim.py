"""AWS integration: EventBridge (incident triggers) and S3 (post-mortem
artifact storage). With SIMULATE=true these are local stand-ins; with
SIMULATE=false the real AWS services are used via boto3."""
import asyncio
import json
import os
from datetime import datetime

from . import db
from .aws_client import boto3_client
from .config import settings
from .events import hub

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "s3")
os.makedirs(DATA_DIR, exist_ok=True)


async def emit_incident_event(
    service_id: str,
    reason: str,
    alarms: list[dict] | None = None,
    source: str = "aws.cloudwatch",
    detail: dict | None = None,
) -> dict:
    """Fire an EventBridge rule (CloudWatch alarm state change, or a ServiceNow
    ticket pushed through a webhook/rule). Simulated locally, or a real
    events.put_events call when SIMULATE=false."""
    detail_type = "CloudWatch Alarm State Change" if source == "aws.cloudwatch" else "ServiceNow Incident"
    event_detail = detail or {
        "alarmName": alarms[0]["alarm_name"] if alarms else "manual-trigger",
        "state": {"value": "ALARM", "reason": reason},
    }
    event = {
        "source": source,
        "detail-type": detail_type,
        "detail": event_detail,
        "service_id": service_id,
    }
    if not settings.simulate:
        client = boto3_client("events")
        resp = client.put_events(
            Entries=[
                {
                    "Source": source,
                    "DetailType": detail_type,
                    "Detail": json.dumps(event_detail),
                }
            ]
        )
        entry = (resp.get("Entries") or [{}])[0]
        event["event_id"] = entry.get("EventId")
        event["real_aws"] = True
    await hub.broadcast("eventbridge", {"event": event, "source": source})
    return event


async def store_postmortem_s3(incident_id: str, service_id: str, content: str) -> str:
    """Upload a post-mortem to S3. Simulated locally (backend/data/s3) or a
    real s3.put_object when SIMULATE=false."""
    key = f"postmortems/{incident_id}.md"
    path = os.path.join(DATA_DIR, f"{incident_id}.md")
    with open(path, "w") as fh:
        fh.write(f"# Post-Mortem {incident_id}\n\nservice: {service_id}\n\n{content}")
    url = f"s3://{settings.s3_bucket}/{key}"
    if not settings.simulate:
        client = boto3_client("s3")
        try:
            client.put_object(Bucket=settings.s3_bucket, Key=key, Body=content)
        except Exception as exc:
            if "NoSuchBucket" in str(exc):
                client.create_bucket(Bucket=settings.s3_bucket)
                client.put_object(Bucket=settings.s3_bucket, Key=key, Body=content)
            else:
                raise
        url = f"s3://{settings.s3_bucket}/{key}"
    await hub.broadcast("s3", {"bucket": settings.s3_bucket, "key": key, "path": path})
    return url


async def ccloud_remediate(cluster_id: str, target_cpu: int, mode: str) -> dict:
    """Execute remediation. Dispatch by mode:
      simulate - local stand-in with simulated latency (default)
      cloud    - CockroachDB Cloud REST API: PATCH /api/v1/clusters/{id}
      sql      - programmatic SQL against this CockroachDB (self-hosted/demo)
      cli      - shell out to the ccloud CLI binary
    SIMULATE is the master switch: when true, external modes (cloud/cli) are
    downgraded to simulate; when false, a leftover 'simulate' becomes 'cloud'
    (programmatic REST - the recommended real path)."""
    mode = mode or "simulate"
    if not settings.simulate and mode == "simulate":
        mode = "cloud"

    result = {
        "cluster_id": cluster_id,
        "target_vcpu": target_cpu,
        "mode": mode,
        "status": "EXECUTED",
        "output": f"Scaled cluster {cluster_id} to {target_cpu} vCPU",
    }
    if mode == "simulate":
        await asyncio.sleep(settings.sim_remediation_latency_ms / 1000.0)
    elif mode == "cloud":
        result = await _remediate_cloud_api(cluster_id, target_cpu, result)
    elif mode == "sql":
        result = await _remediate_sql(cluster_id, target_cpu, result)
    elif mode == "cli":
        result = await _remediate_cli(cluster_id, target_cpu, result)
    await hub.broadcast("remediation", {"ccloud": result})
    return result


async def _remediate_cloud_api(cluster_id: str, target_cpu: int, result: dict) -> dict:
    """Programmatic vertical scale via the CockroachDB Cloud REST API."""
    import httpx

    if not settings.cockroach_api_key:
        result.update(status="FAILED", output=(
            "CCLOUD_MODE=cloud requires COCKROACH_API_KEY (CockroachDB Cloud "
            "service-account secret with CLUSTER_ADMIN or CLUSTER_OPERATOR_WRITER)."))
        return result
    if cluster_id.startswith("demo-"):
        result.update(status="FAILED", output=(
            f"CCLOUD_MODE=cloud requires a real CockroachDB Cloud cluster ID; got demo placeholder '{cluster_id}'."))
        return result
    url = f"{settings.cockroach_cloud_url.rstrip('/')}/api/v1/clusters/{cluster_id}"
    body: dict = {"dedicated": {"hardware": {"machine_spec": {"num_virtual_cpus": target_cpu}}}}
    if settings.cockroach_region_nodes.strip():
        try:
            body["dedicated"]["region_nodes"] = json.loads(settings.cockroach_region_nodes)
        except json.JSONDecodeError as exc:
            result.update(status="FAILED", output=f"COCKROACH_REGION_NODES is not valid JSON: {exc}")
            return result
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.patch(
                url,
                json=body,
                headers={"Authorization": f"Bearer {settings.cockroach_api_key}",
                         "Content-Type": "application/json"},
            )
        if resp.status_code in (200, 202):
            result["output"] = (
                f"CockroachDB Cloud API PATCH {cluster_id} -> {target_cpu} vCPU "
                f"(status {resp.status_code})")
        else:
            result.update(status="FAILED", output=f"CockroachDB Cloud API {resp.status_code}: {resp.text[:400]}")
    except Exception as exc:
        result.update(status="FAILED", output=f"CockroachDB Cloud API error: {exc}")
    return result


async def _remediate_sql(cluster_id: str, target_cpu: int, result: dict) -> dict:
    """Safe demo remediation: update a live application-state row in
    CockroachDB and persist the action in the in-DB remediation_log audit trail.
    This keeps the real cluster untouched while still proving the database is
    reachable programmatically and every remediation is recorded."""
    try:
        version = await db.fetchval("SELECT version()")
        await db.execute(
            "UPSERT INTO app_state (key, value, updated_at) VALUES ($1, $2, now())",
            "checkout_api_mode", "healthy",
        )
        await db.execute(
            "INSERT INTO remediation_log (cluster_id, action, target_vcpu, status, detail) "
            "VALUES ($1, 'update_app_state', $2, 'APPLIED', $3)",
            cluster_id, target_cpu, f"app_state.checkout_api_mode=healthy; cockroach_version={version}",
        )
        result["output"] = (
            f"SQL remediation applied to {cluster_id}: updated app_state.checkout_api_mode='healthy' "
            f"(recorded in remediation_log; version={version})")
    except Exception as exc:
        result.update(status="FAILED", output=f"SQL remediation failed: {exc}")
    return result


async def _remediate_cli(cluster_id: str, target_cpu: int, result: dict) -> dict:
    """Vertical scale via the CockroachDB Cloud `ccloud` CLI (agent-ready,
    every command emits structured JSON with `-o json`). The CLI addresses
    clusters by NAME (settings.cockroach_cluster_name), so we resolve the UUID
    to a name via `ccloud cluster list -o json` when needed.

    Requires `ccloud auth login` to have been completed once (stores a token);
    the agent invokes the binary exactly as an operator would, capturing the
    JSON response for the audit trail instead of screen-scraping."""
    import json as _json
    import shutil
    import subprocess

    bin_path = shutil.which(settings.ccloud_bin)
    if not bin_path:
        result.update(status="FAILED", output=(
            f"CCLOUD_MODE=cli requires the ccloud CLI binary ('{settings.ccloud_bin}' "
            f"not found on PATH). Install with: brew install cockroachdb/tap/ccloud"))
        return result

    name = settings.cockroach_cluster_name or cluster_id
    plan = None
    # ccloud takes the cluster NAME, not the UUID - resolve it via list -o json.
    # The output is a bare JSON array of cluster objects.
    if name == cluster_id and not name.startswith("demo-"):
        try:
            out = subprocess.check_output(
                [bin_path, "cluster", "list", "-o", "json"],
                stderr=subprocess.STDOUT, text=True, timeout=60,
            )
            clusters = _json.loads(out)
            if isinstance(clusters, dict):
                clusters = clusters.get("clusters") or []
            for cl in clusters:
                if cl.get("id") == cluster_id:
                    name = cl.get("name") or name
                    plan = (cl.get("plan") or "").upper()
                    break
        except Exception as exc:
            result.update(status="FAILED", output=f"ccloud cluster list failed: {exc}")
            return result
    if not plan:
        # Best-effort plan detection when the name came from config; serverless
        # (BASIC/STANDARD) clusters scale with --provisioned-vcpus, dedicated
        # with --vcpus.
        try:
            out = subprocess.check_output(
                [bin_path, "cluster", "list", "-o", "json"],
                stderr=subprocess.STDOUT, text=True, timeout=60,
            )
            clusters = _json.loads(out)
            if isinstance(clusters, dict):
                clusters = clusters.get("clusters") or []
            for cl in clusters:
                if cl.get("name") == name:
                    plan = (cl.get("plan") or "").upper()
                    break
        except Exception:
            plan = None

    if plan in ("BASIC", "STANDARD", "SERVERLESS"):
        flag = "--provisioned-vcpus"
    else:
        flag = "--vcpus"
    cmd = [bin_path, "cluster", "update", name, flag, str(target_cpu), "-o", "json"]
    result["command"] = " ".join(cmd)

    # Dry-run preview for demo/serverless clusters: executing a scale command on
    # a non-paid plan is not allowed, and we want to show the exact operator
    # command while making the requirement explicit to the user.
    if plan in ("BASIC", "STANDARD", "SERVERLESS") or name.startswith("demo-"):
        result.update(status="DRY_RUN", output=(
            f"CLI preview only: '{result['command']}' requires a paid CockroachDB Cloud account "
            f"or dedicated cluster plan; this demo cluster is on a serverless/basic plan and cannot "
            f"execute the live resize command."
        ))
        return result

    try:
        out = subprocess.check_output(cmd, stderr=subprocess.STDOUT, text=True, timeout=60)
        try:
            parsed = _json.loads(out.strip().splitlines()[-1])
        except Exception:
            parsed = {"raw": out.strip()[:400]}
        result["output"] = (
            f"ccloud cluster update {name} -> {target_cpu} vCPU "
            f"({flag}: {_json.dumps(parsed)[:300]})")
    except subprocess.CalledProcessError as exc:
        result.update(status="FAILED", output=f"ccloud CLI {exc.returncode}: {exc.output[:400]}")
    except Exception as exc:
        result.update(status="FAILED", output=f"ccloud CLI error: {exc}")
    return result


async def list_recent_workflows(limit: int = 20) -> list[dict]:
    rows = await db.fetch(
        "SELECT workflow_id, incident_id, current_node, status, agent_payload, last_updated "
        "FROM workflow_state ORDER BY last_updated DESC LIMIT $1",
        limit,
    )
    out = []
    for r in rows:
        payload = r["agent_payload"]
        out.append({
            "workflow_id": str(r["workflow_id"]),
            "incident_id": str(r["incident_id"]) if r["incident_id"] else None,
            "current_node": r["current_node"],
            "status": r["status"],
            "agent_payload": json.loads(payload) if isinstance(payload, str) else payload,
            "last_updated": str(r["last_updated"]),
        })
    return out
