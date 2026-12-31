import asyncio
import unittest

from approval_lifecycle import ask_approval


class FakeSink:
    def __init__(self):
        self.sent = []
        self.inbox = asyncio.Queue()

    async def send_json(self, event):
        self.sent.append(dict(event))

    async def receive_json(self):
        return await self.inbox.get()


class ApprovalLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def test_matching_allow_is_acknowledged_by_exact_id(self):
        sink = FakeSink()
        task = asyncio.create_task(ask_approval(sink, "browser_action", {"action": "click"}, 1))
        await asyncio.sleep(0)
        approval = sink.sent[0]
        self.assertEqual(approval["type"], "approval")
        self.assertGreater(approval["expires_at"], 0)
        await sink.inbox.put({"type": "approval", "id": approval["id"], "approved": True})
        self.assertTrue(await task)
        self.assertEqual(sink.sent[-1], {
            "type": "approval_result", "id": approval["id"], "state": "allowed"
        })

    async def test_denial_is_acknowledged_and_never_allowed(self):
        sink = FakeSink()
        task = asyncio.create_task(ask_approval(sink, "browser_action", {"action": "type"}, 1))
        await asyncio.sleep(0)
        approval_id = sink.sent[0]["id"]
        await sink.inbox.put({"type": "approval", "id": approval_id, "approved": False})
        self.assertFalse(await task)
        self.assertEqual(sink.sent[-1]["state"], "denied")

    async def test_stale_id_is_ignored_until_matching_response_arrives(self):
        sink = FakeSink()
        task = asyncio.create_task(ask_approval(sink, "browser_action", {"action": "open"}, 1))
        await asyncio.sleep(0)
        approval_id = sink.sent[0]["id"]
        await sink.inbox.put({"type": "approval", "id": "stale-id", "approved": True})
        await sink.inbox.put({"type": "approval", "id": approval_id, "approved": True})
        self.assertTrue(await task)
        self.assertEqual(sink.sent[-1]["id"], approval_id)
        self.assertEqual(sink.sent[-1]["state"], "allowed")

    async def test_timeout_emits_expired_acknowledgement(self):
        sink = FakeSink()
        self.assertFalse(await ask_approval(sink, "browser_action", {"action": "open"}, 0.001))
        self.assertEqual(sink.sent[-1]["type"], "approval_result")
        self.assertEqual(sink.sent[-1]["state"], "expired")


if __name__ == "__main__":
    unittest.main()
