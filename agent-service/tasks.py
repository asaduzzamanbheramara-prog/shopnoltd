"""Durable, per-user Shopno Agent task history.

Only opaque user hashes and redacted task events are stored. Screenshot bytes and
inline image payloads stay in process memory and are never written to PostgreSQL.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import time
import uuid
from typing import Any

MAX_EVENTS = 2000
MAX_TASKS_PER_USER = 20
RETENTION_DAYS = 7


def _user_key(user: str) -> str:
    return hashlib.sha256(user.encode("utf-8")).hexdigest()


def _redact_event(data: dict[str, Any]) -> dict[str, Any]:
    event = dict(data)
    if event.get("type") == "screenshot":
        event["image"] = None
    return event


def _redact_history(history: list) -> list:
    safe = []
    for message in history[-40:]:
        if not isinstance(message, dict):
            continue
        item = dict(message)
        content = item.get("content")
        if isinstance(content, list):
            redacted = []
            for part in content:
                if isinstance(part, dict) and part.get("type") == "image_url":
                    redacted.append({"type": "text", "text": "[image attachment omitted from saved history]"})
                else:
                    redacted.append(part)
            item["content"] = redacted
        elif isinstance(content, str) and "data:image/" in content:
            item["content"] = "[image payload omitted from saved history]"
        safe.append(item)
    return safe


class TaskStore:
    """PostgreSQL-backed, tenant-isolated task/event/history storage."""

    def __init__(self, pool):
        self.pool = pool

    async def initialize(self) -> None:
        await self.pool.execute("""
            CREATE TABLE IF NOT EXISTS public.shopno_agent_task_sessions (
                task_id TEXT PRIMARY KEY,
                user_key TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('running', 'done', 'interrupted')),
                started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                finished_at DOUBLE PRECISION
            );
            CREATE INDEX IF NOT EXISTS shopno_agent_task_sessions_user_started_idx
                ON public.shopno_agent_task_sessions (user_key, started_at DESC);
            CREATE TABLE IF NOT EXISTS public.shopno_agent_task_events (
                seq BIGSERIAL PRIMARY KEY,
                task_id TEXT NOT NULL REFERENCES public.shopno_agent_task_sessions(task_id) ON DELETE CASCADE,
                user_key TEXT NOT NULL,
                event JSONB NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            );
            CREATE INDEX IF NOT EXISTS shopno_agent_task_events_user_task_seq_idx
                ON public.shopno_agent_task_events (user_key, task_id, seq);
            CREATE TABLE IF NOT EXISTS public.shopno_agent_histories (
                user_key TEXT PRIMARY KEY,
                history JSONB NOT NULL DEFAULT '[]'::jsonb,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
            );
            CREATE TABLE IF NOT EXISTS public.shopno_agent_browser_configs (
                user_key TEXT PRIMARY KEY,
                config JSONB NOT NULL,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
            );
        """)
        await self.pool.execute(
            "DELETE FROM public.shopno_agent_task_sessions WHERE started_at < now() - ($1::text || ' days')::interval",
            str(RETENTION_DAYS),
        )
        await self.pool.execute(
            "DELETE FROM public.shopno_agent_histories WHERE updated_at < now() - ($1::text || ' days')::interval",
            str(RETENTION_DAYS),
        )

    async def begin_task(self, user: str, task_id: str) -> None:
        key = _user_key(user)
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute(
                    """INSERT INTO public.shopno_agent_task_sessions(task_id,user_key,status)
                       VALUES($1,$2,'running') ON CONFLICT(task_id) DO UPDATE
                       SET user_key=EXCLUDED.user_key,status='running',started_at=now(),finished_at=NULL""",
                    task_id, key,
                )
                await conn.execute(
                    """DELETE FROM public.shopno_agent_task_sessions
                       WHERE user_key=$1 AND task_id IN (
                         SELECT task_id FROM public.shopno_agent_task_sessions
                         WHERE user_key=$1 ORDER BY started_at DESC
                         OFFSET $2
                       )""",
                    key, MAX_TASKS_PER_USER,
                )
                await conn.execute(
                    "DELETE FROM public.shopno_agent_task_sessions WHERE started_at < now() - ($1::text || ' days')::interval",
                    str(RETENTION_DAYS),
                )

    async def append_event(self, user: str, task_id: str, event: dict, status: str, finished_at: float | None) -> None:
        key = _user_key(user)
        payload = json.dumps(_redact_event(event), ensure_ascii=False)
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute(
                    "INSERT INTO public.shopno_agent_task_events(task_id,user_key,event) VALUES($1,$2,$3::jsonb)",
                    task_id, key, payload,
                )
                await conn.execute(
                    """DELETE FROM public.shopno_agent_task_events
                       WHERE user_key=$1 AND task_id=$2 AND seq NOT IN (
                         SELECT seq FROM public.shopno_agent_task_events
                         WHERE user_key=$1 AND task_id=$2 ORDER BY seq DESC LIMIT $3
                       )""",
                    key, task_id, MAX_EVENTS,
                )
                await conn.execute(
                    """UPDATE public.shopno_agent_task_sessions
                       SET status=$3, finished_at=$4
                       WHERE user_key=$1 AND task_id=$2""",
                    key, task_id, status, finished_at,
                )

    async def latest_task(self, user: str):
        return await self.pool.fetchrow(
            """SELECT task_id,status,finished_at FROM public.shopno_agent_task_sessions
               WHERE user_key=$1 AND started_at >= now() - interval '7 days'
               ORDER BY started_at DESC LIMIT 1""",
            _user_key(user),
        )

    async def task_events(self, user: str, task_id: str) -> list[dict]:
        rows = await self.pool.fetch(
            """SELECT event FROM public.shopno_agent_task_events
               WHERE user_key=$1 AND task_id=$2 ORDER BY seq ASC""",
            _user_key(user), task_id,
        )
        events = []
        for row in rows:
            value = row["event"]
            if isinstance(value, str):
                try:
                    value = json.loads(value)
                except json.JSONDecodeError:
                    continue
            if isinstance(value, dict):
                events.append(value)
        return events

    async def save_history(self, user: str, history: list) -> None:
        await self.pool.execute(
            """INSERT INTO public.shopno_agent_histories(user_key,history,updated_at)
               VALUES($1,$2::jsonb,now())
               ON CONFLICT(user_key) DO UPDATE SET history=EXCLUDED.history,updated_at=now()""",
            _user_key(user), json.dumps(_redact_history(history), ensure_ascii=False),
        )

    async def load_history(self, user: str) -> list:
        row = await self.pool.fetchrow(
            """SELECT history FROM public.shopno_agent_histories
               WHERE user_key=$1 AND updated_at >= now() - interval '7 days'""",
            _user_key(user),
        )
        if not row:
            return []
        value = row["history"]
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                return []
        return value if isinstance(value, list) else []

    async def save_browser_config(self, user: str, config: dict) -> None:
        await self.pool.execute(
            """INSERT INTO public.shopno_agent_browser_configs(user_key,config,updated_at)
               VALUES($1,$2::jsonb,now())
               ON CONFLICT(user_key) DO UPDATE SET config=EXCLUDED.config,updated_at=now()""",
            _user_key(user), json.dumps(config, ensure_ascii=False),
        )

    async def load_browser_config(self, user: str) -> dict | None:
        row = await self.pool.fetchrow(
            "SELECT config FROM public.shopno_agent_browser_configs WHERE user_key=$1",
            _user_key(user),
        )
        if not row:
            return None
        value = row["config"]
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                return None
        return value if isinstance(value, dict) else None


class TaskSink:
    """WebSocket-like event sink with bounded memory and durable PostgreSQL replay."""

    def __init__(self, user: str, store: TaskStore | None = None):
        self.user = user
        self.store = store
        self.events: list[dict] = []
        self.watchers: set = set()
        self.inbox: asyncio.Queue = asyncio.Queue()
        self.status = "running"
        self.task: asyncio.Task | None = None
        self.finished_at: float | None = None
        self.task_id = str(uuid.uuid4())
        self.persistence_error = False

    async def _persist(self, data: dict) -> None:
        if self.store is None:
            return
        try:
            await self.store.append_event(self.user, self.task_id, data, self.status, self.finished_at)
        except Exception:
            self.persistence_error = True

    async def send_json(self, data: dict):
        data = dict(data)
        if data.get("type") == "screenshot":
            for event in self.events:
                if event.get("type") == "screenshot":
                    event["image"] = None
        self.events.append(data)
        if len(self.events) > MAX_EVENTS:
            del self.events[: len(self.events) - MAX_EVENTS]
        await self._persist(data)
        for watcher in list(self.watchers):
            try:
                await watcher.send_json(data)
            except Exception:
                self.watchers.discard(watcher)

    async def receive_json(self):
        return await self.inbox.get()

    async def attach(self, ws):
        for event in list(self.events):
            if event.get("type") == "screenshot" and event.get("image") is None:
                continue
            await ws.send_json(event)
        self.watchers.add(ws)

    def detach(self, ws):
        self.watchers.discard(ws)

    @classmethod
    async def restore(cls, user: str, store: TaskStore | None):
        if store is None:
            return None
        try:
            task = await store.latest_task(user)
            if not task:
                return None
            sink = cls(user, store=store)
            sink.task_id = str(task["task_id"])
            sink.status = str(task["status"])
            sink.finished_at = float(task["finished_at"]) if task["finished_at"] is not None else None
            sink.events = await store.task_events(user, sink.task_id)
            if sink.status == "running":
                sink.status = "interrupted"
                sink.finished_at = time.time()
                await sink.send_json({
                    "type": "error",
                    "text": "The Agent Service restarted before this task finished. Saved progress is available, but execution was not resumed.",
                })
                await sink.send_json({"type": "done"})
            return sink
        except Exception:
            return None
