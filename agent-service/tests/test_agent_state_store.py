import json
import unittest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import agent_state_store


class FakeConnection:
    def __init__(self, fetch_value=None, execute_result="DELETE 0", execute_error=None):
        self.fetch_value = fetch_value
        self.execute_result = execute_result
        self.execute_error = execute_error
        self.executed = []
        self.fetched = []

    async def execute(self, query, *args):
        self.executed.append((query, args))
        if self.execute_error:
            raise self.execute_error
        return self.execute_result

    async def fetchval(self, query, *args):
        self.fetched.append((query, args))
        return self.fetch_value


class FakeAcquire:
    def __init__(self, connection):
        self.connection = connection

    async def __aenter__(self):
        return self.connection

    async def __aexit__(self, exc_type, exc, traceback):
        return False


class FakePool:
    def __init__(self, connection):
        self.connection = connection
        self.close = AsyncMock()

    def acquire(self):
        return FakeAcquire(self.connection)


class AgentStateStoreTests(unittest.IsolatedAsyncioTestCase):
    async def test_connect_requires_schema_and_uses_neon_tls(self):
        connection = FakeConnection()
        pool = FakePool(connection)
        with patch.object(agent_state_store.asyncpg, "create_pool", new=AsyncMock(return_value=pool)) as create_pool:
            store = agent_state_store.AgentStateStore(
                "postgresql://agent:secret@example.neon.tech/shopnoltd?sslmode=require&channel_binding=require"
            )
            await store.connect()

        kwargs = create_pool.await_args.kwargs
        self.assertEqual(kwargs["ssl"], "require")
        self.assertNotIn("sslmode", kwargs["dsn"])
        self.assertNotIn("channel_binding", kwargs["dsn"])
        self.assertIn("SELECT 1 FROM public.agent_user_state LIMIT 0", connection.executed[0][0])
        self.assertIsNotNone(store._pool)

    async def test_connect_fails_closed_and_closes_pool_when_schema_is_missing(self):
        connection = FakeConnection(execute_error=RuntimeError("relation missing"))
        pool = FakePool(connection)
        with patch.object(agent_state_store.asyncpg, "create_pool", new=AsyncMock(return_value=pool)):
            store = agent_state_store.AgentStateStore("postgresql://agent:secret@localhost/shopnoltd")
            with self.assertRaisesRegex(RuntimeError, "apply .*001_agent_user_state.sql"):
                await store.connect()
        pool.close.assert_awaited_once()
        self.assertIsNone(store._pool)

    async def test_get_is_scoped_by_user_and_state_kind_and_decodes_json(self):
        connection = FakeConnection(fetch_value='{"messages":[{"role":"user","content":"hello"}]}')
        store = agent_state_store.AgentStateStore("postgresql://agent:secret@localhost/shopnoltd")
        store._pool = FakePool(connection)

        result = await store.get("user-a", "history", [])

        self.assertEqual(result, {"messages": [{"role": "user", "content": "hello"}]})
        self.assertEqual(connection.fetched[0][1], ("user-a", "history"))

    async def test_get_returns_default_when_state_is_absent(self):
        connection = FakeConnection(fetch_value=None)
        store = agent_state_store.AgentStateStore("postgresql://agent:secret@localhost/shopnoltd")
        store._pool = FakePool(connection)
        default = []
        self.assertIs(await store.get("user-a", "history", default), default)

    async def test_put_serializes_payload_and_uses_user_and_kind_key(self):
        connection = FakeConnection()
        store = agent_state_store.AgentStateStore("postgresql://agent:secret@localhost/shopnoltd")
        store._pool = FakePool(connection)

        await store.put("user-a", "history", {"text": "বাংলা", "count": 2})

        query, args = connection.executed[0]
        self.assertIn("ON CONFLICT (user_id, state_kind)", query)
        self.assertEqual(args[0:2], ("user-a", "history"))
        self.assertEqual(json.loads(args[2]), {"text": "বাংলা", "count": 2})

    async def test_delete_user_removes_only_the_requested_user(self):
        connection = FakeConnection()
        store = agent_state_store.AgentStateStore("postgresql://agent:secret@localhost/shopnoltd")
        store._pool = FakePool(connection)

        await store.delete_user("user-a")

        query, args = connection.executed[0]
        self.assertEqual(query.strip(), "DELETE FROM public.agent_user_state WHERE user_id=$1")
        self.assertEqual(args, ("user-a",))

    async def test_retention_purge_requires_timezone_aware_cutoff(self):
        connection = FakeConnection(execute_result="DELETE 3")
        store = agent_state_store.AgentStateStore("postgresql://agent:secret@localhost/shopnoltd")
        store._pool = FakePool(connection)

        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            await store.purge_before(datetime(2026, 1, 1))
        self.assertEqual(connection.executed, [])

        cutoff = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.assertEqual(await store.purge_before(cutoff), 3)
        self.assertEqual(connection.executed[0][1], (cutoff,))

    async def test_store_methods_fail_when_not_connected(self):
        store = agent_state_store.AgentStateStore("postgresql://agent:secret@localhost/shopnoltd")
        with self.assertRaisesRegex(RuntimeError, "not connected"):
            await store.get("user-a", "history", [])
        with self.assertRaisesRegex(RuntimeError, "not connected"):
            await store.put("user-a", "history", [])
        with self.assertRaisesRegex(RuntimeError, "not connected"):
            await store.delete_user("user-a")
        with self.assertRaisesRegex(RuntimeError, "not connected"):
            await store.purge_before(datetime.now(timezone.utc))

    async def test_close_releases_pool_and_is_idempotent(self):
        connection = FakeConnection()
        pool = FakePool(connection)
        store = agent_state_store.AgentStateStore("postgresql://agent:secret@localhost/shopnoltd")
        store._pool = pool

        await store.close()
        await store.close()

        pool.close.assert_awaited_once()
        self.assertIsNone(store._pool)


if __name__ == "__main__":
    unittest.main()
