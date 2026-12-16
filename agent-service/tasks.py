import asyncio
import hashlib
import json
import time
import uuid

MAX_EVENTS = 2000
STATE_TTL_SECONDS = 30 * 24 * 60 * 60


def _user_key(user: str) -> str:
    digest = hashlib.sha256(user.encode("utf-8")).hexdigest()
    return f"shopno:agent:v1:{digest}"


class TaskStore:
    """Redis-backed, per-user task history with bounded retention."""

    def __init__(self, redis):
        self.redis = redis

    def _key(self, user: str) -> str:
        return _user_key(user)

    async def begin_task(self, user: str, task_id: str) -> None:
        key = self._key(user)
        await self.redis.delete(key + ":events", key + ":meta", key + ":screenshot")
        await self.redis.hset(key + ":meta", mapping={"status": "running", "finished_at": "", "task_id": task_id})
        await self.redis.expire(key + ":meta", STATE_TTL_SECONDS)

    async def save_history(self, user: str, history: list) -> None:
        await self.redis.set(
            self._key(user) + ":history",
            json.dumps(history[-40:], ensure_ascii=False),
            ex=STATE_TTL_SECONDS,
        )

    async def load_history(self, user: str) -> list:
        raw = await self.redis.get(self._key(user) + ":history")
        if not raw:
            return []
        try:
            value = json.loads(raw)
        except (TypeError, json.JSONDecodeError):
            return []
        return value if isinstance(value, list) else []

    async def save_browser_config(self, user: str, config: dict) -> None:
        await self.redis.set(
            self._key(user) + ":browser_config",
            json.dumps(config, ensure_ascii=False),
            ex=STATE_TTL_SECONDS,
        )

    async def load_browser_config(self, user: str) -> dict | None:
        raw = await self.redis.get(self._key(user) + ":browser_config")
        if not raw:
            return None
        try:
            value = json.loads(raw)
        except (TypeError, json.JSONDecodeError):
            return None
        return value if isinstance(value, dict) else None


class TaskSink:
    """WebSocket-like event sink with bounded in-memory and durable Redis replay."""

    def __init__(self, user: str, store: TaskStore | None = None):
        self.user = user
        self.store = store
        self.key = _user_key(user)
        self.events: list[dict] = []
        self.watchers: set = set()
        self.inbox: asyncio.Queue = asyncio.Queue()
        self.status = "running"          # running | done | interrupted
        self.task: asyncio.Task | None = None
        self.finished_at: float | None = None
        self.task_id = str(uuid.uuid4())
        self.persistence_error = False

    async def _persist(self, data: dict) -> None:
        if self.store is None:
            return
        try:
            event = dict(data)
            if event.get("type") == "screenshot":
                image = event.get("image")
                if image:
                    await self.store.redis.set(
                        self.key + ":screenshot",
                        json.dumps(event, ensure_ascii=False),
                        ex=STATE_TTL_SECONDS,
                    )
                event["image"] = None
            await self.store.redis.rpush(
                self.key + ":events",
                json.dumps(event, ensure_ascii=False),
            )
            await self.store.redis.ltrim(self.key + ":events", -MAX_EVENTS, -1)
            await self.store.redis.hset(
                self.key + ":meta",
                mapping={
                    "status": self.status,
                    "finished_at": "" if self.finished_at is None else str(self.finished_at),
                    "task_id": self.task_id,
                },
            )
            for suffix in (":events", ":meta"):
                await self.store.redis.expire(self.key + suffix, STATE_TTL_SECONDS)
        except Exception:
            # Keep the live task usable if Redis is temporarily unavailable; status
            # is surfaced to the UI so the user is not misled about durability.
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
        key = _user_key(user)
        try:
            raw_events = await store.redis.lrange(key + ":events", 0, -1)
            meta = await store.redis.hgetall(key + ":meta")
            if not raw_events and not meta:
                return None
            sink = cls(user, store=store)
            sink.key = key
            for raw in raw_events:
                try:
                    event = json.loads(raw)
                except (TypeError, json.JSONDecodeError):
                    continue
                if isinstance(event, dict):
                    sink.events.append(event)
            screenshot = await store.redis.get(key + ":screenshot")
            if screenshot:
                try:
                    latest = json.loads(screenshot)
                    if isinstance(latest, dict):
                        sink.events.append(latest)
                except (TypeError, json.JSONDecodeError):
                    pass
            sink.task_id = str(meta.get("task_id") or sink.task_id)
            sink.finished_at = float(meta["finished_at"]) if meta.get("finished_at") else None
            saved_status = str(meta.get("status") or "done")
            if saved_status == "running":
                sink.status = "interrupted"
                sink.finished_at = time.time()
                await sink.send_json({
                    "type": "error",
                    "text": "The Agent Service restarted before this task finished. Its saved progress is available, but execution was not resumed.",
                })
                await sink.send_json({"type": "done"})
                sink.status = "interrupted"
                await sink._persist({"type": "state", "status": "interrupted"})
            else:
                sink.status = saved_status if saved_status in {"done", "interrupted"} else "done"
            return sink
        except Exception:
            return None
