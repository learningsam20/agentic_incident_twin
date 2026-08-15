"""Persistent per-user chat conversations for the Cockroach Query Agent."""

import json
from datetime import datetime, timezone

from . import db


async def create_conversation(user_id, title: str) -> str:
    row = await db.fetchrow(
        "INSERT INTO chat_conversations (user_id, title) VALUES ($1,$2) RETURNING conversation_id",
        user_id, title,
    )
    return str(row["conversation_id"])


async def touch_conversation(conversation_id: str) -> None:
    await db.execute(
        "UPDATE chat_conversations SET updated_at = now() WHERE conversation_id = $1",
        conversation_id,
    )


async def add_message(
    conversation_id: str,
    user_id,
    role: str,
    content: str,
    intent: str | None = None,
    tool: str | None = None,
    sql: str | None = None,
    cols: list | None = None,
    rows: list | None = None,
    references: list | None = None,
) -> dict:
    row = await db.fetchrow(
        "INSERT INTO chat_messages (conversation_id, user_id, role, content, intent, tool, sql, cols, rows, memory_refs) "
        "VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10) RETURNING *",
        conversation_id, user_id, role, content, intent, tool, sql,
        json.dumps(cols) if cols is not None else None,
        json.dumps(rows) if rows is not None else None,
        json.dumps(references) if references is not None else None,
    )
    await touch_conversation(conversation_id)
    return _msg_dict(row)


async def list_conversations(user_id) -> list[dict]:
    rows = await db.fetch(
        "SELECT c.conversation_id, c.title, c.created_at, c.updated_at, "
        "(SELECT count(*) FROM chat_messages m WHERE m.conversation_id = c.conversation_id) AS message_count, "
        "(SELECT content FROM chat_messages m WHERE m.conversation_id = c.conversation_id "
        " AND m.role = 'user' ORDER BY m.created_at DESC LIMIT 1) AS last_question "
        "FROM chat_conversations c WHERE c.user_id = $1 ORDER BY c.updated_at DESC",
        user_id,
    )
    return [
        {
            "conversation_id": str(r["conversation_id"]),
            "title": r["title"],
            "created_at": str(r["created_at"]),
            "updated_at": str(r["updated_at"]),
            "message_count": r["message_count"],
            "last_question": r["last_question"],
        }
        for r in rows
    ]


async def get_conversation(user_id, conversation_id: str) -> dict | None:
    conv = await db.fetchrow(
        "SELECT conversation_id, title, created_at, updated_at FROM chat_conversations "
        "WHERE conversation_id = $1 AND user_id = $2",
        conversation_id, user_id,
    )
    if not conv:
        return None
    msgs = await db.fetch(
        "SELECT * FROM chat_messages WHERE conversation_id = $1 AND user_id = $2 ORDER BY created_at ASC",
        conversation_id, user_id,
    )
    return {
        "conversation_id": str(conv["conversation_id"]),
        "title": conv["title"],
        "created_at": str(conv["created_at"]),
        "updated_at": str(conv["updated_at"]),
        "messages": [_msg_dict(m) for m in msgs],
    }


async def delete_conversation(user_id, conversation_id: str) -> bool:
    row = await db.execute(
        "DELETE FROM chat_conversations WHERE conversation_id = $1 AND user_id = $2",
        conversation_id, user_id,
    )
    return row.startswith("DELETE")


def _msg_dict(r) -> dict:
    return {
        "message_id": str(r["message_id"]),
        "conversation_id": str(r["conversation_id"]),
        "role": r["role"],
        "content": r["content"],
        "intent": r["intent"],
        "tool": r["tool"],
        "sql": r["sql"],
        "cols": _loads(r["cols"]),
        "rows": _loads(r["rows"]),
        "references": _loads(r["memory_refs"]),
        "created_at": str(r["created_at"]),
    }


def _loads(v):
    if v is None:
        return None
    try:
        return json.loads(v) if isinstance(v, str) else v
    except (ValueError, TypeError):
        return None
