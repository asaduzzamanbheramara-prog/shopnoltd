import os
import unittest
from unittest import mock

os.environ.setdefault("LITELLM_MASTER_KEY", "ci-only-not-a-real-key")
os.environ.setdefault("MCP_AUDIENCE", "shopno-agent-mcp")
os.environ.setdefault("MCP_REQUIRED_SCOPE", "shopno-agent:read")

import main
import mcp_bridge


class MCPBridgeTests(unittest.TestCase):
    def test_mcp_endpoint_is_mounted(self):
        routes = {getattr(route, "path", None) for route in main.app.routes}
        self.assertIn("/mcp", routes)

    def test_empty_audience_fails_closed(self):
        verifier = mcp_bridge.KeycloakMCPTokenVerifier()
        with mock.patch.object(mcp_bridge, "AUDIENCE", ""):
            import asyncio
            self.assertIsNone(asyncio.run(verifier.verify_token("not-a-token")))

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
