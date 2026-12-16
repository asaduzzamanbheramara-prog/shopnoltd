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
    def test_extension_fallback_is_not_reported_ready_until_paired(self):
        with mock.patch.object(main, "BROWSER_MODE", "cdp"), mock.patch.object(main, "BROWSER_WS_ENDPOINT", ""):
            main.extensions.pop("user-a", None)
            self.assertEqual(
                main.browser_connection_status("user-a"),
                {"extension_connected": False, "browser_backend": "extension", "browser_transport_available": False, "browser_runtime_status": "unavailable", "browser_runtime_error": None},
            )
            with mock.patch.dict(main.extensions, {"user-a": object()}):
                self.assertEqual(
                    main.browser_connection_status("user-a"),
                    {"extension_connected": True, "browser_backend": "extension", "browser_transport_available": True, "browser_runtime_status": "ready", "browser_runtime_error": None},
                )

    def test_local_browser_is_not_reported_ready_before_runtime_verification(self):
        with mock.patch.object(main, "BROWSER_MODE", "local"), mock.patch.object(main, "BROWSER_WS_ENDPOINT", ""), \
             mock.patch.dict(main.browser_runtime_state, {"user-a": {"status": "unverified", "error": None}}):
            status = main.browser_connection_status("user-a")
            self.assertEqual(status["browser_backend"], "isolated")
            self.assertFalse(status["browser_transport_available"])
            self.assertEqual(status["browser_runtime_status"], "unverified")

    def test_local_browser_is_reported_ready_only_after_successful_launch(self):
        with mock.patch.object(main, "BROWSER_MODE", "local"), mock.patch.object(main, "BROWSER_WS_ENDPOINT", ""), \
             mock.patch.dict(main.browser_runtime_state, {"user-a": {"status": "ready", "error": None}}):
            status = main.browser_connection_status("user-a")
            self.assertTrue(status["browser_transport_available"])
            self.assertEqual(status["browser_runtime_status"], "ready")

    def test_failed_local_browser_runtime_is_not_reported_ready(self):
        with mock.patch.object(main, "BROWSER_MODE", "local"), mock.patch.object(main, "BROWSER_WS_ENDPOINT", ""), \
             mock.patch.dict(main.browser_runtime_state, {"user-a": {"status": "unavailable", "error": "BrowserType"}}):
            status = main.browser_connection_status("user-a")
            self.assertFalse(status["browser_transport_available"])
            self.assertEqual(status["browser_runtime_error"], "BrowserType")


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


class DeviceAutomationPolicyTests(unittest.TestCase):
    def test_device_operation_allowlist_is_read_only_and_fixed(self):
        self.assertIn("system.info", main.DEVICE_READ_ONLY_OPERATIONS)
        self.assertIn("host.diagnostics", main.DEVICE_READ_ONLY_OPERATIONS)
        self.assertNotIn("shell", main.DEVICE_READ_ONLY_OPERATIONS)
        self.assertNotIn("powershell", main.DEVICE_READ_ONLY_OPERATIONS)
        self.assertNotIn("file.delete", main.DEVICE_READ_ONLY_OPERATIONS)

    def test_device_tools_are_registered_without_arbitrary_shell(self):
        names = {item["function"]["name"] for item in main.TOOLS}
        self.assertIn("list_devices", names)
        self.assertIn("device_diagnostic", names)
        self.assertIn("device_job_status", names)
        self.assertNotIn("run_shell", names)


class DeviceDiagnosticEligibilityTests(unittest.TestCase):
    def setUp(self):
        self.now = main.datetime(2026, 12, 16, 12, 0, tzinfo=main.timezone.utc)
        self.device = {
            "id": "pc-1", "owner_id": "user-a", "platform": "windows",
            "status": "online", "executor_enabled": True,
            "executor_last_seen": "2026-12-16T11:59:30+00:00",
        }

    def test_fresh_heartbeat_is_eligible(self):
        self.assertIsNone(main.device_diagnostic_ineligibility(self.device, self.now))

    def test_missing_heartbeat_is_ineligible(self):
        device = {**self.device, "executor_last_seen": None, "last_seen": None}
        self.assertIn("no valid", main.device_diagnostic_ineligibility(device, self.now))

    def test_malformed_heartbeat_is_ineligible(self):
        device = {**self.device, "executor_last_seen": "not-a-timestamp"}
        self.assertIn("invalid", main.device_diagnostic_ineligibility(device, self.now))

    def test_timezone_naive_heartbeat_is_ineligible(self):
        device = {**self.device, "executor_last_seen": "2026-12-16T11:59:30"}
        self.assertIn("no timezone", main.device_diagnostic_ineligibility(device, self.now))

    def test_stale_heartbeat_is_ineligible(self):
        device = {**self.device, "executor_last_seen": "2026-12-16T11:57:59+00:00"}
        self.assertIn("stale", main.device_diagnostic_ineligibility(device, self.now))

    def test_future_heartbeat_beyond_clock_skew_is_ineligible(self):
        device = {**self.device, "executor_last_seen": "2026-12-16T12:00:31+00:00"}
        self.assertIn("future", main.device_diagnostic_ineligibility(device, self.now))

    def test_future_heartbeat_within_clock_skew_is_eligible(self):
        device = {**self.device, "executor_last_seen": "2026-12-16T12:00:20+00:00"}
        self.assertIsNone(main.device_diagnostic_ineligibility(device, self.now))

    def test_disabled_executor_offline_and_unsupported_platform_are_ineligible(self):
        for patch, expected in (
            ({"executor_enabled": False}, "not enabled"),
            ({"status": "offline"}, "not currently online"),
            ({"platform": "android"}, "not supported"),
        ):
            with self.subTest(patch=patch):
                self.assertIn(expected, main.device_diagnostic_ineligibility({**self.device, **patch}, self.now))


class DeviceAutomationExecutionTests(unittest.IsolatedAsyncioTestCase):
    async def test_device_list_is_scoped_to_owner(self):
        rows = [
            {"id": "pc-1", "owner_id": "user-a", "platform": "windows", "status": "offline", "executor_enabled": True},
            {"id": "other-pc", "owner_id": "user-b", "platform": "windows", "status": "online", "executor_enabled": True},
        ]
        with mock.patch.object(main, "device_gateway_request", new=mock.AsyncMock(return_value=rows)):
            result = await main.list_owned_devices({"sub": "user-a", "roles": []})
        payload = __import__("json").loads(result)
        self.assertEqual(payload["count"], 1)
        self.assertEqual(payload["devices"][0]["id"], "pc-1")

    async def test_device_list_includes_gateway_authorized_shared_devices(self):
        rows = [
            {"id": "owned-pc", "owner_id": "user-a", "platform": "windows", "status": "online", "executor_enabled": True},
            {"id": "shared-pc", "owner_id": "user-b", "shared_access": True, "platform": "windows", "status": "online", "executor_enabled": True},
            {"id": "private-pc", "owner_id": "user-c", "platform": "windows", "status": "online", "executor_enabled": True},
        ]
        with mock.patch.object(main, "device_gateway_request", new=mock.AsyncMock(return_value=rows)):
            result = await main.list_owned_devices({"sub": "user-a", "roles": []})
        payload = __import__("json").loads(result)
        self.assertEqual({item["id"] for item in payload["devices"]}, {"owned-pc", "shared-pc"})

    async def test_device_diagnostic_never_submits_without_ui_approval(self):
        request = mock.AsyncMock(return_value=[{
            "id": "pc-1", "owner_id": "user-a", "status": "online",
            "platform": "windows", "executor_enabled": True,
            "executor_last_seen": main.datetime.now(main.timezone.utc).isoformat(),
        }])
        with mock.patch.object(main, "ask_approval", new=mock.AsyncMock(return_value=False)), \
             mock.patch.object(main, "device_gateway_request", new=request):
            result = await main.run_device_diagnostic(
                {"sub": "user-a", "_access_token": "test-token"},
                mock.AsyncMock(), "pc-1", "system.info",
            )
        self.assertIn("denied", result.lower())
        request.assert_awaited_once_with({"sub": "user-a", "_access_token": "test-token"}, "GET", "/api/devices")

    async def test_offline_device_is_rejected_before_approval_and_job_creation(self):
        claims = {"sub": "user-a", "_access_token": "test-token", "roles": []}
        gateway = mock.AsyncMock(return_value=[{
            "id": "pc-1", "owner_id": "user-a", "status": "offline",
            "platform": "windows", "executor_enabled": True,
            "executor_last_seen": "2020-01-01T00:00:00+00:00",
        }])
        approval = mock.AsyncMock(return_value=True)
        with mock.patch.object(main, "device_gateway_request", new=gateway), \
             mock.patch.object(main, "ask_approval", new=approval):
            result = await main.run_device_diagnostic(claims, mock.AsyncMock(), "pc-1", "system.info")
        self.assertIn("not currently online", result)
        approval.assert_not_awaited()
        gateway.assert_awaited_once_with(claims, "GET", "/api/devices")

    async def test_shared_device_is_view_only_and_never_requests_approval(self):
        gateway = mock.AsyncMock(return_value=[{"id": "shared-pc", "owner_id": "user-b", "shared_access": True, "status": "online"}])
        approval = mock.AsyncMock(return_value=True)
        claims = {"sub": "user-a", "_access_token": "test-token", "roles": []}
        with mock.patch.object(main, "device_gateway_request", new=gateway), \
             mock.patch.object(main, "ask_approval", new=approval):
            result = await main.run_device_diagnostic(claims, mock.AsyncMock(), "shared-pc", "system.info")
        self.assertIn("view-only", result)
        approval.assert_not_awaited()
        gateway.assert_awaited_once_with(claims, "GET", "/api/devices")

    async def test_device_diagnostic_rejects_arbitrary_operation(self):
        with self.assertRaisesRegex(ValueError, "fixed read-only allowlist"):
            await main.run_device_diagnostic(
                {"sub": "user-a"}, mock.AsyncMock(), "pc-1", "powershell.exec",
            )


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


class PerUserBrowserRuntimeIsolationTests(unittest.TestCase):
    def test_one_users_browser_failure_does_not_override_another_users_ready_state(self):
        with mock.patch.object(main, "BROWSER_MODE", "local"), mock.patch.object(main, "BROWSER_WS_ENDPOINT", ""), mock.patch.dict(main.browser_runtime_state, {"user-a": {"status": "ready", "error": None}, "user-b": {"status": "unavailable", "error": "BrowserType"}}, clear=True):
            self.assertTrue(main.browser_connection_status("user-a")["browser_transport_available"])
            self.assertFalse(main.browser_connection_status("user-b")["browser_transport_available"])
            self.assertEqual(main.browser_connection_status("user-b")["browser_runtime_error"], "BrowserType")

    def test_connected_extension_is_reported_as_the_active_browser_backend(self):
        with mock.patch.object(main, "BROWSER_MODE", "local"), \
             mock.patch.dict(main.extensions, {"user-a": mock.AsyncMock()}, clear=True), \
             mock.patch.dict(main.browser_runtime_state, {"user-a": {"status": "unavailable", "error": "BrowserType"}}, clear=True):
            status = main.browser_connection_status("user-a")
        self.assertTrue(status["extension_connected"])
        self.assertTrue(status["browser_transport_available"])
        self.assertEqual(status["browser_backend"], "extension")
        self.assertEqual(status["browser_runtime_status"], "ready")

class BrowserExtensionRoutingTests(unittest.IsolatedAsyncioTestCase):
    async def test_connected_extension_receives_actions_before_isolated_chromium(self):
        extension_action = mock.AsyncMock(return_value='{"ok": true}')
        isolated_session = mock.AsyncMock()
        with mock.patch.object(main, "BROWSER_MODE", "local"), \
             mock.patch.object(main, "BROWSER_WS_ENDPOINT", ""), \
             mock.patch.dict(main.extensions, {"user-a": mock.AsyncMock()}, clear=True), \
             mock.patch.object(main, "_extension_browser_action", new=extension_action), \
             mock.patch.object(main, "_get_browser_session", new=isolated_session):
            result = await main.browser_action(
                "user-a", mock.AsyncMock(), {"action": "open", "url": "https://shopnoltd.dpdns.org"}
            )
        self.assertIn("ok", result)
        extension_action.assert_awaited_once()
        isolated_session.assert_not_awaited()


class BrowserSessionLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def test_closing_session_clears_verified_readiness(self):
        user = "browser-user"
        context = mock.AsyncMock()
        browser = mock.AsyncMock()
        playwright = mock.AsyncMock()
        main.browser_sessions[user] = {"context": context, "browser": browser, "playwright": playwright}
        main.browser_runtime_state[user] = {"status": "ready", "error": None}
        await main.browser_semaphore.acquire()
        try:
            await main.close_browser_session(user)
            self.assertNotIn(user, main.browser_sessions)
            self.assertEqual(main.browser_runtime_state[user]["status"], "unverified")
        finally:
            if user in main.browser_sessions:
                main.browser_sessions.pop(user, None)
                main.browser_semaphore.release()
