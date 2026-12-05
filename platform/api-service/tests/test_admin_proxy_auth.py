import asyncio
import unittest
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app.api.admin_proxy import current_token


class AdminProxyAuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials="test-token")

    def test_platform_admin_realm_role_is_accepted(self):
        claims = {"sub": "admin-user", "realm_roles": ["platform_admin"]}
        with patch("app.api.admin_proxy.verify_token", new=AsyncMock(return_value=claims)):
            result = asyncio.run(current_token(self.credentials))
        self.assertEqual(result, "test-token")

    def test_admin_realm_role_is_accepted(self):
        claims = {"sub": "admin-user", "realm_roles": ["admin"]}
        with patch("app.api.admin_proxy.verify_token", new=AsyncMock(return_value=claims)):
            result = asyncio.run(current_token(self.credentials))
        self.assertEqual(result, "test-token")

    def test_customer_role_is_forbidden(self):
        claims = {"sub": "customer", "realm_roles": ["customer"]}
        with patch("app.api.admin_proxy.verify_token", new=AsyncMock(return_value=claims)):
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(current_token(self.credentials))
        self.assertEqual(raised.exception.status_code, 403)

    def test_client_scoped_admin_role_cannot_grant_admin_access(self):
        claims = {
            "sub": "customer",
            "realm_roles": ["customer"],
            "roles": ["admin"],
        }
        with patch("app.api.admin_proxy.verify_token", new=AsyncMock(return_value=claims)):
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(current_token(self.credentials))
        self.assertEqual(raised.exception.status_code, 403)

    def test_invalid_token_is_unauthorized(self):
        with patch(
            "app.api.admin_proxy.verify_token",
            new=AsyncMock(side_effect=ValueError("invalid token")),
        ):
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(current_token(self.credentials))
        self.assertEqual(raised.exception.status_code, 401)


if __name__ == "__main__":
    unittest.main()
