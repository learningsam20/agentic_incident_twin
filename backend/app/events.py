import asyncio
from typing import Any


class Hub:
    """Fan-out bus for WebSocket events (incident feed, workflow timeline,
    approval requests, telemetry)."""

    def __init__(self) -> None:
        self._subscribers: set = set()

    def subscribe(self, ws) -> None:
        self._subscribers.add(ws)

    def unsubscribe(self, ws) -> None:
        self._subscribers.discard(ws)

    async def broadcast(self, event: str, payload: dict[str, Any]) -> None:
        message = {"event": event, "payload": payload}
        stale = []
        for ws in list(self._subscribers):
            try:
                await ws.send_json(message)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.unsubscribe(ws)

    @property
    def count(self) -> int:
        return len(self._subscribers)


hub = Hub()


async def publish_incident(incident_id: str) -> None:
    """Broadcast the current incident row so the UI feed stays in sync when a
    status transitions (approval gate, remediating, resolved, rejected)."""
    from . import db

    row = await db.fetchrow("SELECT * FROM incidents WHERE incident_id=$1", incident_id)
    if not row:
        return
    await hub.broadcast("incident", {
        "incident_id": str(row["incident_id"]),
        "service_id": row["service_id"],
        "severity": row["severity"],
        "status": row["status"],
        "symptom_description": row["symptom_description"],
        "source": row["source"],
        "external_ref": row["external_ref"],
        "resolution_script": row["resolution_script"],
        "resolution_note": row["resolution_note"],
        "created_at": str(row["created_at"]),
        "resolved_at": str(row["resolved_at"]) if row["resolved_at"] else None,
    })
