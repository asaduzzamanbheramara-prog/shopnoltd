import json
import unittest

from tasks import TaskSink, TaskStore
from tasks import STATE_TTL_SECONDS


class FakeRedis:
    def __init__(self):
        self.values = {}
        self.lists = {}
        self.hashes = {}
        self.ttls = {}

    async def set(self, key, value, ex=None):
        self.values[key] = value
        if ex is not None:
            self.ttls[key] = ex

    async def delete(self, *keys):
        for key in keys:
            self.values.pop(key, None)
            self.lists.pop(key, None)
            self.hashes.pop(key, None)
            self.ttls.pop(key, None)

    async def get(self, key):
        return self.values.get(key)

    async def rpush(self, key, value):
        self.lists.setdefault(key, []).append(value)

    async def ltrim(self, key, start, end):
        items = self.lists.get(key, [])
        self.lists[key] = items[start:] if end == -1 else items[start:end + 1]

    async def lrange(self, key, start, end):
        items = self.lists.get(key, [])
        return items[start:] if end == -1 else items[start:end + 1]

    async def hset(self, key, mapping):
        self.hashes.setdefault(key, {}).update(mapping)

    async def hgetall(self, key):
        return dict(self.hashes.get(key, {}))

    async def expire(self, key, seconds):
        self.ttls[key] = seconds
        return True


class TaskStoreTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.redis = FakeRedis()
        self.store = TaskStore(self.redis)

    async def test_begin_task_clears_previous_task_events(self):
        sink = TaskSink("user-a", store=self.store)
        await sink.send_json({"type": "text", "text": "old task"})
        await self.store.begin_task("user-a", "new-task")
        restored = await TaskSink.restore("user-a", self.store)
        self.assertEqual(restored.status, "interrupted")
        self.assertEqual(restored.task_id, "new-task")
        self.assertTrue(any(event.get("type") == "error" for event in restored.events))

    async def test_history_and_browser_config_are_scoped_and_restored(self):
        await self.store.save_history("user-a", [{"role": "user", "content": "hello"}])
        await self.store.save_browser_config("user-a", {"locale": "en-US"})
        self.assertEqual(await self.store.load_history("user-a"), [{"role": "user", "content": "hello"}])
        self.assertEqual(await self.store.load_browser_config("user-a"), {"locale": "en-US"})
        self.assertEqual(await self.store.load_history("user-b"), [])
        self.assertEqual(self.redis.ttls[self.store._key("user-a") + ":history"], STATE_TTL_SECONDS)
        self.assertEqual(self.redis.ttls[self.store._key("user-a") + ":browser_config"], STATE_TTL_SECONDS)

    async def test_history_checkpoints_keep_latest_partial_task_progress(self):
        # Agent execution checkpoints history after each user, assistant, and
        # tool message so a process restart does not depend on task completion.
        await self.store.save_history("user-a", [{"role": "user", "content": "start"}])
        await self.store.save_history("user-a", [
            {"role": "user", "content": "start"},
            {"role": "assistant", "content": "working"},
            {"role": "tool", "content": "partial result"},
        ])
        self.assertEqual(
            await self.store.load_history("user-a"),
            [
                {"role": "user", "content": "start"},
                {"role": "assistant", "content": "working"},
                {"role": "tool", "content": "partial result"},
            ],
        )
        self.assertEqual(self.redis.ttls[self.store._key("user-a") + ":history"], STATE_TTL_SECONDS)

    async def test_task_events_restore_after_service_restart(self):
        sink = TaskSink("user-a", store=self.store)
        await sink.send_json({"type": "plan", "steps": [{"title": "Inspect", "status": "running"}]})
        await sink.send_json({"type": "screenshot", "image": "data:image/png;base64,abc"})
        await sink.send_json({"type": "text", "text": "Page inspected"})

        restored = await TaskSink.restore("user-a", self.store)
        self.assertIsNotNone(restored)
        self.assertEqual(restored.status, "interrupted")
        self.assertTrue(any(event.get("type") == "plan" for event in restored.events))
        self.assertTrue(any(event.get("type") == "error" and "restarted" in event.get("text", "") for event in restored.events))
        self.assertFalse(any(event.get("type") == "screenshot" and event.get("image") for event in restored.events))
        self.assertNotIn(sink.key + ":screenshot", self.redis.values)
        self.assertEqual(self.redis.ttls[sink.key + ":events"], STATE_TTL_SECONDS)
        self.assertEqual(self.redis.ttls[sink.key + ":meta"], STATE_TTL_SECONDS)

    async def test_completed_task_restores_as_done(self):
        sink = TaskSink("user-a", store=self.store)
        sink.status = "done"
        sink.finished_at = 123.0
        await sink.send_json({"type": "done"})
        restored = await TaskSink.restore("user-a", self.store)
        self.assertEqual(restored.status, "done")
        self.assertEqual(restored.finished_at, 123.0)

    async def test_event_history_is_bounded(self):
        sink = TaskSink("user-a", store=self.store)
        for index in range(2005):
            await sink.send_json({"type": "text", "text": str(index)})
        self.assertEqual(len(sink.events), 2000)
        self.assertEqual(len(self.redis.lists[sink.key + ":events"]), 2000)


if __name__ == "__main__":
    unittest.main()
