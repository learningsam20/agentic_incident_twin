import asyncpg
from .config import settings

_pool: asyncpg.Pool | None = None


def ssl_param(mode: str):
    """Map an sslmode string to the asyncpg ssl value. 'require' disables cert
    pinning (CockroachDB Cloud serves a private CA); 'verify-full' verifies."""
    return {
        "disable": False,
        "prefer": "prefer",
        "allow": "allow",
        "require": "require",
        "verify-ca": "verify-ca",
        "verify-full": "verify-full",
    }.get(mode, False)

DDL = """
CREATE TABLE IF NOT EXISTS incidents (
    incident_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    service_id STRING NOT NULL,
    status STRING NOT NULL DEFAULT 'DETECTED',
    severity STRING NOT NULL DEFAULT 'SEV2',
    symptom_description STRING,
    created_at TIMESTAMPTZ DEFAULT now(),
    resolved_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS workflow_state (
    workflow_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id UUID,
    current_node STRING NOT NULL,
    status STRING NOT NULL DEFAULT 'RUNNING',
    agent_payload JSONB NOT NULL DEFAULT '{{}}'::JSONB,
    created_at TIMESTAMPTZ DEFAULT now(),
    last_updated TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS cmdb_services (
    service_id STRING PRIMARY KEY,
    team_owner STRING NOT NULL,
    dependencies JSONB NOT NULL
);

CREATE TABLE IF NOT EXISTS incident_memory (
    memory_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id UUID,
    service_id STRING,
    symptom_description STRING,
    resolution_script STRING,
    outcome STRING,
    embedding VECTOR({dim}),
    created_at TIMESTAMPTZ DEFAULT now(),
    VECTOR INDEX (embedding vector_l2_ops)
);

CREATE TABLE IF NOT EXISTS semantic_memory (
    fact_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    service_id STRING,
    fact STRING NOT NULL,
    category STRING DEFAULT 'learned',
    source_incident UUID,
    rationale STRING,
    confidence FLOAT,
    embedding VECTOR({dim}),
    created_at TIMESTAMPTZ DEFAULT now(),
    VECTOR INDEX (embedding vector_l2_ops)
);

CREATE TABLE IF NOT EXISTS approval_records (
    record_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workflow_id UUID,
    incident_id UUID,
    service_id STRING,
    symptom_description STRING,
    recommended_script STRING,
    override_script STRING NOT NULL,
    outcome STRING DEFAULT 'PENDING',
    embedding VECTOR({dim}),
    created_at TIMESTAMPTZ DEFAULT now(),
    VECTOR INDEX (embedding vector_l2_ops)
);

CREATE TABLE IF NOT EXISTS metric_samples (
    sample_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    service_id STRING,
    metric_name STRING,
    value FLOAT,
    attributes JSONB,
    ts TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS agent_spans (
    span_id STRING PRIMARY KEY,
    trace_id STRING NOT NULL,
    workflow_id UUID NOT NULL,
    incident_id UUID,
    parent_span_id STRING,
    node STRING NOT NULL,
    name STRING NOT NULL,
    kind STRING NOT NULL,
    status STRING NOT NULL DEFAULT 'RUNNING',
    duration_ms FLOAT,
    attributes JSONB,
    started_at TIMESTAMPTZ DEFAULT now(),
    ended_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS agent_logs (
    log_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    trace_id STRING,
    workflow_id UUID,
    incident_id UUID,
    node STRING,
    tool STRING,
    level STRING DEFAULT 'INFO',
    message STRING,
    attributes JSONB,
    ts TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS snow_tickets (
    sys_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ticket_number STRING NOT NULL,
    service_id STRING NOT NULL,
    short_description STRING NOT NULL,
    description STRING,
    state STRING DEFAULT 'new',
    severity STRING DEFAULT 'SEV2',
    priority STRING DEFAULT 'P2',
    assignment_group STRING DEFAULT 'sre-ops',
    pushed BOOL DEFAULT false,
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS knowledge_base (
    kb_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    category STRING NOT NULL,
    title STRING NOT NULL,
    content STRING NOT NULL,
    service_id STRING,
    tags JSONB,
    source STRING DEFAULT 'manual',
    embedding VECTOR({dim}),
    created_at TIMESTAMPTZ DEFAULT now(),
    VECTOR INDEX (embedding vector_l2_ops)
);

CREATE TABLE IF NOT EXISTS app_state (
    key STRING PRIMARY KEY,
    value STRING,
    updated_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ci_health (
    service_id STRING PRIMARY KEY,
    status STRING NOT NULL DEFAULT 'UNKNOWN',
    detail STRING,
    checked_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS remediation_log (
    log_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cluster_id STRING NOT NULL,
    action STRING NOT NULL,
    target_vcpu INT NOT NULL,
    status STRING NOT NULL DEFAULT 'APPLIED',
    detail STRING,
    created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS users (
    user_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username STRING NOT NULL UNIQUE,
    password_hash STRING NOT NULL,
    display_name STRING NOT NULL,
    role STRING DEFAULT 'operator',
    created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS auth_sessions (
    token STRING PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES users(user_id),
    created_at TIMESTAMPTZ DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS chat_conversations (
    conversation_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(user_id),
    title STRING NOT NULL,
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS chat_messages (
    message_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID NOT NULL REFERENCES chat_conversations(conversation_id),
    user_id UUID NOT NULL REFERENCES users(user_id),
    role STRING NOT NULL,
    content STRING NOT NULL,
    intent STRING,
    tool STRING,
    sql STRING,
    cols JSONB,
    rows JSONB,
    memory_refs JSONB,
    created_at TIMESTAMPTZ DEFAULT now()
);

ALTER TABLE incidents ADD COLUMN IF NOT EXISTS source STRING DEFAULT 'cloudwatch';
ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS tool STRING;
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS external_ref STRING;
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS inc_num STRING;
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ DEFAULT now();
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS resolution_script STRING;
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS resolution_note STRING;
ALTER TABLE knowledge_base ADD COLUMN IF NOT EXISTS script STRING;
ALTER TABLE snow_tickets ADD COLUMN IF NOT EXISTS work_notes STRING;
ALTER TABLE snow_tickets ADD COLUMN IF NOT EXISTS root_cause STRING;
ALTER TABLE incident_memory ADD COLUMN IF NOT EXISTS rationale STRING;
"""


async def connect() -> None:
    global _pool
    _pool = await asyncpg.create_pool(
        host=settings.cockroach_host,
        port=settings.cockroach_port,
        user=settings.cockroach_user,
        password=settings.cockroach_password or None,
        database=settings.cockroach_db,
        ssl=ssl_param(settings.cockroach_sslmode),
        min_size=1,
        max_size=10,
    )


async def close() -> None:
    global _pool
    if _pool:
        await _pool.close()
        _pool = None


async def init_schema() -> None:
    for stmt in DDL.format(dim=settings.vector_dim).split(";\n"):
        if stmt.strip():
            await execute(stmt)
    # Cost controls for metric_samples (serverless CRDB is RU-metered):
    # - per-minute bucket so we upsert ONE row per service+metric+minute instead
    #   of one row per sample (~5/s), and
    # - row-level TTL so old buckets expire on their own (cheaper than DELETE).
    await execute("ALTER TABLE metric_samples ADD COLUMN IF NOT EXISTS bucket TIMESTAMPTZ")
    await execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS metric_samples_service_metric_bucket "
        "ON metric_samples (service_id, metric_name, bucket)"
    )
    try:
        await execute("ALTER TABLE metric_samples SET (ttl_expire_after = '24 hours' ON (ts))")
    except Exception:
        pass
    # Backfill the human-facing incident number: ServiceNow-linked incidents
    # reuse the INC number; the rest get an INC9 series so no display field ever
    # falls back to a raw UUID (sysid).
    await execute(
        "UPDATE incidents SET inc_num = external_ref "
        "WHERE external_ref IS NOT NULL AND external_ref <> '' AND (inc_num IS NULL OR inc_num = '')"
    )
    rows = await fetch(
        "SELECT incident_id FROM incidents WHERE inc_num IS NULL OR inc_num = '' ORDER BY created_at"
    )
    counter = 1
    for r in rows:
        await execute(
            "UPDATE incidents SET inc_num = $2 WHERE incident_id = $1",
            r["incident_id"],
            f"INC9{counter:07d}",
        )
        counter += 1


async def fetchval(query: str, *args):
    async with _pool.acquire() as conn:
        return await conn.fetchval(query, *args)


async def fetch(query: str, *args) -> list[dict]:
    async with _pool.acquire() as conn:
        rows = await conn.fetch(query, *args)
    return [dict(r) for r in rows]


async def fetchrow(query: str, *args) -> dict | None:
    async with _pool.acquire() as conn:
        row = await conn.fetchrow(query, *args)
    return dict(row) if row else None


async def execute(query: str, *args) -> str:
    async with _pool.acquire() as conn:
        return await conn.execute(query, *args)
