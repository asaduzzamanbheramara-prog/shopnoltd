import hashlib
import unittest

from tasks import TaskSink, _redact_history, _user_key


class FakeTaskStore:
    def __init__(self):
        self.sessions = {}
        self.events = {}
        self.histories = {}
        self.configs = {}

    async def begin_task(self, user, task_id):
        key = _user_key(user)
        self.sessions[(key, task_id)] = {
            "task_id": task_id, "status": "running", "finished_at": None,
        }
        self.events[(key, task_id)] = []

    async def append_event(self, user, task_id, event, status, finished_at):
        key = _user_key(user)
        safe = dict(event)
        if safe.get("type") == "screenshot":
            safe["image"] = None
        self.events.setdefault((key, task_id), []).append(safe)
        self.sessions[(key, task_id)]["status"] = status
        self.sessions[(key, task_id)]["finished_at"] = finished_at

    async def latest_task(self, user):
        key = _user_key(user)
        rows = [v for (u, _), v in self.sessions.items() if u == key]
        return rows[-1] if rows else None

    async def task_events(self, user, task_id):
        return list(self.events.get((_user_key(user), task_id), []))

    async def save_history(self, user, history):
        self.histories[_user_key(user)] = _redact_history(history)

    async def load_history(self, user):
        return list(self.histories.get(_user_key(user), []))

    async def save_browser_config(self, user, config):
        self.configs[_user_key(user)] = dict(config)

    async def load_browser_config(self, user):
        return self.configs.get(_user_key(user))


class TaskPersistenceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.store = FakeTaskStore()

    async def test_task_events_restore_after_agent_restart(self):
        await self.store.begin_task("user-a", "task-a")
        sink = TaskSink("user-a", store=self.store)
        sink.task_id = "task-a"
        await sink.send_json({"type": "plan", "steps": [{"title": "Inspect", "status": "doing"}]})
        await sink.send_json({"type": "text", "text": "Progress saved"})

        restored = await TaskSink.restore("user-a", self.store)

        self.assertIsNotNone(restored)
        self.assertEqual(restored.status, "interrupted")
        self.assertTrue(any(event.get("type") == "plan" for event in restored.events))
        self.assertTrue(any(
            event.get("type") == "error" and "restarted" in event.get("text", "")
            for event in restored.events
        ))
        self.assertTrue(any(event.get("type") == "done" for event in restored.events))

    async def test_completed_task_result_is_retrievable(self):
        await self.store.begin_task("user-a", "task-done")
        sink = TaskSink("user-a", store=self.store)
        sink.task_id = "task-done"
        await sink.send_json({"type": "text", "text": "Final result"})
        sink.status = "done"
        sink.finished_at = 123.0
        await sink.send_json({"type": "done"})

        restored = await TaskSink.restore("user-a", self.store)

        self.assertEqual(restored.status, "done")
        self.assertTrue(any(event.get("text") == "Final result" for event in restored.events))

    async def test_screenshot_bytes_are_never_persisted(self):
        await self.store.begin_task("user-a", "task-image")
        sink = TaskSink("user-a", store=self.store)
        sink.task_id = "task-image"
        await sink.send_json({"type": "screenshot", "image": "data:image/png;base64,secret"})
        persisted = await self.store.task_events("user-a", "task-image")
        self.assertIsNone(persisted[0]["image"])
        self.assertEqual(sink.events[0]["image"], "data:image/png;base64,secret")

    async def test_user_data_is_isolated_by_hash(self):
        await self.store.begin_task("user-a", "task-a")
        sink = TaskSink("user-a", store=self.store)
        sink.task_id = "task-a"
        await sink.send_json({"type": "text", "text": "private"})
        self.assertIsNone(await TaskSink.restore("user-b", self.store))
        self.assertNotEqual(_user_key("user-a"), _user_key("user-b"))
        self.assertEqual(len(_user_key("user-a")), 64)

    async def test_history_and_browser_preferences_round_trip(self):
        await self.store.save_history("user-a", [
            {"role": "user", "content": [
                {"type": "text", "text": "Review this"},
                {"type": "image_url", "image_url": {"url": "data:image/png;base64,secret"}},
            ]}
        ])
        await self.store.save_browser_config("user-a", {"locale": "en_US"})
        history = await self.store.load_history("user-a")
        self.assertIn("omitted", history[0]["content"][1]["text"])
        self.assertEqual(await self.store.load_browser_config("user-a"), {"locale": "en_US"})
        self.assertEqual(await self.store.load_history("user-b"), [])


if __name__ == "__main__":
    unittest.main()
