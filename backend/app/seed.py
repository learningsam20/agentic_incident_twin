"""Seed the CMDB topology and historical incident_memory vectors (one SUCCESS,
one FAILED) so the Memory Agent has something meaningful to retrieve."""
import json
import uuid

from . import db, llm
from .config import settings

CMDB = {
    "checkout-api": {
        "team_owner": "payments-core",
        "dependencies": {
            "downstream": ["checkout-db", "inventory-service", "ledger-api"],
            "upstream": ["api-gateway", "web-storefront"],
            "datastore": settings.checkout_db,
        },
    },
    "checkout-db": {
        "team_owner": "data-platform",
        "dependencies": {"downstream": ["inventory-service"], "upstream": ["checkout-api", "catalog-api"], "datastore": "cockroachdb"},
    },
    "inventory-service": {
        "team_owner": "catalog-eng",
        "dependencies": {"downstream": [], "upstream": ["checkout-api", "catalog-api"], "datastore": "checkout-db"},
    },
    "ledger-api": {
        "team_owner": "payments-core",
        "dependencies": {"downstream": ["checkout-db"], "upstream": ["checkout-api"], "datastore": "checkout-db"},
    },
    "api-gateway": {
        "team_owner": "platform-sre",
        "dependencies": {"downstream": ["checkout-api", "catalog-api"], "upstream": [], "datastore": None},
    },
    "web-storefront": {
        "team_owner": "storefront-eng",
        "dependencies": {"downstream": ["api-gateway"], "upstream": [], "datastore": None},
    },
}

MEMORY = [
    {
        "service_id": "checkout-api",
        "symptom": "Checkout API latency spike p99 850ms with error rate rising",
        "resolution_script": "cockroach scale cluster demo-cluster-1234 --compute-vcpus=16",
        "outcome": "SUCCESS",
    },
    {
        "service_id": "checkout-api",
        "symptom": "High checkout latency and timeouts on order placement",
        "resolution_script": "aws ecs update-service --service checkout-api --force-new-deployment",
        "outcome": "FAILED",
    },
    {
        "service_id": "checkout-api",
        "symptom": "Checkout db connection pool exhaustion, slow queries, p99 620ms",
        "resolution_script": "cockroach scale cluster demo-cluster-1234 --compute-vcpus=12",
        "outcome": "SUCCESS",
    },
    {
        "service_id": "ledger-api",
        "symptom": "Ledger writes failing, deadlock detected on transaction table",
        "resolution_script": "cockroach sql --cluster demo-cluster-1234 -e 'CANCEL ALL QUERIES'",
        "outcome": "SUCCESS",
    },
]

KNOWLEDGE = [
    # --- SOPs -----------------------------------------------------------------
    {
        "category": "sop",
        "title": "SOP-001: Validate Database Health",
        "content": (
            "For transient latency spikes already recovering, validate DB health before "
            "closing: cockroach sql --cluster demo-cluster-1234 -e 'SELECT 1'. If the "
            "query returns within normal latency, close the incident as no-action."
        ),
        "service_id": "checkout-api",
        "tags": ["health", "validation"],
        "script": "cockroach sql --cluster demo-cluster-1234 -e 'SELECT 1'",
        "source": "seed",
    },
    {
        "category": "sop",
        "title": "SOP-002: Increase Pool Capacity",
        "content": (
            "For p99 latency between 300-600ms with intermittent errors, increase "
            "connection-pool capacity by scaling to 12 vCPU: cockroach scale cluster "
            "demo-cluster-1234 --compute-vcpus=12. Then re-run the load test."
        ),
        "service_id": "checkout-api",
        "tags": ["pool", "connections", "latency"],
        "script": "cockroach scale cluster demo-cluster-1234 --compute-vcpus=12",
        "source": "seed",
    },
    {
        "category": "sop",
        "title": "SOP-003: Restart Checkout API Service",
        "content": (
            "Roll the checkout-api ECS service to clear stuck goroutines or stale "
            "connection state: aws ecs update-service --service checkout-api "
            "--force-new-deployment. NOTE: a restart has historically FAILED for "
            "checkout-api latency spikes - prefer scaling the database first."
        ),
        "service_id": "checkout-api",
        "tags": ["restart", "ecs", "deployment"],
        "script": "aws ecs update-service --service checkout-api --force-new-deployment",
        "source": "seed",
    },
    {
        "category": "sop",
        "title": "SOP-004: Scale Up CockroachDB Cluster",
        "content": (
            "When checkout-api p99 latency exceeds 600ms with zero client errors, the "
            "database connection pool is saturated. Execute: cockroach scale cluster "
            "demo-cluster-1234 --compute-vcpus=16. Confirm the CloudWatch p99 alarm "
            "returns to OK within 60 seconds and run a healthy checkout to validate."
        ),
        "service_id": "checkout-api",
        "tags": ["scale", "capacity", "p99"],
        "script": "cockroach scale cluster demo-cluster-1234 --compute-vcpus=16",
        "source": "seed",
    },
    {
        "category": "sop",
        "title": "SOP-005: Cancel Runaway Ledger Queries",
        "content": (
            "When ledger writes fail due to deadlocks or long-running transactions, "
            "inspect and cancel them: cockroach sql --cluster demo-cluster-1234 "
            "-e 'SHOW QUERIES' then CANCEL ALL QUERIES. Re-run the ledger batch job "
            "and confirm writes commit within the SLA. Escalate to data-platform if "
            "deadlocks recur within 1 hour."
        ),
        "service_id": "ledger-api",
        "tags": ["deadlock", "cancel", "transactions"],
        "script": "cockroach sql --cluster demo-cluster-1234 -e 'CANCEL ALL QUERIES'",
        "source": "seed",
    },
    {
        "category": "sop",
        "title": "SOP-006: Restart Inventory Sync Job",
        "content": (
            "When inventory counts go stale or replication lag exceeds 5 minutes, "
            "re-run the sync task: aws ecs run-task --task-definition inventory-sync "
            "--cluster prod-ecs --count 1. Confirm the last-synced watermark advances "
            "and stock numbers match checkout-db."
        ),
        "service_id": "inventory-service",
        "tags": ["sync", "inventory", "task"],
        "script": "aws ecs run-task --task-definition inventory-sync --cluster prod-ecs --count 1",
        "source": "seed",
    },
    {
        "category": "sop",
        "title": "SOP-007: Invalidate Storefront CDN Cache",
        "content": (
            "If storefront pages serve stale catalog or checkout content, invalidate "
            "the CDN edge cache: aws cloudfront create-invalidation --distribution-id "
            "web-storefront-distro --paths '/*'. Verify TTL and edge hits recover to "
            "the origin within 2 minutes."
        ),
        "service_id": "web-storefront",
        "tags": ["cdn", "cache", "storefront"],
        "script": "aws cloudfront create-invalidation --distribution-id web-storefront-distro --paths '/*'",
        "source": "seed",
    },
    {
        "category": "sop",
        "title": "SOP-008: Fail Over API Gateway to Standby Region",
        "content": (
            "When api-gateway 5xx ratios exceed 2% or health checks fail in the primary "
            "region, shift traffic to the standby region via Route 53 weighted records. "
            "Verify gateway health in the standby region, then raise the primary's "
            "weight back in increments after a 15 minute soak."
        ),
        "service_id": "api-gateway",
        "tags": ["gateway", "failover", "region"],
        "script": "curl -X POST https://gateway.internal/v1/failover --data '{\"from\":\"us-east-1\",\"to\":\"eu-west-1\"}'",
        "source": "seed",
    },
    {
        "category": "sop",
        "title": "SOP-009: Drain Idle CockroachDB Connections",
        "content": (
            "When pool exhaustion is suspected but cluster CPU is healthy, drain idle "
            "connections from the checkout services before scaling: run the checkpoint "
            "'drain_idle_conns' script against checkout-db, watch the active session "
            "count drop, then reassess latency. Only scale if p99 stays above 600ms."
        ),
        "service_id": "checkout-db",
        "tags": ["drain", "connections", "pool"],
        "script": "cockroach sql --cluster demo-cluster-1234 -e 'SELECT count(*) FROM crdb_internal.cluster_sessions WHERE state=~idle'",
        "source": "seed",
    },
    {
        "category": "sop",
        "title": "SOP-010: Database Disk Space Cleanup & Range Compaction",
        "content": (
            "When checkout-db disk or space utilization exceeds 80%, trigger storage cleanup "
            "and MVCC range compaction: 1) identify high-churn tables with old MVCC revisions; "
            "2) delete historical audit logs and expired event records; 3) force manual range "
            "compaction to release disk space back to the filesystem: ALTER TABLE checkout.order_events COMPACT; "
            "4) verify disk space utilization drops below 70%."
        ),
        "service_id": "checkout-db",
        "tags": ["space", "disk", "storage", "cleanup", "compaction", "checkout-db"],
        "script": "cockroach sql --cluster demo-cluster-1234 -e 'DELETE FROM checkout.order_events WHERE created_at < now() - INTERVAL 7 DAYS; ALTER TABLE checkout.order_events COMPACT;'",
        "source": "seed",
    },
    # --- Runbooks -------------------------------------------------------------
    {
        "category": "runbook",
        "title": "Runbook: Checkout DB Connection Pool Exhaustion",
        "content": (
            "Symptoms: checkout-api p99 > 300ms, order placement timeouts, slow queries "
            "in cockroach. Steps: 1) check pool saturation via crdb_internal; 2) scale "
            "cluster compute; 3) drain idle connections; 4) verify with a load test."
        ),
        "service_id": "checkout-api",
        "tags": ["pool", "runbook"],
        "script": "cockroach scale cluster demo-cluster-1234 --compute-vcpus=12",
        "source": "seed",
    },
    {
        "category": "runbook",
        "title": "Runbook: Checkout API High Latency Triage",
        "content": (
            "Triage order for checkout-api latency: 1) confirm the p99 alarm is real "
            "and not a deploy artifact; 2) correlate with client errors - 0 errors "
            "points at the database, rising errors at the service; 3) inspect "
            "metric_samples for the last 15 minutes; 4) apply SOP-002 or SOP-004 by "
            "magnitude; 5) validate and record the outcome in agent memory."
        ),
        "service_id": "checkout-api",
        "tags": ["latency", "triage", "checkout"],
        "script": "cockroach scale cluster demo-cluster-1234 --compute-vcpus=12",
        "source": "seed",
    },
    {
        "category": "runbook",
        "title": "Runbook: Database Storage & Disk Utilization High (>80%)",
        "content": (
            "Symptoms: checkout-db storage utilization exceeds 80%, slower response times due to "
            "disk space pressure and high MVCC garbage. Steps: 1) inspect table storage sizes with "
            "SHOW TABLES WITH DETAILS; 2) purge historical audit and transactional event tables; "
            "3) execute range compaction to immediately release MVCC garbage from disk; "
            "4) verify storage metric returns to normal operating bounds (<75%)."
        ),
        "service_id": "checkout-db",
        "tags": ["disk", "storage", "space", "utilization", "capacity", "checkout-db"],
        "script": "cockroach sql --cluster demo-cluster-1234 -e 'SELECT table_name, data_size, estimated_row_count FROM [SHOW TABLES WITH DETAILS] WHERE database_name=`checkout` ORDER BY data_size DESC LIMIT 5;'",
        "source": "seed",
    },
    {
        "category": "runbook",
        "title": "Runbook: CockroachDB Dead Node Handling",
        "content": (
            "Symptoms: checkout-db replicas on a dead node, no range quorum for some "
            "tables, 'node is decommissioned' errors. Steps: 1) identify the dead node "
            "id via crdb_internal.gossip_nodes; 2) decommission and re-add capacity; "
            "3) rebalance replicas with a scatter; 4) verify ranges have quorum and "
            "replication factor 3 is restored before closing."
        ),
        "service_id": "checkout-db",
        "tags": ["node", "replica", "quorum"],
        "script": "cockroach node status --cluster demo-cluster-1234 && cockroach node decommission 5 --cluster demo-cluster-1234",
        "source": "seed",
    },
    {
        "category": "runbook",
        "title": "Runbook: Inventory Replication Lag",
        "content": (
            "Symptoms: storefront shows stale stock, inventory-service reports lag > 5 "
            "minutes. Steps: 1) check the sync job status; 2) restart the sync task "
            "(SOP-006); 3) compare the last-synced watermark against checkout-db; "
            "4) flag discrepancies to catalog-eng if counts diverge."
        ),
        "service_id": "inventory-service",
        "tags": ["replication", "lag", "sync"],
        "script": "aws ecs run-task --task-definition inventory-sync --cluster prod-ecs --count 1",
        "source": "seed",
    },
    {
        "category": "runbook",
        "title": "Runbook: Ledger Batch Reconciliation",
        "content": (
            "Symptoms: ledger-api batch job fails, debit/credit totals mismatch. "
            "Steps: 1) check for deadlocked transactions (SOP-005); 2) run the "
            "reconciliation query comparing journal to account balances; 3) re-post "
            "failed entries; 4) produce a reconciliation report for payments-core "
            "within the batch SLA."
        ),
        "service_id": "ledger-api",
        "tags": ["batch", "reconcile", "ledger"],
        "script": "cockroach sql --cluster demo-cluster-1234 -e \"SELECT journal_entry_id FROM ledger_journal WHERE posted=false\"",
        "source": "seed",
    },
    {
        "category": "runbook",
        "title": "Runbook: API Gateway 5xx and Rate Limiting",
        "content": (
            "Symptoms: gateway 5xx, throttled checkout calls, 429s to the storefront. "
            "Steps: 1) check gateway error logs for 502 vs 429 skew; 2) if upstream is "
            "healthy, raise the checkout-api rate limit; 3) if upstream latency is the "
            "cause, scale the backend not the gateway (SOP-002); 4) confirm storefront "
            "retries with backoff instead of hammering."
        ),
        "service_id": "api-gateway",
        "tags": ["gateway", "5xx", "rate-limit"],
        "script": "curl -X PATCH https://gateway.internal/v1/policies/checkout --data '{\"rate_limit\":\"2000/s\"}'",
        "source": "seed",
    },
    {
        "category": "runbook",
        "title": "Runbook: Storefront Checkout Reporting",
        "content": (
            "Symptoms: storefront users see spinner or 'try again' on checkout, CDN "
            "edge errors climb. Steps: 1) confirm CDN origin health; 2) invalidate the "
            "cache (SOP-007); 3) check the storefront JS bundle version against the "
            "canary; 4) route users to the fallback checkout path if the API is down; "
            "5) track the spike in the storefront error budget."
        ),
        "service_id": "web-storefront",
        "tags": ["storefront", "checkout", "cdn"],
        "script": "aws cloudfront create-invalidation --distribution-id web-storefront-distro --paths '/assets/*'",
        "source": "seed",
    },
    {
        "category": "runbook",
        "title": "Runbook: Read-Your-Writes Stalls on Checkout DB",
        "content": (
            "Symptoms: order confirmations are slow, writes stall then burst. Steps: "
            "1) check for snapshot isolation retries in the write path; 2) inspect "
            "contention on the orders table; 3) reduce the write batch size and back "
            "off retries; 4) verify commit latencies return under 50ms."
        ),
        "service_id": "checkout-db",
        "tags": ["write", "contention", "retry"],
        "script": "cockroach sql --cluster demo-cluster-1234 -e 'SELECT count(*) FROM [SHOW CONTENTION EVENTS] WHERE database_name=`checkout`'",
        "source": "seed",
    },
    # --- KB articles ----------------------------------------------------------
    {
        "category": "kb",
        "title": "KB: CockroachDB Vertical Scaling Best Practice",
        "content": (
            "Vertical scale (compute-vcpus) is the first lever for latency spikes caused "
            "by CPU or connection-pool saturation. Horizontal scale handles storage. "
            "Always validate CloudWatch p99 after any scale operation before closing."
        ),
        "service_id": "checkout-api",
        "tags": ["scaling", "best-practice"],
        "source": "seed",
    },
    {
        "category": "kb",
        "title": "KB: Connection Pool Sizing for CockroachDB",
        "content": (
            "CockroachDB handles thousands of idle connections poorly. Size pools to "
            "(cores * 2) + (disk spindles) per node, cap checkout-api at 20 conns, and "
            "prefer a small pool with short timeouts over a large pool with long "
            "timeouts. Connection churn under load is a scaling symptom, not a fix."
        ),
        "service_id": "checkout-api",
        "tags": ["pool", "sizing", "cockroachdb"],
        "source": "seed",
    },
    {
        "category": "kb",
        "title": "KB: Serializable vs Read Committed for Checkout",
        "content": (
            "Checkout workloads should use Read Committed isolation: it permits a "
            "single statement retry without aborting the whole transaction, which "
            "lowers deadlock frequency during peak load. Use Serializable only where "
            "the business logic requires strong anomalies protection (ledger)."
        ),
        "service_id": "checkout-db",
        "tags": ["isolation", "transactions"],
        "source": "seed",
    },
    {
        "category": "kb",
        "title": "KB: CANCEL QUERIES vs CANCEL ALL QUERIES",
        "content": (
            "CANCEL ALL QUERIES is a blunt instrument - it cancels every active "
            "statement on the node and can fail the batch job. Prefer CANCEL QUERIES "
            "(id) on the specific long-running statements, reserve CANCEL ALL for "
            "deadlock storms, and always re-run the batch afterward."
        ),
        "service_id": "ledger-api",
        "tags": ["cancel", "queries", "best-practice"],
        "source": "seed",
    },
    {
        "category": "kb",
        "title": "KB: Gateway Idle Timeout Tuning",
        "content": (
            "Long checkout requests that exceed the gateway idle timeout surface as "
            "upstream 504s even when the backend eventually succeeds. Tune the "
            "gateway idle timeout above the p99 + 3s, and keep the client timeout "
            "above the gateway timeout. 502s during scale events usually mean the "
            "backend is fine and the timeout is too tight."
        ),
        "service_id": "api-gateway",
        "tags": ["timeout", "gateway", "tuning"],
        "source": "seed",
    },
    {
        "category": "kb",
        "title": "KB: How the Agent Consolidates Post-Incident Facts",
        "content": (
            "After a successful remediation, the Memory Agent distills an episodic "
            "record into a semantic fact: 'When <symptom> is observed on <service>, "
            "run <script> -> <outcome>'. Recurring failures also create negative "
            "facts the agent avoids. Facts carry a confidence that blends how often "
            "the script worked vs how similar the symptom was to the current one."
        ),
        "service_id": None,
        "tags": ["memory", "facts", "learning"],
        "source": "seed",
    },
]

SNOW_TICKETS = [
    {
        "service_id": "checkout-api",
        "short_description": "Checkout API latency spike detected by monitoring",
        "description": "p99 latency > 500ms during peak load; alarm checkout-api-p99-latency.",
        "severity": "SEV2",
        "priority": "P2",
        "state": "new",
    },
    {
        "service_id": "checkout-api",
        "short_description": "Order placement timeouts reported by storefront",
        "description": "Web storefront reports checkout timeouts; possible pool exhaustion.",
        "severity": "SEV2",
        "priority": "P1",
        "state": "new",
    },
]


async def seed_if_empty() -> None:
    count = (await db.fetchrow("SELECT count(*) AS n FROM cmdb_services"))["n"]
    if count == 0:
        for svc, cfg in CMDB.items():
            await db.execute(
                "INSERT INTO cmdb_services (service_id, team_owner, dependencies) VALUES ($1,$2,$3)",
                svc,
                cfg["team_owner"],
                json.dumps(cfg["dependencies"]),
            )
    count = (await db.fetchrow("SELECT count(*) AS n FROM incident_memory"))["n"]
    if count == 0:
        for m in MEMORY:
            await db.execute(
                "INSERT INTO incident_memory (memory_id, incident_id, service_id, symptom_description, resolution_script, outcome, embedding) "
                "VALUES ($1,NULL,$2,$3,$4,$5,$6::VECTOR)",
                str(uuid.uuid4()),
                m["service_id"],
                m["symptom"],
                m["resolution_script"],
                m["outcome"],
                llm.embed_sql(m["symptom"]),
            )

    # Knowledge base: runbooks / SOPs / KB articles, vectorized for agent search.
    # Additive seeding: insert any missing titles and backfill remediation scripts
    # on already-seeded rows, so new entries land on restart without duplicating.
    from . import knowledge

    existing = {r["title"]: r for r in await db.fetch("SELECT title, script FROM knowledge_base")}
    for k in KNOWLEDGE:
        if k["title"] in existing:
            if not existing[k["title"]]["script"] and k.get("script"):
                await db.execute(
                    "UPDATE knowledge_base SET script=$2 WHERE title=$1",
                    k["title"], k["script"],
                )
            continue
        await knowledge.add_entry(
            category=k["category"],
            title=k["title"],
            content=k["content"],
            service_id=k["service_id"],
            tags=k["tags"],
            source=k.get("source", "seed"),
            script=k.get("script"),
        )

    # ServiceNow simulation: sample tickets waiting for incremental pull.
    # Only seeded in simulate mode - with SIMULATE=false the Inbox mirrors the
    # real ServiceNow instance instead.
    from .config import settings

    if settings.simulate:
        count = (await db.fetchrow("SELECT count(*) AS n FROM snow_tickets"))["n"]
        if count == 0:
            from . import servicenow_sim

            for t in SNOW_TICKETS:
                await servicenow_sim.create_ticket(
                    service_id=t["service_id"],
                    short_description=t["short_description"],
                    description=t["description"],
                    severity=t["severity"],
                    priority=t["priority"],
                    state=t["state"],
                )
