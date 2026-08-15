"""Knowledge base: runbooks, SOPs, and KB articles stored + vectorized in
CockroachDB (VECTOR index) so the agents can semantically search them and cite
them in diagnoses. New entries added via the API get embedded automatically."""
import json
import uuid

from . import db, llm

CATEGORIES = ("runbook", "sop", "kb")


def _embed_text(title: str, content: str, script: str | None = None) -> str:
    return llm.embed_sql(f"{title}\n{content}\n{script or ''}")


async def add_entry(
    category: str,
    title: str,
    content: str,
    service_id: str | None = None,
    tags: list[str] | None = None,
    source: str = "manual",
    script: str | None = None,
) -> dict:
    if category not in CATEGORIES:
        category = "kb"
    kb_id = str(uuid.uuid4())
    await db.execute(
        "INSERT INTO knowledge_base (kb_id, category, title, content, service_id, tags, source, script, embedding) "
        "VALUES ($1,$2,$3,$4,$5,$6::JSONB,$7,$8,$9::VECTOR)",
        kb_id,
        category,
        title,
        content,
        service_id,
        json.dumps(tags or []),
        source,
        script,
        _embed_text(title, content, script),
    )
    return {
        "kb_id": kb_id,
        "category": category,
        "title": title,
        "content": content,
        "service_id": service_id,
        "tags": tags or [],
        "source": source,
        "script": script,
    }


async def search(
    query: str,
    category: str | None = None,
    service_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
    max_distance: float | None = 1.45,
) -> list[dict]:
    """Semantic vector search over runbooks/SOPs/KB via the CockroachDB
    vector_l2_ops index (<->)."""
    emb = llm.embed_sql(query)
    sql = (
        "SELECT kb_id, category, title, content, service_id, tags, source, script, created_at, "
        "embedding <-> $1::VECTOR AS distance "
        "FROM knowledge_base WHERE 1=1"
    )
    args: list = [emb]
    if category:
        sql += " AND category = $%d" % (len(args) + 1)
        args.append(category)
    if service_id:
        sql += " AND (service_id = $%d OR (service_id IS NULL AND category = 'kb'))" % (len(args) + 1)
        args.append(service_id)
    sql += f" ORDER BY embedding <-> $1::VECTOR LIMIT {int(limit)} OFFSET {int(offset)}"
    rows = await db.fetch(sql, *args)
    return [
        {
            "kb_id": str(r["kb_id"]),
            "category": r["category"],
            "title": r["title"],
            "content": r["content"],
            "service_id": r["service_id"],
            "tags": json.loads(r["tags"]) if isinstance(r["tags"], str) else (r["tags"] or []),
            "source": r["source"],
            "script": r["script"],
            "distance": round(float(r["distance"]), 4),
            "similarity": max(0.0, round(1.0 - float(r["distance"]) / 2.0, 4)),
            "created_at": str(r["created_at"]) if r["created_at"] else None,
        }
        for r in rows
        if max_distance is None or float(r["distance"]) <= max_distance
    ]


async def list_entries(category: str | None = None, service_id: str | None = None, limit: int = 500, offset: int = 0) -> list[dict]:
    sql = "SELECT kb_id, category, title, content, service_id, tags, source, script, created_at FROM knowledge_base WHERE 1=1"
    args: list = []
    if category:
        sql += f" AND category = ${len(args) + 1}"
        args.append(category)
    if service_id:
        sql += f" AND service_id = ${len(args) + 1}"
        args.append(service_id)
    sql += f" ORDER BY created_at DESC LIMIT {int(limit)} OFFSET {int(offset)}"
    rows = await db.fetch(sql, *args)
    return [
        {
            "kb_id": str(r["kb_id"]),
            "category": r["category"],
            "title": r["title"],
            "content": r["content"],
            "service_id": r["service_id"],
            "tags": json.loads(r["tags"]) if isinstance(r["tags"], str) else (r["tags"] or []),
            "source": r["source"],
            "script": r["script"],
            "created_at": str(r["created_at"]),
        }
        for r in rows
    ]


async def count(category: str | None = None, service_id: str | None = None) -> int:
    sql = "SELECT count(*) AS n FROM knowledge_base WHERE 1=1"
    args: list = []
    if category:
        sql += f" AND category = ${len(args) + 1}"
        args.append(category)
    if service_id:
        sql += f" AND service_id = ${len(args) + 1}"
        args.append(service_id)
    return (await db.fetchrow(sql, *args))["n"]


async def get_entry(kb_id: str) -> dict | None:
    row = await db.fetchrow(
        "SELECT kb_id, category, title, content, service_id, tags, source, script, created_at "
        "FROM knowledge_base WHERE kb_id=$1",
        kb_id,
    )
    if not row:
        return None
    return {
        "kb_id": str(row["kb_id"]),
        "category": row["category"],
        "title": row["title"],
        "content": row["content"],
        "service_id": row["service_id"],
        "tags": json.loads(row["tags"]) if isinstance(row["tags"], str) else (row["tags"] or []),
        "source": row["source"],
        "script": row["script"],
        "created_at": str(row["created_at"]),
    }
