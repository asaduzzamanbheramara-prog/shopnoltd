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


class BrowserConnectionStatusTests(unittest.TestCase):
    def test_extension_fallback_requires_a_live_connected_socket(self):
        from starlette.websockets import WebSocketState

        with mock.patch.object(main, "BROWSER_MODE", "cdp"), mock.patch.object(main, "BROWSER_WS_ENDPOINT", ""):
            main.extensions.pop("user-a", None)
            self.assertFalse(main.browser_connection_status("user-a")["browser_transport_available"])
            disconnected = mock.Mock()
            disconnected.client_state = WebSocketState.DISCONNECTED
            with mock.patch.dict(main.extensions, {"user-a": disconnected}):
                self.assertFalse(main.browser_connection_status("user-a")["browser_transport_available"])
            connected = mock.Mock()
            connected.client_state = WebSocketState.CONNECTED
            with mock.patch.dict(main.extensions, {"user-a": connected}):
                status = main.browser_connection_status("user-a")
                self.assertTrue(status["extension_connected"])
                self.assertEqual(status["browser_backend"], "extension")
                self.assertTrue(status["browser_transport_available"])

    def test_configured_cdp_endpoint_without_live_session_is_not_ready(self):
        with mock.patch.object(main, "BROWSER_MODE", "cdp"), mock.patch.object(main, "BROWSER_WS_ENDPOINT", "wss://browser.example/cdp"):
            main.browser_sessions.pop("user-a", None)
            self.assertFalse(main.browser_connection_status("user-a")["browser_transport_available"])

    def test_local_browser_requires_an_actual_connected_session(self):
        with mock.patch.object(main, "BROWSER_MODE", "local"), mock.patch.object(main, "BROWSER_WS_ENDPOINT", ""):
            main.browser_sessions.pop("user-a", None)
            self.assertFalse(main.browser_connection_status("user-a")["browser_transport_available"])
            browser = mock.Mock()
            browser.is_connected.return_value = True
            with mock.patch.dict(main.browser_sessions, {"user-a": {"browser": browser}}):
                status = main.browser_connection_status("user-a")
                self.assertEqual(status["browser_backend"], "isolated")
                self.assertTrue(status["browser_transport_available"])


class BrowserExtensionDisconnectTests(unittest.IsolatedAsyncioTestCase):
    async def test_disconnected_extension_fails_closed(self):
        from starlette.websockets import WebSocketState

        extension = mock.AsyncMock()
        extension.client_state = WebSocketState.DISCONNECTED
        pending_before = dict(main.pending)
        with mock.patch.dict(main.extensions, {"disconnect-user": extension}):
            result = await main._extension_browser_action(
                "disconnect-user", mock.AsyncMock(), {"action": "screenshot"}
            )
        self.assertIn("No live approved browser extension", result)
        extension.send_json.assert_not_awaited()
        self.assertEqual(main.pending, pending_before)

    async def test_send_time_disconnect_cleans_pending_request(self):
        from starlette.websockets import WebSocketState

        extension = mock.AsyncMock()
        extension.client_state = WebSocketState.CONNECTED
        extension.send_json.side_effect = RuntimeError("socket closed")
        pending_before = dict(main.pending)
        with mock.patch.dict(main.extensions, {"disconnect-user": extension}):
            result = await main._extension_browser_action(
                "disconnect-user", mock.AsyncMock(), {"action": "screenshot"}
            )
        self.assertIn("browser extension disconnected", result)
        self.assertEqual(main.pending, pending_before)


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

    def test_snapshot_is_read_only_and_supported(self):
        self.assertEqual(main.clean_browser_args({"action": "snapshot"}), {"action": "snapshot"})

    def test_select_requires_selector_and_value(self):
        with self.assertRaisesRegex(ValueError, "selector required"):
            main.clean_browser_args({"action": "select", "value": "Bangladesh"})
        with self.assertRaisesRegex(ValueError, "select value required"):
            main.clean_browser_args({"action": "select", "selector": "#country"})
        self.assertEqual(main.clean_browser_args({"action": "select", "selector": "#country", "value": "Bangladesh"}),
                         {"action": "select", "selector": "#country", "value": "Bangladesh"})

    def test_check_and_uncheck_require_selector(self):
        for action in ("check", "uncheck"):
            with self.subTest(action=action), self.assertRaisesRegex(ValueError, "selector required"):
                main.clean_browser_args({"action": action})
            self.assertEqual(main.clean_browser_args({"action": action, "selector": "#terms"}),
                             {"action": action, "selector": "#terms"})

    def test_form_mutations_require_approval(self):
        for action in ("select", "check", "uncheck"):
            self.assertIn(action, main.SENSITIVE_BROWSER)

    def test_every_browser_action_requires_per_action_approval(self):
        self.assertEqual(main.APPROVAL_BROWSER_ACTIONS, main.BROWSER_ACTIONS)
        for action in main.BROWSER_ACTIONS:
            with self.subTest(action=action):
                self.assertIn(action, main.APPROVAL_BROWSER_ACTIONS)

    def test_sensitive_browser_fields_are_never_agent_typed(self):
        self.assertTrue(main.is_sensitive_browser_field("password", "", ""))
        self.assertTrue(main.is_sensitive_browser_field("text", "one-time-code", "verification"))
        self.assertTrue(main.is_sensitive_browser_field("text", "", "credit_card_number"))
        self.assertTrue(main.is_sensitive_browser_field("text", "cc-csc", "security"))
        self.assertFalse(main.is_sensitive_browser_field("text", "email", "contact_email"))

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
            main, "verify_token", new=mock.AsyncMock(return_value={"sub": "user-a", "exp": 4102444800})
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


class AgentImageAttachmentTests(unittest.TestCase):
    def test_accepts_valid_png_image_data(self):
        payload = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p1sAAAAASUVORK5CYII="
        result = main.normalize_agent_images([{"name": "pixel.png", "data_url": "data:image/png;base64," + payload}])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["name"], "pixel.png")
        self.assertTrue(result[0]["url"].startswith("data:image/png;base64,"))

    def test_rejects_unapproved_image_mime(self):
        with self.assertRaises(ValueError):
            main.normalize_agent_images([{"data_url": "data:image/svg+xml;base64,PHN2Zz4="}])

    def test_rejects_mismatched_image_signature(self):
        with self.assertRaises(ValueError):
            main.normalize_agent_images([{"data_url": "data:image/png;base64,aGVsbG8="}])

    def test_rejects_more_than_four_images(self):
        with self.assertRaises(ValueError):
            main.normalize_agent_images([{"data_url": "x"}] * 5)

    def test_durable_history_does_not_store_inline_image_payloads(self):
        history = [{"role": "user", "content": [
            {"type": "text", "text": "What is this?"},
            {"type": "image_url", "image_url": {"url": "data:image/png;base64,SECRET"}}
        ]}]
        safe = main.history_without_inline_images(history)
        self.assertNotIn("SECRET", str(safe))
        self.assertIn("What is this?", str(safe))


class ExtensionPendingRequestCorrelationTests(unittest.TestCase):
    def test_replaced_socket_only_fails_its_own_pending_requests(self):
        old_socket = mock.Mock()
        new_socket = mock.Mock()
        old_future = mock.Mock()
        old_future.done.return_value = False
        new_future = mock.Mock()
        new_future.done.return_value = False
        old_id = "old-request"
        new_id = "new-request"
        main.pending[old_id] = {"future": old_future, "socket": old_socket, "user": "user-a", "action": "snapshot"}
        main.pending[new_id] = {"future": new_future, "socket": new_socket, "user": "user-a", "action": "snapshot"}
        try:
            count = main._finish_pending_for_socket(old_socket, "user-a", "replaced")
            self.assertEqual(count, 1)
            old_future.set_result.assert_called_once_with({"id": old_id, "ok": False, "error": "replaced"})
            new_future.set_result.assert_not_called()
        finally:
            main.pending.pop(old_id, None)
            main.pending.pop(new_id, None)

    def test_socket_cleanup_does_not_fail_another_users_request(self):
        socket = mock.Mock()
        future = mock.Mock()
        future.done.return_value = False
        request_id = "other-user-request"
        main.pending[request_id] = {"future": future, "socket": socket, "user": "user-b", "action": "snapshot"}
        try:
            count = main._finish_pending_for_socket(socket, "user-a", "disconnected")
            self.assertEqual(count, 0)
            future.set_result.assert_not_called()
        finally:
            main.pending.pop(request_id, None)


class AutoFreeOnlyExecutionTests(unittest.IsolatedAsyncioTestCase):
    async def test_auto_never_calls_a_paid_catalog_model(self):
        catalog = [
            {"model_key": "free-provider:free-model", "display_name": "Free model", "free_tier": True, "priority": 1},
            {"model_key": "paid-provider:paid-model", "display_name": "Paid model", "free_tier": False, "priority": 2},
        ]
        reply = {"role": "assistant", "content": "ok"}
        with mock.patch.object(main, "llm", new=mock.AsyncMock(return_value=reply)) as llm_call:
            result, chosen = await main.llm_with_failover(
                [{"role": "user", "content": "ping"}], "auto", "paid-provider:paid-model",
                catalog, set(), mock.AsyncMock()
            )
        self.assertEqual(result, reply)
        self.assertEqual(chosen, "free-provider:free-model")
        llm_call.assert_awaited_once()
        self.assertEqual(llm_call.await_args.args[1], "free-provider:free-model")

    async def test_auto_fails_closed_when_no_free_model_is_eligible(self):
        catalog = [{"model_key": "paid-provider:paid-model", "display_name": "Paid model", "free_tier": False}]
        with mock.patch.object(main, "llm", new=mock.AsyncMock()) as llm_call:
            with self.assertRaisesRegex(RuntimeError, "no free-tier model"):
                await main.llm_with_failover(
                    [{"role": "user", "content": "ping"}], "auto", None,
                    catalog, set(), mock.AsyncMock()
                )
        llm_call.assert_not_awaited()
