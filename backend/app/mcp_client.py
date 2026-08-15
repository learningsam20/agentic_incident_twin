"""Minimal MCP (Model Context Protocol) streamable-HTTP client for the
CockroachDB Cloud Managed MCP Server (https://cockroachlabs.cloud/mcp).

The managed server exposes read-only tools (list_clusters, get_cluster,
list_databases, list_tables, get_table_schema, select_query, explain_query,
show_running_queries) plus consent-gated write tools. We only ever call the
read-only ones, scoped to a single cluster via the `mcp-cluster-id` header.

Transport is the MCP streamable-HTTP spec:
  1. POST initialize          -> server returns `mcp-session-id` header
  2. POST notifications/initialized
  3. POST tools/call          -> JSON-RPC over SSE (text/event-stream)
A session must be kept alive per request sequence; we lazily open one per
call and close it, trading a small init cost for statelessness/safety.

Auth: Bearer token = the same COCKROACH_API_KEY service-account secret used by
CCLOUD_MODE=cloud. The service account needs MCP read consent on the cluster.
"""
import json
import logging

import httpx

from .config import settings

log = logging.getLogger("mcp")

_MCP_VERSION = "2024-11-05"

_TIMEOUT = httpx.Timeout(60.0, connect=10.0)


class MCPError(Exception):
    pass


def _last_json_data(body: str) -> dict:
    """SSE frames look like `event: message\ndata: {json}`. Return the last
    JSON payload so multi-frame responses are collapsed to the final result."""
    result = None
    for line in body.splitlines():
        line = line.strip()
        if line.startswith("data: "):
            try:
                result = json.loads(line[len("data: "):])
            except json.JSONDecodeError:
                log.warning("mcp: skipping non-JSON SSE data line: %s", line[:200])
    if result is None:
        raise MCPError(f"no JSON-RPC data in response: {body[:300]}")
    return result


async def _session() -> tuple[httpx.AsyncClient, str]:
    """Open a session and return (client, session_id)."""
    url = settings.cockroach_mcp_url.rstrip("/")
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "Authorization": f"Bearer {settings.cockroach_api_key}",
    }
    cluster_id = settings.cockroach_mcp_cluster_id or settings.cockroach_cluster_id
    if cluster_id:
        headers["mcp-cluster-id"] = cluster_id
    client = httpx.AsyncClient(timeout=_TIMEOUT, headers=headers)
    try:
        resp = await client.post(
            url,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": _MCP_VERSION,
                    "capabilities": {},
                    "clientInfo": {"name": "incidenttwin", "version": "1.0"},
                },
            },
        )
        if resp.status_code == 401:
            raise MCPError("MCP authorization failed (service-account key rejected)")
        resp.raise_for_status()
        session_id = resp.headers.get("mcp-session-id")
        if not session_id:
            raise MCPError(f"MCP server did not return a session id ({resp.status_code})")
        # notifications/initialized is a notification: no id, no reply.
        await client.post(
            url,
            json={"jsonrpc": "2.0", "method": "notifications/initialized"},
            headers={"mcp-session-id": session_id},
        )
        return client, session_id
    except Exception:
        await client.aclose()
        raise


async def call_tool(name: str, arguments: dict) -> dict:
    """Call one read-only MCP tool and return its result dict."""
    if not settings.cockroach_mcp_url or not settings.cockroach_api_key:
        raise MCPError("MCP not configured: set COCKROACH_MCP_URL and COCKROACH_API_KEY")
    url = settings.cockroach_mcp_url.rstrip("/")
    client, session_id = await _session()
    try:
        resp = await client.post(
            url,
            json={
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments},
            },
            headers={"mcp-session-id": session_id},
        )
        if resp.status_code == 401:
            raise MCPError("MCP authorization failed (service-account key rejected)")
        resp.raise_for_status()
        body = _last_json_data(resp.text)
        if "error" in body:
            raise MCPError(f"mcp:{name} -> {body['error']}")
        result = body.get("result") or {}
        # Normalize text content (each tool returns {"content":[{type:text,text}]})
        text = ""
        for part in result.get("content") or []:
            if part.get("type") == "text":
                text += part.get("text", "")
        try:
            return json.loads(text) if text else {}
        except json.JSONDecodeError:
            return {"raw": text}
    finally:
        await client.aclose()


async def list_tools() -> list[str]:
    """Return the tool names the server exposes (for telemetry/debugging)."""
    if not settings.cockroach_mcp_url or not settings.cockroach_api_key:
        raise MCPError("MCP not configured")
    url = settings.cockroach_mcp_url.rstrip("/")
    client, session_id = await _session()
    try:
        resp = await client.post(
            url,
            json={"jsonrpc": "2.0", "id": 3, "method": "tools/list", "params": {}},
            headers={"mcp-session-id": session_id},
        )
        resp.raise_for_status()
        body = _last_json_data(resp.text)
        return [t["name"] for t in (body.get("result") or {}).get("tools", [])]
    finally:
        await client.aclose()


async def select_query(database: str, query: str) -> dict:
    """Run a read-only SELECT through the managed MCP server."""
    return await call_tool("select_query", {"database": database, "query": query})


async def get_table_schema(database: str, table: str) -> dict:
    """Fetch the column/index schema for a table via MCP."""
    return await call_tool(
        "get_table_schema", {"database": database, "table": table}
    )


async def list_databases() -> dict:
    """List databases visible on the scoped cluster via MCP."""
    return await call_tool("list_databases", {})
