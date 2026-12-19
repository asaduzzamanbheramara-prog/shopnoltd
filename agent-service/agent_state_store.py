"""Optional PostgreSQL persistence for per-user agent state.

The service never creates or alters its own schema. Apply the reviewed SQL migration
before setting AGENT_STATE_BACKEND=postgres.
"""
from __future__ import annotations

import json
from datetime import datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import asyncpg


class AgentStateStore:
    def __init__(self, database_url: str):
        parts = urlsplit(database_url)
        query = dict(parse_qsl(parts.query, keep_blank_values=True))
        sslmode = query.pop("sslmode", None)
        query.pop("channel_binding", None)
        self._dsn = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))
        self._ssl = "require" if sslmode == "require" or (parts.hostname or "").endswith(".neon.tech") else None
        self._pool: asyncpg.Pool | None = None

    async def connect(self) -> None:
        self._pool = await asyncpg.create_pool(
            dsn=self._dsn, ssl=self._ssl, min_size=1, max_size=5, command_timeout=10
        )
        try:
            async with self._pool.acquire() as conn:
                await conn.execute("SELECT 1 FROM public.agent_user_state LIMIT 0")
        except Exception:
            await self._pool.close()
            self._pool = None
            raise RuntimeError(
                "PostgreSQL agent state table is unavailable; apply "
                "agent-service/migrations/001_agent_user_state.sql before enabling this backend"
            )

    async def get(self, user_id: str, state_kind: str, default):
        if self._pool is None:
            raise RuntimeError("agent state store is not connected")
        async with self._pool.acquire() as conn:
            value = await conn.fetchval(
                "SELECT payload FROM public.agent_user_state WHERE user_id=$1 AND state_kind=$2",
                user_id, state_kind,
            )
        if value is None:
            return default
        return json.loads(value) if isinstance(value, str) else value

    async def put(self, user_id: str, state_kind: str, payload) -> None:
        if self._pool is None:
            raise RuntimeError("agent state store is not connected")
        encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        async with self._pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO public.agent_user_state (user_id, state_kind, payload, updated_at)
                VALUES ($1, $2, $3::jsonb, now())
                ON CONFLICT (user_id, state_kind)
                DO UPDATE SET payload=EXCLUDED.payload, updated_at=now()
                """,
                user_id, state_kind, encoded,
            )

    async def delete_user(self, user_id: str) -> None:
        """Delete all durable Agent state for one user when an account is removed."""
        if self._pool is None:
            raise RuntimeError("agent state store is not connected")
        async with self._pool.acquire() as conn:
            await conn.execute(
                "DELETE FROM public.agent_user_state WHERE user_id=$1",
                user_id,
            )

    async def purge_before(self, cutoff: datetime) -> int:
        """Purge expired state before an operator-selected, timezone-aware cutoff."""
        if self._pool is None:
            raise RuntimeError("agent state store is not connected")
        if cutoff.tzinfo is None or cutoff.utcoffset() is None:
            raise ValueError("cutoff must be timezone-aware")
        async with self._pool.acquire() as conn:
            status = await conn.execute(
                "DELETE FROM public.agent_user_state WHERE updated_at < $1",
                cutoff,
            )
        try:
            return int(status.rsplit(" ", 1)[-1])
        except (AttributeError, ValueError):
            return 0

    async def close(self) -> None:
        if self._pool is not None:
            await self._pool.close()
            self._pool = None
