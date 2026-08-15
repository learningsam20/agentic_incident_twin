"""Idempotent bootstrap: ensure CockroachDB databases exist, create the schema,
and seed demo data. Run from the backend/ directory.

    source .venv/bin/activate
    python scripts/init_db.py
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import asyncpg  # noqa: E402

from app import db, seed  # noqa: E402
from app.config import settings  # noqa: E402


async def ensure_database(conn: asyncpg.Connection, name: str) -> None:
    rows = await conn.fetch("SHOW DATABASES")
    if not any(r["database_name"] == name for r in rows):
        await conn.execute(f'CREATE DATABASE "{name}"')


async def main() -> None:
    admin = await asyncpg.connect(
        host=settings.cockroach_host,
        port=settings.cockroach_port,
        user=settings.cockroach_user,
        password=settings.cockroach_password or None,
        database="defaultdb",
        ssl=db.ssl_param(settings.cockroach_sslmode),
    )
    await ensure_database(admin, settings.cockroach_db)
    await ensure_database(admin, settings.checkout_db)
    await admin.close()
    await db.connect()
    await db.init_schema()
    await seed.seed_if_empty()

    n_services = (await db.fetchrow("SELECT count(*) AS n FROM cmdb_services"))["n"]
    n_mem = (await db.fetchrow("SELECT count(*) AS n FROM incident_memory"))["n"]
    print(f"[init_db] CockroachDB ready: db={settings.cockroach_db} cmdb_services={n_services} incident_memory={n_mem}")
    await db.close()


if __name__ == "__main__":
    asyncio.run(main())
