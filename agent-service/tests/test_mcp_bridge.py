import os
import sys
import unittest
from pathlib import Path
from unittest import mock

# Pytest may place only the tests directory on sys.path in CI; explicitly add
# the Agent service package root so its existing main.py module is importable.
SERVICE_ROOT = str(Path(__file__).resolve().parents[1])
if SERVICE_ROOT not in sys.path:
    sys.path.insert(0, SERVICE_ROOT)

os.environ.setdefault("LITELLM_MASTER_KEY", "ci-only-not-a-real-key")
os.environ.setdefault("MCP_AUDIENCE", "shopno-agent-mcp")
os.environ.setdefault("MCP_REQUIRED_SCOPE", "shopno-agent:read")
os.environ.setdefault("MCP_ALLOWED_CLIENT_IDS", "shopnoltd-mcp-test-client")

import main
import mcp_bridge


class MCPBridgeTests(unittest.TestCase):
    def test_mcp_endpoint_is_mounted(self):
        routes = {getattr(route, "path", None) for route in main.app.routes}
        self.assertIn("/mcp", routes)
        self.assertIn("/.well-known/oauth-protected-resource/mcp", routes)

    def test_slashless_mcp_url_redirects_to_canonical_https_resource(self):
        from fastapi.testclient import TestClient

        response = TestClient(main.app).get("/mcp", follow_redirects=False)
        self.assertEqual(response.status_code, 307)
        self.assertEqual(response.headers["location"], f"{mcp_bridge.RESOURCE_URL}/")
        self.assertTrue(response.headers["location"].startswith("https://"))

    def test_empty_audience_fails_closed(self):
        verifier = mcp_bridge.KeycloakMCPTokenVerifier()
        with mock.patch.object(mcp_bridge, "AUDIENCE", ""):
            import asyncio
            self.assertIsNone(asyncio.run(verifier.verify_token("not-a-token")))

    def test_missing_client_allowlist_fails_closed(self):
        import asyncio
        verifier = mcp_bridge.KeycloakMCPTokenVerifier()
        with mock.patch.object(mcp_bridge, "ALLOWED_CLIENT_IDS", frozenset()):
            self.assertIsNone(asyncio.run(verifier.verify_token("not-a-token")))

    def test_wrong_audience_or_issuer_is_rejected(self):
        import asyncio
        verifier = mcp_bridge.KeycloakMCPTokenVerifier()
        jwks = {"keys": [{"kid": "test-kid", "alg": "RS256"}]}
        for reason in ("audience mismatch", "issuer mismatch"):
            with (
                mock.patch.object(mcp_bridge, "AUDIENCE", "shopno-agent-mcp"),
                mock.patch.object(mcp_bridge, "ALLOWED_CLIENT_IDS", frozenset({"shopnoltd-mcp-test-client"})),
                mock.patch.object(mcp_bridge.agent, "_jwks", new=mock.AsyncMock(return_value=jwks)),
                mock.patch.object(mcp_bridge.jwt, "get_unverified_header", return_value={"kid": "test-kid"}),
                mock.patch.object(mcp_bridge.jwt, "decode", side_effect=mcp_bridge.JWTError(reason)),
            ):
                self.assertIsNone(asyncio.run(verifier.verify_token("invalid-issuer-or-audience-token")))

    def test_verifier_requires_dedicated_audience_and_read_scope(self):
        import asyncio
        verifier = mcp_bridge.KeycloakMCPTokenVerifier()
        jwks = {"keys": [{"kid": "test-kid", "alg": "RS256"}]}
        valid_claims = {
            "sub": "user-a",
            "exp": 2_000_000_000,
            "scope": "openid profile shopno-agent:read",
            "azp": "shopnoltd-mcp-test-client",
        }
        with (
            mock.patch.object(mcp_bridge, "AUDIENCE", "shopno-agent-mcp"),
            mock.patch.object(mcp_bridge, "ALLOWED_CLIENT_IDS", frozenset({"shopnoltd-mcp-test-client"})),
            mock.patch.object(mcp_bridge.agent, "_jwks", new=mock.AsyncMock(return_value=jwks)),
            mock.patch.object(mcp_bridge.jwt, "get_unverified_header", return_value={"kid": "test-kid"}),
            mock.patch.object(mcp_bridge.jwt, "decode", return_value=valid_claims) as decode,
        ):
            token = asyncio.run(verifier.verify_token("test-signed-token"))
            self.assertIsNotNone(token)
            self.assertEqual(token.subject, "user-a")
            self.assertIn("shopno-agent:read", token.scopes)
            decode.assert_called_once()
            self.assertEqual(decode.call_args.kwargs["audience"], "shopno-agent-mcp")

        for invalid_claims in (
            {**valid_claims, "azp": "shopnoltd-web"},
            {**valid_claims, "azp": None},
            {**valid_claims, "scope": "openid profile"},
            {**valid_claims, "scope": ["openid", "shopno-agent:read"]},
            {**valid_claims, "scope": {"shopno-agent:read": True}},
            {**valid_claims, "sub": None},
        ):
            with (
                mock.patch.object(mcp_bridge, "AUDIENCE", "shopno-agent-mcp"),
                mock.patch.object(mcp_bridge, "ALLOWED_CLIENT_IDS", frozenset({"shopnoltd-mcp-test-client"})),
                mock.patch.object(mcp_bridge.agent, "_jwks", new=mock.AsyncMock(return_value=jwks)),
                mock.patch.object(mcp_bridge.jwt, "get_unverified_header", return_value={"kid": "test-kid"}),
                mock.patch.object(mcp_bridge.jwt, "decode", return_value=invalid_claims),
            ):
                self.assertIsNone(asyncio.run(verifier.verify_token("invalid-claims-token")))

    def test_session_status_is_scoped_to_one_user(self):
        class Sink:
            status = "running"
            finished_at = 123.0

        main.sinks["subject-a"] = Sink()
        main.running.add("subject-a")
        main.extensions["subject-a"] = object()
        main.browser_sessions["subject-a"] = {"browser": object()}
        try:
            status = mcp_bridge.session_status("subject-a")
            self.assertTrue(status["active_task"])
            self.assertEqual(status["task_status"], "running")
            self.assertTrue(status["browser_extension_connected"])
            self.assertTrue(status["isolated_browser_session"])
            self.assertEqual(status["last_task_finished_at"], 123.0)

            other = mcp_bridge.session_status("subject-b")
            self.assertFalse(other["active_task"])
            self.assertFalse(other["browser_extension_connected"])
            self.assertFalse(other["isolated_browser_session"])
        finally:
            main.sinks.pop("subject-a", None)
            main.running.discard("subject-a")
            main.extensions.pop("subject-a", None)
            main.browser_sessions.pop("subject-a", None)


if __name__ == "__main__":
    unittest.main()
