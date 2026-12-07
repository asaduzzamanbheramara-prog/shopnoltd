import os
import tempfile
import unittest
from unittest import mock

import httpx

os.environ.setdefault("LITELLM_MASTER_KEY", "ci-only-not-a-real-key")
os.environ.setdefault("WORKSPACE", tempfile.mkdtemp(prefix="shopno-agent-tests-"))

import main


class AgentRouteTests(unittest.TestCase):
    def test_root_discovery_route_is_registered(self):
        routes = {getattr(route, "path", None) for route in main.app.routes}
        self.assertIn("/", routes)
        self.assertIn("/health", routes)
        self.assertIn("/ws/ui", routes)
        self.assertIn("/ws/ext", routes)


class BrowserArgumentTests(unittest.TestCase):
    def test_accepts_public_http_url(self):
        self.assertEqual(
            main.validate_public_http_url("https://example.com/path"),
            "https://example.com/path",
        )

    def test_rejects_localhost_and_private_networks(self):
        for url in (
            "http://localhost/",
            "http://127.0.0.1/",
            "http://10.0.0.5/",
            "http://192.168.1.10/",
            "http://service.shopno-apps.svc/",
            "file:///etc/passwd",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                main.validate_public_http_url(url)

    def test_requires_selector_for_wait_for(self):
        with self.assertRaisesRegex(ValueError, "selector required"):
            main.clean_browser_args({"action": "wait_for"})

    def test_accepts_wait_for_selector(self):
        self.assertEqual(
            main.clean_browser_args({"action": "wait_for", "selector": "#ready"}),
            {"action": "wait_for", "selector": "#ready"},
        )

    def test_rejects_unknown_browser_action(self):
        with self.assertRaisesRegex(ValueError, "unknown browser action"):
            main.clean_browser_args({"action": "download_all_secrets"})


class ModelFailoverTests(unittest.TestCase):
    def setUp(self):
        self.previous = dict(main.model_cooldowns)
        main.model_cooldowns.clear()

    def tearDown(self):
        main.model_cooldowns.clear()
        main.model_cooldowns.update(self.previous)

    def test_auto_candidates_include_only_explicit_free_models(self):
        catalog = [
            {"model_key": "provider:free-a", "free_tier": True},
            {"model_key": "provider:paid-b", "free_tier": False},
            {"model_key": "provider:unknown-c"},
        ]
        self.assertEqual(main.eligible_free_models(catalog, set(), now=100), ["provider:free-a"])

    def test_auto_candidates_skip_failed_and_cooling_models(self):
        main.model_cooldowns["provider:cooling"] = 200
        catalog = [
            {"model_key": "provider:failed", "free_tier": True},
            {"model_key": "provider:cooling", "free_tier": True},
            {"model_key": "provider:ready", "free_tier": True},
        ]
        self.assertEqual(main.eligible_free_models(catalog, {"provider:failed"}, now=100), ["provider:ready"])

    def test_quota_and_provider_outages_are_retryable(self):
        request = httpx.Request("POST", "https://provider.example/v1/chat/completions")
        for status in (402, 408, 425, 429, 500, 502, 503, 504):
            response = httpx.Response(status, request=request)
            error = httpx.HTTPStatusError("provider error", request=request, response=response)
            with self.subTest(status=status):
                self.assertTrue(main.is_retryable_model_error(error))

    def test_bad_request_and_auth_errors_are_not_retryable(self):
        request = httpx.Request("POST", "https://provider.example/v1/chat/completions")
        for status in (400, 401, 403, 404, 422):
            response = httpx.Response(status, request=request)
            error = httpx.HTTPStatusError("client error", request=request, response=response)
            with self.subTest(status=status):
                self.assertFalse(main.is_retryable_model_error(error))

    def test_network_timeout_is_retryable(self):
        self.assertTrue(main.is_retryable_model_error(httpx.TimeoutException("timeout")))


class ModelCatalogDiagnosticsTests(unittest.IsolatedAsyncioTestCase):
    def test_catalog_includes_only_gateway_allowed_aliases(self):
        payload = [
            {"model_name": "free-model", "provider_name": "Provider", "display_name": "Free model",
             "capabilities": {"free_tier": True}, "priority": 20},
            {"model_name": "paid-model", "provider_name": "Provider", "display_name": "Paid model",
             "capabilities": {"free_tier": False}, "priority": 10},
            {"model_name": "not-allowed", "provider_name": "Provider",
             "capabilities": {"free_tier": True}, "priority": 1},
        ]
        gateway = {"data": [{"id": "Provider:free-model"}, {"id": "Provider:paid-model"}]}

        catalog = main.build_model_catalog(payload, gateway)

        self.assertEqual([item["model_key"] for item in catalog],
                         ["Provider:paid-model", "Provider:free-model"])
        self.assertTrue(catalog[1]["free_tier"])
        self.assertFalse(catalog[0]["free_tier"])

    def test_empty_active_catalog_has_specific_diagnostic(self):
        with self.assertRaisesRegex(main.ModelCatalogError, "No active AI models"):
            main.build_model_catalog([], {"data": [{"id": "Provider:model"}]})

    def test_no_matching_gateway_alias_has_specific_diagnostic(self):
        payload = [{"model_name": "model", "provider_name": "Provider", "capabilities": {}}]
        with self.assertRaisesRegex(main.ModelCatalogError, "no matching model aliases"):
            main.build_model_catalog(payload, {"data": [{"id": "Different:model"}]})

    async def test_missing_access_token_is_not_reported_as_no_free_models(self):
        with self.assertRaisesRegex(main.ModelCatalogError, "sign-in session is missing"):
            await main.get_model_catalog({})


class WorkspaceIsolationTests(unittest.TestCase):
    def setUp(self):
        self.previous_workspace = main.WORKSPACE
        self.temp = tempfile.TemporaryDirectory()
        main.WORKSPACE = self.temp.name

    def tearDown(self):
        main.WORKSPACE = self.previous_workspace
        self.temp.cleanup()

    def test_user_workspaces_are_separate(self):
        a = main.user_path("user-a", "notes.txt")
        b = main.user_path("user-b", "notes.txt")
        self.assertNotEqual(a, b)
        self.assertTrue(a.startswith(os.path.join(self.temp.name, "user-a") + os.sep))
        self.assertTrue(b.startswith(os.path.join(self.temp.name, "user-b") + os.sep))

    def test_rejects_parent_traversal(self):
        with self.assertRaisesRegex(ValueError, "path escapes workspace"):
            main.user_path("user-a", "../../outside.txt")

    def test_rejects_symlink_escape(self):
        user_root = main.user_path("user-a", ".")
        outside = os.path.join(self.temp.name, "outside")
        os.makedirs(outside)
        os.symlink(outside, os.path.join(user_root, "escape"))
        with self.assertRaisesRegex(ValueError, "path escapes workspace"):
            main.user_path("user-a", "escape/secret.txt")


class WebSocketAuthenticationDisconnectTests(unittest.IsolatedAsyncioTestCase):
    async def test_disconnect_before_first_auth_message_is_handled_cleanly(self):
        class DisconnectedSocket:
            headers = {"origin": main.UI_ORIGINS[0]}

            def __init__(self):
                self.accepted = False
                self.close_called = False

            async def accept(self):
                self.accepted = True

            async def receive_json(self):
                raise main.WebSocketDisconnect(code=1005)

            async def close(self, code):
                self.close_called = True
                raise AssertionError("disconnected socket must not receive a close frame")

        ws = DisconnectedSocket()
        claims = await main.authenticate(ws, "ui")

        self.assertTrue(ws.accepted)
        self.assertIsNone(claims)
        self.assertFalse(ws.close_called)


    async def test_disconnect_while_sending_auth_confirmation_returns_none(self):
        class AuthenticatedSocket:
            headers = {"origin": main.UI_ORIGINS[0]}

            async def accept(self):
                pass

            async def receive_json(self):
                return {"type": "auth", "token": "test-token"}

            async def send_json(self, message):
                raise main.WebSocketDisconnect(code=1006)

        ws = AuthenticatedSocket()
        with mock.patch.object(
            main, "verify_token", new=mock.AsyncMock(return_value={"sub": "user-a"})
        ):
            claims = await main.authenticate(ws, "ui")

        self.assertIsNone(claims)


if __name__ == "__main__":
    unittest.main()


class RealmRoleExtractionTests(unittest.TestCase):
    def test_top_level_and_realm_access_roles_are_recognized(self):
        claims = {"roles": ["platform_admin"], "realm_access": {"roles": ["offline_access"]},
                  "resource_access": {"shopnoltd-web": {"roles": ["platform_admin"]}}}
        roles = set(claims.get("roles", []) or [])
        roles.update((claims.get("realm_access") or {}).get("roles", []) or [])
        self.assertEqual(roles, {"platform_admin", "offline_access"})

    def test_client_role_alone_does_not_grant_platform_admin(self):
        claims = {"resource_access": {"shopnoltd-web": {"roles": ["platform_admin"]}}}
        roles = set(claims.get("roles", []) or [])
        roles.update((claims.get("realm_access") or {}).get("roles", []) or [])
        self.assertNotIn("platform_admin", roles)


class AffmineAgentToolTests(unittest.IsolatedAsyncioTestCase):
    async def test_affmine_admin_tool_is_registered(self):
        tool = next(t for t in main.TOOLS if t["function"]["name"] == "affmine_admin")
        self.assertEqual(tool["function"]["parameters"]["properties"]["action"]["enum"], ["inspect", "sync"])

    async def test_affmine_tool_rejects_non_platform_admin(self):
        result = await main.affmine_admin_action({"roles": [], "_access_token": "unused"}, mock.AsyncMock(), "inspect")
        self.assertIn("platform_admin", result)

    async def test_affmine_tool_rejects_unknown_action(self):
        result = await main.affmine_admin_action({"roles": ["platform_admin"]}, mock.AsyncMock(), "activate")
        self.assertIn("Unsupported", result)


class AffmineInspectionRoutingTests(unittest.TestCase):
    def test_explicit_read_only_inspection_is_routed_to_tool(self):
        goal = "Inspect Affmine offers in Shopnoltd. Report total offers and incentive eligibility. Do not sync or activate anything."
        self.assertTrue(main.is_affmine_inspection_request(goal))

    def test_sync_request_is_not_misrouted_as_read_only(self):
        self.assertFalse(main.is_affmine_inspection_request("Sync Affmine campaigns now"))

    def test_summary_uses_api_payload_values(self):
        payload = '{"total_offers": 12, "statuses": {"draft": 12}, "incentive_enabled_count": 0}'
        summary = main.format_affmine_inspection(payload)
        self.assertIn("Total offers: 12", summary)
        self.assertIn("draft: 12", summary)
        self.assertIn("Incentive-enabled offers: 0", summary)
        self.assertIn("No sync", summary)
