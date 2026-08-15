"""ServiceNow integration: a CockroachDB ticket store (the UI Inbox mirror)
plus the two ingestion paths used in production:
  PUSH  ServiceNow webhook -> EventBridge rule -> IncidentTwin (creates the
        incident row in CockroachDB immediately).
  PULL  Incremental sync: fetch tickets with updated_at > last watermark, emit
        EventBridge events, ingest, then advance the watermark.
With SIMULATE=true tickets live only in CockroachDB; with SIMULATE=false the
real ServiceNow Table API (REST) is used and records are mirrored locally."""
import asyncio
import json
import logging
import time
import uuid

import httpx

from . import aws_sim, db
from .config import settings

log = logging.getLogger("servicenow")
WATERMARK_KEY = "snow_last_pulled_at"

_STATE_TO_SN = {"new": "1", "in_progress": "2", "resolved": "6", "closed": "7"}
_SN_TO_STATE = {"1": "new", "2": "in_progress", "3": "on_hold", "6": "resolved", "7": "closed"}
_SEV_TO_IMPACT = {"SEV1": "1", "SEV2": "2", "SEV3": "3"}
_IMPACT_TO_SEV = {"1": "SEV1", "2": "SEV2", "3": "SEV3"}


def _ticket_number() -> str:
    return f"INC{uuid.uuid4().hex[:8].upper()}"


def _looks_remote(sys_id: str) -> bool:
    """Real ServiceNow sys_ids are 32 lowercase hex chars with no dashes.
    Locally-generated mirror rows carry a dashed UUID, which the instance will
    never recognize, so only trust the local sys_id when it has SNOW's format."""
    return "-" not in sys_id and len(sys_id) == 32 and all(c in "0123456789abcdef" for c in sys_id)


async def _snow_lookup_sys_id(ticket_number: str) -> str | None:
    """Resolve the real ServiceNow sys_id for a ticket number via the Table API,
    so PATCHes never target a locally-generated placeholder sys_id."""
    params = {
        "sysparm_fields": "sys_id",
        "sysparm_query": f"number={ticket_number}",
        "sysparm_limit": "1",
    }
    try:
        recs = await _snow_request("GET", "/api/now/table/incident", params=params)
    except Exception:
        return None
    return recs[0].get("sys_id") if recs else None


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _snow_base_url() -> str:
    """Instance may be a bare host ('dev12345.service-now.com') or a full URL
    ('https://dev12345.service-now.com/'); normalize to a scheme://host root."""
    inst = settings.snow_instance.strip().rstrip("/")
    if inst and not inst.startswith("http://") and not inst.startswith("https://"):
        inst = f"{settings.snow_scheme}://{inst}"
    return inst


async def _snow_request(method: str, path: str, json_body: dict | None = None, params: dict | None = None) -> list[dict] | dict:
    """Call the ServiceNow Table API (REST). Fail loudly in real mode - never
    silently fall back to the local store."""
    if not (settings.snow_instance and settings.snow_user and settings.snow_password):
        raise RuntimeError(
            "SIMULATE=false but ServiceNow is not configured. "
            "Set SNOW_INSTANCE / SNOW_USER / SNOW_PASSWORD in .env, or keep SIMULATE=true."
        )
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.request(
            method,
            _snow_base_url() + path,
            auth=(settings.snow_user, settings.snow_password),
            json=json_body,
            params=params,
        )
        resp.raise_for_status()
        return resp.json()["result"]


def _is_hex_id(s: str) -> bool:
    return len(s) == 32 and all(c in "0123456789abcdefABCDEF" for c in s)


def _snow_str(v: object) -> str | None:
    """ServiceNow reference fields come back as {'display_value': ..., 'link': ..., 'value': ...}."""
    if isinstance(v, dict):
        dv = v.get("display_value")
        if dv and str(dv).strip():
            return str(dv).strip()
        val = v.get("value")
        if val and str(val).strip():
            return str(val).strip()
        return None
    if v is not None and str(v).strip():
        return str(v).strip()
    return None


async def _mirror_ticket(rec: dict, override_service_id: str | None = None) -> dict | None:
    """Upsert a ServiceNow record into the local CockroachDB mirror (Inbox).
    service_id falls back to checkout-api if not explicitly set or if raw hex sys_id."""
    svc_raw = override_service_id or _snow_str(rec.get("service_id")) or _snow_str(rec.get("cmdb_ci"))
    if not svc_raw or _is_hex_id(svc_raw):
        svc_name = override_service_id or "checkout-api"
    else:
        svc_name = svc_raw

    ticket = {
        "sys_id": _snow_str(rec.get("sys_id")) or str(uuid.uuid4()),
        "ticket_number": _snow_str(rec.get("number")) or _snow_str(rec.get("ticket_number")) or _ticket_number(),
        "service_id": str(svc_name),
        "short_description": _snow_str(rec.get("short_description")) or "ServiceNow incident",
        "description": _snow_str(rec.get("description")),
        "state": _SN_TO_STATE.get(str(_snow_str(rec.get("state")) or ""), "new"),
        "severity": _IMPACT_TO_SEV.get(str(_snow_str(rec.get("impact")) or "2"), "SEV2"),
        "priority": _snow_str(rec.get("priority")) or "P2",
        "assignment_group": _snow_str(rec.get("assignment_group")) or "sre-ops",
        "root_cause": _snow_str(rec.get("u_root_cause")) or _snow_str(rec.get("root_cause")),
        "pushed": False,
    }
    await db.execute(
        "INSERT INTO snow_tickets (sys_id, ticket_number, service_id, short_description, description, state, severity, priority, assignment_group, root_cause) "
        "VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10) "
        "ON CONFLICT (sys_id) DO UPDATE SET root_cause = COALESCE(excluded.root_cause, snow_tickets.root_cause)",
        ticket["sys_id"], ticket["ticket_number"], ticket["service_id"], ticket["short_description"],
        ticket["description"], ticket["state"], ticket["severity"], ticket["priority"], ticket["assignment_group"],
        ticket["root_cause"],
    )
    return ticket


async def create_ticket(
    service_id: str,
    short_description: str,
    description: str | None = None,
    severity: str = "SEV2",
    priority: str = "P2",
    state: str = "new",
    assignment_group: str = "sre-ops",
) -> dict:
    if settings.simulate:
        return await _create_ticket_local(service_id, short_description, description, severity, priority, state, assignment_group)
    rec = await _snow_request("POST", "/api/now/table/incident", json_body={
        "short_description": short_description,
        "description": description,
        "assignment_group": assignment_group,
        "cmdb_ci": service_id,
        "impact": _SEV_TO_IMPACT.get(severity, "2"),
        "urgency": _SEV_TO_IMPACT.get(severity, "2"),
        "state": _STATE_TO_SN.get(state, "1"),
    })
    ticket = await _mirror_ticket(rec, override_service_id=service_id)
    if ticket:
        ticket["pushed"] = False
    return ticket


async def _create_ticket_local(
    service_id: str,
    short_description: str,
    description: str | None,
    severity: str,
    priority: str,
    state: str,
    assignment_group: str,
) -> dict:
    number = _ticket_number()
    await db.execute(
        "INSERT INTO snow_tickets (ticket_number, service_id, short_description, description, state, severity, priority, assignment_group) "
        "VALUES ($1,$2,$3,$4,$5,$6,$7,$8)",
        number, service_id, short_description, description, state, severity, priority, assignment_group,
    )
    return {
        "ticket_number": number,
        "service_id": service_id,
        "short_description": short_description,
        "description": description,
        "state": state,
        "severity": severity,
        "priority": priority,
        "assignment_group": assignment_group,
        "updated_at": _now_iso(),
    }


async def get_ticket(ticket_number: str) -> dict | None:
    row = await db.fetchrow("SELECT * FROM snow_tickets WHERE ticket_number=$1", ticket_number)
    return _ticket_dict(row) if row else None


async def refresh_ticket(ticket_number: str) -> dict | None:
    """Pull the live record from the ServiceNow Table API and re-mirror it, so
    the UI detail view is in sync with ServiceNow (not just the local store)."""
    if settings.simulate:
        return await get_ticket(ticket_number)
    params = {
        "sysparm_fields": "sys_id,number,short_description,description,state,impact,urgency,assignment_group,work_notes,sys_updated_on,cmdb_ci",
        "sysparm_query": f"number={ticket_number}",
        "sysparm_display_value": "all",
        "sysparm_limit": "1",
    }
    recs = await _snow_request("GET", "/api/now/table/incident", params=params)
    if not recs:
        return await get_ticket(ticket_number)
    return await _mirror_ticket(recs[0])


async def list_tickets(limit: int = 100) -> list[dict]:
    rows = await db.fetch("SELECT * FROM snow_tickets ORDER BY updated_at DESC LIMIT $1", limit)
    return [_ticket_dict(r) for r in rows]


def _ticket_dict(r: dict) -> dict:
    return {
        "sys_id": str(r["sys_id"]),
        "ticket_number": r["ticket_number"],
        "service_id": r["service_id"],
        "short_description": r["short_description"],
        "description": r["description"],
        "state": r["state"],
        "severity": r["severity"],
        "priority": r["priority"],
        "assignment_group": r["assignment_group"],
        "pushed": r["pushed"],
        "work_notes": r["work_notes"],
        "root_cause": r["root_cause"],
        "created_at": str(r["created_at"]),
        "updated_at": str(r["updated_at"]),
    }


# ---- watermark (incremental pull cursor) -----------------------------------
async def get_watermark() -> str | None:
    row = await db.fetchrow("SELECT value FROM app_state WHERE key='snow_watermark'")
    return row["value"] if row else None


async def set_watermark(ts: str | None = None) -> str:
    ts = ts or _now_iso()
    await db.execute(
        "INSERT INTO app_state (key, value, updated_at) VALUES ('snow_watermark', $1, now()) "
        "ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value, updated_at=now()",
        ts,
    )
    return ts


async def list_new_tickets() -> list[dict]:
    """Incremental pull: tickets updated after the last watermark or pending in
    the local mirror that haven't been ingested yet."""
    unpushed_local = await db.fetch("SELECT * FROM snow_tickets WHERE pushed = false ORDER BY updated_at")
    local_dict = [_ticket_dict(r) for r in unpushed_local]
    remote_dict: list[dict] = []
    if not settings.simulate:
        try:
            watermark = await get_watermark()
            since = watermark or "1970-01-01T00:00:00Z"
            params = {
                "sysparm_query": f"sys_updated_on>{since}",
                "sysparm_fields": "sys_id,number,short_description,description,state,impact,urgency,assignment_group,sys_updated_on,cmdb_ci",
                "sysparm_display_value": "all",
                "sysparm_limit": "20",
            }
            recs = await _snow_request("GET", "/api/now/table/incident", params=params)
            if recs:
                mirrored_raw = await asyncio.gather(*[_mirror_ticket(rec) for rec in (recs or [])])
                remote_dict = [t for t in mirrored_raw if t is not None]
        except Exception as exc:
            log.warning("ServiceNow live ticket pull failed: %s", exc)

    seen = set()
    combined: list[dict] = []
    for t in remote_dict + local_dict:
        num = t.get("ticket_number")
        if num and num not in seen:
            seen.add(num)
            combined.append(t)

    if combined:
        t_nums = [t["ticket_number"] for t in combined]
        pushed_rows = await db.fetch("SELECT ticket_number, pushed FROM snow_tickets WHERE ticket_number = ANY($1)", t_nums)
        pushed_map = {r["ticket_number"]: bool(r["pushed"]) for r in pushed_rows}
        return [t for t in combined if not pushed_map.get(t["ticket_number"], False)]
    return []


async def mark_pushed(ticket_number: str) -> None:
    await db.execute("UPDATE snow_tickets SET pushed = true, updated_at = now() WHERE ticket_number=$1", ticket_number)


async def update_ticket(
    ticket_number: str,
    state: str | None = None,
    work_notes: str | None = None,
    root_cause: str | None = None,
) -> dict | None:
    """Update a ServiceNow ticket (state / work notes / root cause) and mirror it
    back into the local CockroachDB store. In real mode this PATCHes the SNOW
    Table API (state + work_notes + close_notes; root cause stays in the local
    mirror so we never PATCH a non-standard field that could 400)."""
    ticket = await get_ticket(ticket_number)
    if not ticket:
        return None
    if not settings.simulate:
        body: dict = {}
        if state:
            body["state"] = _STATE_TO_SN.get(state, state)
        if work_notes:
            body["work_notes"] = work_notes
        if state == "resolved":
            body["close_notes"] = f"Incident resolved. Root cause: {root_cause or work_notes or 'n/a'}"
        if body:
            try:
                target = ticket["sys_id"]
                if not _looks_remote(target):
                    # Seeded/local rows hold a generated UUID that SNOW doesn't
                    # know; resolve the real sys_id by number before PATCHing.
                    remote = await _snow_lookup_sys_id(ticket_number)
                    if remote:
                        await db.execute("UPDATE snow_tickets SET sys_id=$2 WHERE ticket_number=$1", ticket_number, remote)
                        target = remote
                if target:
                    rec = await _snow_request("PATCH", f"/api/now/table/incident/{target}", json_body=body)
                    await _mirror_ticket(rec)
            except Exception as exc:
                # Never let a slow/flaky ServiceNow PATCH block the local mirror
                # update below - the record still gets its state/root cause/notes.
                log.warning("ServiceNow PATCH failed for %s: %s", ticket_number, exc)
    if state:
        await db.execute("UPDATE snow_tickets SET state=$2, updated_at=now() WHERE ticket_number=$1", ticket_number, state)
    if root_cause:
        await db.execute("UPDATE snow_tickets SET root_cause=$2, updated_at=now() WHERE ticket_number=$1", ticket_number, root_cause)
    if work_notes:
        prev = (await db.fetchrow("SELECT work_notes FROM snow_tickets WHERE ticket_number=$1", ticket_number))["work_notes"]
        merged = f"{prev}\n{work_notes}".strip() if prev else work_notes
        await db.execute("UPDATE snow_tickets SET work_notes=$2, updated_at=now() WHERE ticket_number=$1", ticket_number, merged)
    return await get_ticket(ticket_number)


async def emit_eventbridge(ticket: dict, reason: str) -> None:
    """Simulate the ServiceNow -> EventBridge rule delivery."""
    await aws_sim.emit_incident_event(
        ticket["service_id"],
        reason,
        source="servicenow",
        detail={
            "ticket_number": ticket["ticket_number"],
            "state": ticket["state"],
            "severity": ticket["severity"],
            "priority": ticket["priority"],
            "assignment_group": ticket["assignment_group"],
        },
    )
