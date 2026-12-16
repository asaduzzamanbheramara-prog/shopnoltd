"""Durable state adapter for the small standalone Shopnoltd API.

The larger Kubernetes services have their own database contracts. This adapter is
intentionally scoped to the root API so Render can persist its currently supported
wallet, transaction, user, payment, audit, and exchange state without changing the
public route shapes.
"""

from __future__ import annotations

import json
import os
from typing import Any

import psycopg2
from psycopg2.extras import Json, RealDictCursor


class PostgresStateStore:
    def __init__(self) -> None:
        self.database_url = os.getenv("DATABASE_URL", "").strip()
        self.enabled = bool(self.database_url)

    def _connect(self):
        return psycopg2.connect(self.database_url, connect_timeout=8)

    def acquire_write_lock(self):
        """Serialize API state mutations across all Render instances.

        A session-level advisory lock is held on a dedicated connection while a
        request mutates the in-memory snapshot. Every writer must acquire this
        same lock before reloading and saving state.
        """
        if not self.enabled:
            return None
        conn = self._connect()
        try:
            conn.autocommit = True
            with conn.cursor() as cur:
                cur.execute("SELECT pg_advisory_lock(hashtext('shopnoltd-render-api-state'))")
            return conn
        except Exception:
            conn.close()
            raise

    def release_write_lock(self, conn) -> None:
        """Release the request-scoped advisory lock and close its connection."""
        if conn is None:
            return
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT pg_advisory_unlock(hashtext('shopnoltd-render-api-state'))")
        finally:
            conn.close()

    def load(self, keys: list[str]) -> dict[str, Any]:
        if not self.enabled:
            return {}
        with self._connect() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "SELECT state_key, state_value FROM shopnoltd_api_state WHERE state_key = ANY(%s)",
                (keys,),
            )
            return {row["state_key"]: row["state_value"] for row in cur.fetchall()}

    def save(self, state: dict[str, Any]) -> None:
        if not self.enabled:
            return
        with self._connect() as conn, conn.cursor() as cur:
            for key, value in state.items():
                cur.execute(
                    """
                    INSERT INTO shopnoltd_api_state (state_key, state_value, updated_at)
                    VALUES (%s, %s, NOW())
                    ON CONFLICT (state_key) DO UPDATE SET
                        state_value = EXCLUDED.state_value,
                        updated_at = NOW()
                    """,
                    (key, Json(value)),
                )

    def identity(self) -> dict[str, Any] | None:
        """Return a minimal database identity for authenticated diagnostics only."""
        if not self.enabled:
            return None
        try:
            with self._connect() as conn, conn.cursor() as cur:
                cur.execute(
                    "SELECT current_database(), "
                    "to_regclass('public.shopnoltd_api_state') IS NOT NULL"
                )
                row = cur.fetchone()
            if not row:
                return None
            return {"database": str(row[0]), "state_table_exists": bool(row[1])}
        except Exception:
            return None
    def health(self) -> str:
        if not self.enabled:
            return "memory"
        try:
            with self._connect() as conn, conn.cursor() as cur:
                cur.execute(
                    "SELECT to_regclass('public.shopnoltd_api_state') IS NOT NULL"
                )
                schema_ready = cur.fetchone()[0]
            return "postgres" if schema_ready else "unavailable"
        except Exception:
            return "unavailable"


STATE_KEYS = [
    "wallets",
    "transactions",
    "users",
    "payment_methods",
    "audit_log",
    "exchange_orders",
]


def serialize_state(state: dict[str, Any]) -> dict[str, Any]:
    """Validate that state can be encoded before a request commits it."""
    return json.loads(json.dumps(state, ensure_ascii=False))
