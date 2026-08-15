"""Lightweight token auth for the IncidentTwin UI.

Demo-grade on purpose: passwords are hashed with PBKDF2-HMAC-SHA256, sessions
are opaque bearer tokens stored in CockroachDB, and a sample operator account
is seeded on first startup. No external dependencies (stdlib only).
"""

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from . import db
from .config import settings

SESSION_TTL_DAYS = 7

# Seed accounts shown on the login screen so the demo is immediately usable.
SEED_USERS = [
    {"username": "ops", "password": "twin123", "display_name": "SRE Ops", "role": "operator"},
    {"username": "sre", "password": "sre123", "display_name": "Senior SRE", "role": "operator"},
]


def _hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 120_000)
    return f"pbkdf2${salt.hex()}${dk.hex()}"


def _verify_password(password: str, stored: str) -> bool:
    try:
        _, salt_hex, hash_hex = stored.split("$")
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 120_000)
        return hmac.compare_digest(dk, expected)
    except (ValueError, TypeError):
        return False


async def seed_users() -> None:
    for u in SEED_USERS:
        existing = await db.fetchrow("SELECT user_id FROM users WHERE username=$1", u["username"])
        if existing:
            continue
        await db.execute(
            "INSERT INTO users (username, password_hash, display_name, role) VALUES ($1,$2,$3,$4)",
            u["username"], _hash_password(u["password"]), u["display_name"], u["role"],
        )


async def authenticate(username: str, password: str) -> dict | None:
    row = await db.fetchrow(
        "SELECT user_id, username, password_hash, display_name, role FROM users WHERE username=$1",
        username.strip().lower(),
    )
    if not row or not _verify_password(password, row["password_hash"]):
        return None
    return _user_dict(row)


async def create_session(user_id) -> str:
    token = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + timedelta(days=SESSION_TTL_DAYS)
    await db.execute(
        "INSERT INTO auth_sessions (token, user_id, expires_at) VALUES ($1,$2,$3)",
        token, user_id, expires,
    )
    return token


async def get_user_by_token(token: str | None) -> dict | None:
    if not token:
        return None
    row = await db.fetchrow(
        "SELECT u.user_id, u.username, u.display_name, u.role FROM auth_sessions s "
        "JOIN users u ON u.user_id = s.user_id WHERE s.token=$1 AND s.expires_at > now()",
        token,
    )
    return _user_dict(row) if row else None


async def delete_session(token: str | None) -> None:
    if token:
        await db.execute("DELETE FROM auth_sessions WHERE token=$1", token)


def _user_dict(row) -> dict:
    return {
        "user_id": str(row["user_id"]),
        "username": row["username"],
        "display_name": row["display_name"],
        "role": row["role"],
    }
