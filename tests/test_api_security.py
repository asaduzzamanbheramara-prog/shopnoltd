import unittest
from unittest.mock import MagicMock, patch

import jwt
from fastapi import HTTPException

from app_platform.api import security


class AdminTokenSecurityTests(unittest.TestCase):
    @patch.object(security, "_jwks_client")
    def test_missing_token_is_rejected(self, jwks):
        with self.assertRaises(HTTPException) as raised:
            security.verify_admin_token("")
        self.assertEqual(raised.exception.status_code, 401)
        jwks.assert_not_called()

    @patch.object(security, "_jwks_client")
    def test_invalid_signature_or_claims_are_rejected(self, jwks):
        client = MagicMock()
        client.get_signing_key_from_jwt.return_value.key = "public-key"
        jwks.return_value = client
        with patch.object(security.jwt, "decode", side_effect=jwt.InvalidTokenError("bad signature")):
            with self.assertRaises(HTTPException) as raised:
                security.verify_admin_token("not-a-valid-token")
        self.assertEqual(raised.exception.status_code, 401)

    @patch.object(security, "_jwks_client")
    def test_non_admin_token_is_forbidden(self, jwks):
        client = MagicMock()
        client.get_signing_key_from_jwt.return_value.key = "public-key"
        jwks.return_value = client
        claims = {"sub": "user-1", "aud": ["api-service"], "roles": [], "realm_access": {"roles": ["customer"]}}
        with patch.object(security.jwt, "decode", return_value=claims):
            with self.assertRaises(HTTPException) as raised:
                security.verify_admin_token("valid-user-token")
        self.assertEqual(raised.exception.status_code, 403)

    @patch.object(security, "_jwks_client")
    def test_first_party_web_platform_admin_token_is_accepted(self, jwks):
        client = MagicMock()
        client.get_signing_key_from_jwt.return_value.key = "public-key"
        jwks.return_value = client
        claims = {
            "sub": "admin-web",
            "aud": ["account"],
            "azp": "shopnoltd-web",
            "roles": [],
            "realm_access": {"roles": ["platform_admin"]},
        }
        with patch.object(security.jwt, "decode", return_value=claims) as decode:
            result = security.verify_admin_token("valid-web-admin-token")
        self.assertEqual(result["sub"], "admin-web")
        self.assertEqual(decode.call_args.kwargs["issuer"], security.ISSUER)

    @patch.object(security, "_jwks_client")
    def test_account_audience_from_unknown_client_is_rejected(self, jwks):
        client = MagicMock()
        client.get_signing_key_from_jwt.return_value.key = "public-key"
        jwks.return_value = client
        claims = {
            "sub": "other-client",
            "aud": ["account"],
            "azp": "untrusted-client",
            "roles": [],
            "realm_access": {"roles": ["platform_admin"]},
        }
        with patch.object(security.jwt, "decode", return_value=claims):
            with self.assertRaises(HTTPException) as raised:
                security.verify_admin_token("invalid-client-token")
        self.assertEqual(raised.exception.status_code, 401)

    @patch.object(security, "_jwks_client")
    def test_platform_admin_token_is_accepted(self, jwks):
        client = MagicMock()
        client.get_signing_key_from_jwt.return_value.key = "public-key"
        jwks.return_value = client
        claims = {"sub": "admin-1", "aud": ["api-service"], "azp": "service-client", "roles": [], "realm_access": {"roles": ["platform_admin"]}}
        with patch.object(security.jwt, "decode", return_value=claims) as decode:
            result = security.verify_admin_token("valid-admin-token")
        self.assertEqual(result["sub"], "admin-1")
        decode.assert_called_once()
        self.assertIsNone(decode.call_args.kwargs["audience"])
        self.assertFalse(decode.call_args.kwargs["options"]["verify_aud"])
        self.assertEqual(decode.call_args.kwargs["issuer"], security.ISSUER)


if __name__ == "__main__":
    unittest.main()
