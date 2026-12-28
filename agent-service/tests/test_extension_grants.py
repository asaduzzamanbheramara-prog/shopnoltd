import asyncio
import unittest
from unittest.mock import patch

import extension_grants
from extension_grants import consume_extension_grant, issue_extension_grant


class FakeRedis:
    def __init__(self):
        self.values = {}

    async def set(self, key, value, ex, nx):
        if nx and key in self.values:
            return None
        self.values[key] = value
        return True

    async def getdel(self, key):
        return self.values.pop(key, None)

    async def ping(self):
        return True


class ExtensionGrantTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        extension_grants._GRANTS.clear()
        extension_grants._REDIS_CLIENT = None
        self.env = patch.object(extension_grants, "_REDIS_URL", "")
        self.env.start()
        self.addCleanup(self.env.stop)

    async def test_grant_is_owner_bound_and_single_use(self):
        grant = await issue_extension_grant("owner_123")
        self.assertEqual(await consume_extension_grant(grant), "owner_123")
        with self.assertRaises(ValueError):
            await consume_extension_grant(grant)

    async def test_invalid_subject_and_ttl_are_rejected(self):
        with self.assertRaises(ValueError):
            await issue_extension_grant("not an allowed subject")
        with self.assertRaises(ValueError):
            await issue_extension_grant("owner_123", ttl=61)

    async def test_malformed_grant_is_rejected(self):
        with self.assertRaises(ValueError):
            await consume_extension_grant("short")

    async def test_redis_backend_uses_ttl_and_atomic_getdel(self):
        fake = FakeRedis()
        with patch.object(extension_grants, "_REDIS_URL", "redis://test:6379"), patch.object(
            extension_grants, "_REDIS_CLIENT", fake
        ):
            grant = await issue_extension_grant("owner_redis", ttl=45)
            digest = extension_grants.hashlib.sha256(grant.encode("ascii")).hexdigest()
            key = f"shopno:extension-grant:{digest}"
            self.assertEqual(fake.values[key], "owner_redis")
            self.assertEqual(await consume_extension_grant(grant), "owner_redis")
            with self.assertRaises(ValueError):
                await consume_extension_grant(grant)

    async def test_redis_backend_does_not_fall_back_when_unavailable(self):
        class BrokenRedis(FakeRedis):
            async def set(self, *args, **kwargs):
                raise ConnectionError("Valkey unavailable")

        broken = BrokenRedis()
        with patch.object(extension_grants, "_REDIS_URL", "redis://test:6379"), patch.object(
            extension_grants, "_REDIS_CLIENT", broken
        ):
            with self.assertRaises(ConnectionError):
                await issue_extension_grant("owner_redis")
            self.assertEqual(extension_grants._GRANTS, {})

    async def test_redis_grant_redemption_is_single_consumer(self):
        fake = FakeRedis()
        with patch.object(extension_grants, "_REDIS_URL", "redis://test:6379"), patch.object(
            extension_grants, "_REDIS_CLIENT", fake
        ):
            grant = await issue_extension_grant("owner_once")
            results = await asyncio.gather(
                consume_extension_grant(grant),
                consume_extension_grant(grant),
                return_exceptions=True,
            )
            self.assertEqual(sum(value == "owner_once" for value in results), 1)
            self.assertEqual(sum(isinstance(value, ValueError) for value in results), 1)
