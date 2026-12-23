import unittest
from unittest.mock import AsyncMock, patch

from app.core import security


class KeycloakAudienceTests(unittest.IsolatedAsyncioTestCase):
    async def verify_claims(self, claims):
        with (
            patch.object(security.jwt, "get_unverified_header", return_value={"kid": "key-1"}),
            patch.object(security, "_jwks", new=AsyncMock(return_value={"keys": [{"kid": "key-1", "alg": "RS256"}]})),
            patch.object(security.jwt, "decode", return_value=claims) as decode,
            patch.object(security.settings, "keycloak_issuer", "https://auth.example/realms/shopnoltd"),
            patch.object(security.settings, "keycloak_audience", "ai-platform"),
        ):
            result = await security.verify_token("test-token")
            decode.assert_called_once()
            self.assertEqual(decode.call_args.kwargs["issuer"], "https://auth.example/realms/shopnoltd")
            self.assertFalse(decode.call_args.kwargs["options"]["verify_aud"])
            return result

    async def test_explicit_ai_platform_audience_is_accepted(self):
        claims = {"sub": "service-user", "aud": ["ai-platform"], "azp": "ai-platform"}
        self.assertEqual(await self.verify_claims(claims), claims)

    async def test_shopnoltd_web_account_audience_is_accepted(self):
        for client in ("shopnoltd-web", "web-portal"):
            with self.subTest(client=client):
                claims = {"sub": "web-user", "aud": ["account"], "azp": client}
                self.assertEqual(await self.verify_claims(claims), claims)

    async def test_web_audience_requires_an_exact_trusted_client(self):
        claims = {"sub": "other-user", "aud": ["account"], "azp": "untrusted-client"}
        with self.assertRaisesRegex(ValueError, "not authorized"):
            await self.verify_claims(claims)

    async def test_unrelated_audience_is_rejected(self):
        claims = {"sub": "other-user", "aud": ["billing-service"], "azp": "shopnoltd-web"}
        with self.assertRaisesRegex(ValueError, "not authorized"):
            await self.verify_claims(claims)

    async def test_malformed_or_missing_audience_is_rejected(self):
        for audience in (None, 7, ["account", 7]):
            with self.subTest(audience=audience), self.assertRaisesRegex(ValueError, "malformed"):
                await self.verify_claims({"sub": "web-user", "aud": audience, "azp": "shopnoltd-web"})


if __name__ == "__main__":
    unittest.main()
