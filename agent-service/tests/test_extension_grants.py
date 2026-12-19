import unittest

from extension_grants import consume_extension_grant, issue_extension_grant


class ExtensionGrantTests(unittest.IsolatedAsyncioTestCase):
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
