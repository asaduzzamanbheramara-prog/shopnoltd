import unittest

from extension_grants import consume_extension_grant, issue_extension_grant


class FakeRedis:
    def __init__(self):
        self.values = {}

    async def set(self, key, value, ex=None, nx=False):
        if nx and key in self.values:
            return None
        self.values[key] = value
        return True

    async def getdel(self, key):
        return self.values.pop(key, None)


class ExtensionGrantTests(unittest.IsolatedAsyncioTestCase):
    async def test_grant_is_single_use_and_owner_bound(self):
        redis = FakeRedis()
        grant = await issue_extension_grant(redis, "owner_123")
        self.assertGreaterEqual(len(grant), 40)
        self.assertEqual(await consume_extension_grant(redis, grant), "owner_123")
        with self.assertRaises(ValueError):
            await consume_extension_grant(redis, grant)

    async def test_raw_grant_is_not_used_as_redis_key(self):
        redis = FakeRedis()
        grant = await issue_extension_grant(redis, "owner")
        self.assertNotIn(grant, redis.values)
        self.assertEqual(len(redis.values), 1)

    async def test_invalid_subject_and_grant_are_rejected(self):
        redis = FakeRedis()
        with self.assertRaises(ValueError):
            await issue_extension_grant(redis, "../admin")
        with self.assertRaises(ValueError):
            await consume_extension_grant(redis, "short")

    async def test_expired_or_unknown_grant_is_rejected(self):
        with self.assertRaises(ValueError):
            await consume_extension_grant(FakeRedis(), "A" * 43)


if __name__ == "__main__":
    unittest.main()
