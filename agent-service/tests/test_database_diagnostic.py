import os
import unittest
from unittest import mock

from fastapi import HTTPException
from starlette.requests import Request

import main


def request_with_auth(value=None):
    headers = []
    if value is not None:
        headers.append((b"authorization", value.encode("latin-1")))
    return Request({"type": "http", "headers": headers, "method": "GET", "path": "/admin/diagnostics/database", "query_string": b""})


class DatabaseDiagnosticTests(unittest.IsolatedAsyncioTestCase):
    async def test_requires_bearer_token(self):
        with self.assertRaises(HTTPException) as raised:
            await main.admin_database_diagnostic(request_with_auth())
        self.assertEqual(raised.exception.status_code, 401)

    async def test_rejects_invalid_token(self):
        with mock.patch.object(main, "verify_token", new=mock.AsyncMock(side_effect=ValueError("bad token"))):
            with self.assertRaises(HTTPException) as raised:
                await main.admin_database_diagnostic(request_with_auth("Bearer invalid"))
        self.assertEqual(raised.exception.status_code, 401)

    async def test_rejects_non_admin_role(self):
        with mock.patch.object(main, "verify_token", new=mock.AsyncMock(return_value={"roles": ["user"]})):
            with self.assertRaises(HTTPException) as raised:
                await main.admin_database_diagnostic(request_with_auth("Bearer user-token"))
        self.assertEqual(raised.exception.status_code, 403)

    async def test_missing_database_url_fails_closed(self):
        with mock.patch.object(main, "verify_token", new=mock.AsyncMock(return_value={"roles": ["admin"]})):
            with mock.patch.dict(os.environ, {"DATABASE_URL": ""}):
                with self.assertRaises(HTTPException) as raised:
                    await main.admin_database_diagnostic(request_with_auth("Bearer admin-token"))
        self.assertEqual(raised.exception.status_code, 503)

    async def test_reads_only_database_identity_and_never_returns_connection_details(self):
        connection = mock.AsyncMock()
        connection.fetchrow.return_value = {
            "database_name": "shopnoltd_db",
            "server_version": "17.0",
        }
        database_url = "postgresql://private-user:private-password@ep-example.ap-southeast-1.aws.neon.tech/shopnoltd_db?sslmode=require&channel_binding=require"
        with mock.patch.object(main, "verify_token", new=mock.AsyncMock(return_value={"realm_access": {"roles": ["platform_admin"]}})):
            with mock.patch.dict(os.environ, {"DATABASE_URL": database_url}):
                with mock.patch.object(main.asyncpg, "connect", new=mock.AsyncMock(return_value=connection)) as connect:
                    result = await main.admin_database_diagnostic(request_with_auth("Bearer admin-token"))
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["database_name"], "shopnoltd_db")
        self.assertEqual(result["server_version"], "17.0")
        self.assertEqual(len(result["db_host_fingerprint"]), 16)
        serialized = str(result)
        self.assertNotIn("private-user", serialized)
        self.assertNotIn("private-password", serialized)
        self.assertNotIn("ep-example", serialized)
        self.assertEqual(connect.await_args.kwargs["ssl"], "require")
        self.assertNotIn("channel_binding", connect.await_args.kwargs["dsn"])
        connection.close.assert_awaited_once()

    async def test_database_failure_hides_connection_details(self):
        database_url = "postgresql://private-user:private-password@db.example.test/shopnoltd_db"
        with mock.patch.object(main, "verify_token", new=mock.AsyncMock(return_value={"roles": ["admin"]})):
            with mock.patch.dict(os.environ, {"DATABASE_URL": database_url}):
                with mock.patch.object(main.asyncpg, "connect", new=mock.AsyncMock(side_effect=RuntimeError("password leaked"))):
                    with self.assertRaises(HTTPException) as raised:
                        await main.admin_database_diagnostic(request_with_auth("Bearer admin-token"))
        self.assertEqual(raised.exception.status_code, 503)
        self.assertNotIn("password", raised.exception.detail)


if __name__ == "__main__":
    unittest.main()
