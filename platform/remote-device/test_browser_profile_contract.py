#!/usr/bin/env python3
"""Contract checks preventing browser profiles from being misrepresented as native agents."""
import ast
import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
MANIFEST = json.loads((ROOT / "platform-support.json").read_text(encoding="utf-8"))
COMPATIBILITY = (ROOT / "PLATFORM-COMPATIBILITY.md").read_text(encoding="utf-8")
DEVICES_UI = (REPO / "platform/web-portal/src/pages/Devices.jsx").read_text(encoding="utf-8")
INTEGRATION = (ROOT / "BROWSER-SESSION-INTEGRATION.md").read_text(encoding="utf-8")
GATEWAY = (ROOT / "gateway/app.py").read_text(encoding="utf-8")
GATEWAY_CONFIGMAP = (REPO / "k8s/services/remote-device/gateway-source-configmap.yaml").read_text(encoding="utf-8")
REGISTRY_CONFIGMAP = (REPO / "k8s/services/remote-device/registry-configmap-v4.yaml").read_text(encoding="utf-8")
LEGACY_UI = (REPO / "k8s/services/remote-device/ui-configmap-v2.yaml").read_text(encoding="utf-8")


def load_gateway_heartbeat_checker():
    """Compile the real gateway helper in isolation for deterministic unit tests."""
    tree = ast.parse(GATEWAY)
    function = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "executor_heartbeat_is_fresh"
    )
    isolated = ast.Module(
        body=[
            ast.ImportFrom(
                module="datetime",
                names=[ast.alias(name="datetime"), ast.alias(name="timezone")],
                level=0,
            ),
            function,
        ],
        type_ignores=[],
    )
    namespace = {}
    exec(compile(ast.fix_missing_locations(isolated), "<gateway-heartbeat-helper>", "exec"), namespace)
    return namespace["executor_heartbeat_is_fresh"]


class BrowserProfileContractTests(unittest.TestCase):
    def test_browser_profile_is_not_a_native_executor(self):
        browser = next(item for item in MANIFEST["platforms"] if item["id"] == "browser")
        self.assertEqual(browser["installer"]["status"], "presence_connector_candidate_requires_validation")
        self.assertEqual(browser["capabilities"]["browser_session"], "presence_only_candidate_requires_validation")
        self.assertEqual(browser["capabilities"]["native_agent"], "not_applicable")

    def test_compatibility_matrix_discloses_missing_extension(self):
        self.assertIn("| Browser | Authenticated browser profile + optional presence-only extension | 12-hour fixed session or renewable session while heartbeats continue (12-hour idle expiry); no tab, page, host, or remote-control access; candidate pending CI and browser E2E validation |", COMPATIBILITY)
        self.assertIn('session_mode = str(payload.get("session_mode") or "fixed").lower()', REGISTRY_CONFIGMAP)
        self.assertIn('if session.get("session_mode") == "renewable":', REGISTRY_CONFIGMAP)
        self.assertIn('body = await request.body()', GATEWAY)
        self.assertIn('body = await request.body()', GATEWAY_CONFIGMAP)

    def test_ui_does_not_offer_browser_auto_connect(self):
        self.assertIn("const supported = ['windows', 'linux', 'macos', 'android', 'termux'].includes(platform)", DEVICES_UI)
        self.assertIn("Browser profiles use a separate extension presence session; no host or tab control is granted.", DEVICES_UI)
        self.assertIn("onBrowserPair={createBrowserPairing}", DEVICES_UI)
        self.assertIn("browser_session_status", DEVICES_UI)
        self.assertIn("browserProfileOnly ? (device.browser_session_status", DEVICES_UI)
        self.assertIn("platform === 'browser' ? 'Register Profile' : 'Connect Device'", DEVICES_UI)
        self.assertIn("device.meshcentral_node_id && !mobile && !browserProfileOnly", DEVICES_UI)

    def test_connect_all_is_scoped_and_does_not_create_or_touch_unrelated_devices(self):
        self.assertIn("async function connectAllMyDevices()", DEVICES_UI)
        self.assertIn("const platformOf = d => String(d.platform || '').toLowerCase()", DEVICES_UI)
        self.assertIn("const pc1 = current.find(", DEVICES_UI)
        self.assertIn("const pc2 = current.find(", DEVICES_UI)
        self.assertIn("const linux = current.find(", DEVICES_UI)
        self.assertIn("const android = current.find(", DEVICES_UI)
        self.assertIn("const browser = current.find(", DEVICES_UI)
        self.assertIn("const render = current.find(", DEVICES_UI)
        self.assertIn("PC-1 Windows", DEVICES_UI)
        self.assertIn("PC-2 Windows", DEVICES_UI)
        self.assertIn("Ubuntu / WSL2", DEVICES_UI)
        self.assertIn("Realme 35 Android", DEVICES_UI)
        self.assertIn("ChatGPT Browser Agent", DEVICES_UI)
        self.assertIn("const nextNative = [pc1, linux, pc2, android].find(d => d && !(d.executor_enabled && d.status === 'online'))", DEVICES_UI)
        self.assertIn("device.executor_enabled ? 'Reconnect Agent' : 'Auto Connect'", DEVICES_UI)
        self.assertIn("Remote Desktop</button>", DEVICES_UI)
        self.assertIn("-ExecutionPolicy Bypass -File", DEVICES_UI)
        self.assertIn("One-time setup code prepared", DEVICES_UI)
        self.assertIn("<strong>Target device:</strong>", DEVICES_UI)
        self.assertIn("{enrollmentDevice.id}", DEVICES_UI)
        self.assertIn("Render: cloud service detected", DEVICES_UI)
        self.assertNotIn("request('/api/devices', { method: 'POST'", DEVICES_UI[DEVICES_UI.index("async function connectAllMyDevices()"):DEVICES_UI.index("async function addDevice(event)")])

    def test_browser_profiles_are_blocked_from_meshcentral_routes(self):
        message = "Browser profiles cannot use MeshCentral; browser-session integration is not implemented."
        self.assertGreaterEqual(GATEWAY.count(message), 3)
        self.assertGreaterEqual(GATEWAY_CONFIGMAP.count(message), 2)
        registry_message = "Browser profiles cannot be linked to MeshCentral; browser-session integration is not implemented."
        self.assertIn(registry_message, REGISTRY_CONFIGMAP)
        self.assertIn('if str(device.get("platform") or "").strip().lower() == "browser":', REGISTRY_CONFIGMAP)
        self.assertIn('d.browser_session_status==="connected"', LEGACY_UI)
        self.assertIn('Browser Session</span>', LEGACY_UI)
        self.assertIn('d.shared_access||mobile||browser', LEGACY_UI)
        self.assertIn('async function pairBrowser(id)', LEGACY_UI)
        self.assertIn('Unlimited while the extension is active', LEGACY_UI)
        self.assertIn('session_mode:sessionMode', LEGACY_UI)
        self.assertIn('async function revokeBrowserSession(id)', LEGACY_UI)

    def test_future_integration_requires_separate_auth_and_consent(self):
        self.assertIn("derive ownership from the verified identity", INTEGRATION)
        self.assertIn("explicit browser permissions", INTEGRATION)
        self.assertIn("must not inherit host shell", INTEGRATION)
        self.assertIn("cross-user access", INTEGRATION)

    def test_browser_session_extension_is_least_privilege(self):
        extension = ROOT / "browser-extension"
        manifest = json.loads((extension / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(set(manifest["permissions"]), {"storage", "alarms"})
        self.assertEqual(manifest["host_permissions"], ["https://devices.shopnoltd.dpdns.org/*"])
        self.assertNotIn("tabs", manifest["permissions"])
        self.assertNotIn("activeTab", manifest["permissions"])
        background = (extension / "background.js").read_text(encoding="utf-8")
        popup = (extension / "popup.js").read_text(encoding="utf-8")
        self.assertIn("/api/browser-session/heartbeat", background)
        self.assertIn("/api/browser-session/consume", popup)
        self.assertIn("async function clearSessionIfCurrent", background)
        self.assertIn("if (heartbeatInFlight) return;", background)
        self.assertIn("await clearSessionIfCurrent(deviceId, sessionToken);", background)
        self.assertIn("current.sessionToken !== sessionToken", background)
        self.assertIn('typeof data.sessionToken !== "string"', popup)
        self.assertIn('result.status !== "connected"', background)
        self.assertNotIn("executeScript", background + popup)

    def test_offline_enrolled_executor_can_be_repaired_without_resetting_device_identity(self):
        self.assertIn("def executor_heartbeat_is_fresh(device: dict", REGISTRY_CONFIGMAP)
        self.assertIn("return -30 <= age_seconds <= 120", REGISTRY_CONFIGMAP)
        self.assertGreaterEqual(REGISTRY_CONFIGMAP.count("if executor_heartbeat_is_fresh(device):"), 4)
        self.assertNotIn('detail="device is already enrolled"', GATEWAY)
        self.assertNotIn('detail="device is already enrolled"', GATEWAY_CONFIGMAP)
        self.assertIn('"executor_secret_hash": hashlib.sha256(raw_secret).hexdigest()', REGISTRY_CONFIGMAP)
        self.assertIn('"executor_auth_secret_hash": auth_key.hex()', REGISTRY_CONFIGMAP)

    def test_gateway_requires_fresh_executor_heartbeat_before_job_creation(self):
        for source in (GATEWAY, GATEWAY_CONFIGMAP):
            self.assertIn("def executor_heartbeat_is_fresh", source)
            self.assertIn('device.get("status") != "online"', source)
            self.assertIn("return -30 <= age_seconds <= 120", source)
            self.assertIn("device executor heartbeat is missing, stale, or invalid", source)
        self.assertLess(
            GATEWAY.index("if not executor_heartbeat_is_fresh(device):"),
            GATEWAY.index('"/api/control/jobs"'),
        )

    def test_automation_routes_check_device_before_registry_job_access(self):
        tree = ast.parse(GATEWAY)
        expected = {
            "create_device_automation_job": "POST",
            "get_device_automation_job": "GET",
        }
        functions = {
            node.name: node
            for node in tree.body
            if isinstance(node, ast.AsyncFunctionDef)
        }
        for name, method in expected.items():
            with self.subTest(route=name):
                route = functions[name]
                decorators = [
                    decorator
                    for decorator in route.decorator_list
                    if isinstance(decorator, ast.Call)
                ]
                self.assertTrue(
                    any(
                        isinstance(item.func, ast.Attribute)
                        and item.func.attr.lower() == method.lower()
                        and item.args
                        and isinstance(item.args[0], ast.Constant)
                        and "/api/devices/{device_id}/automation/jobs" in str(item.args[0].value)
                        for item in decorators
                    ),
                    f"{name} is not registered on the expected {method} route",
                )
                calls = [
                    node
                    for node in ast.walk(route)
                    if isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                ]
                guarded = [
                    node for node in calls
                    if node.func.id == "owned_executor_device"
                ]
                registry_calls = [
                    node for node in calls
                    if node.func.id == "registry_control_request"
                ]
                self.assertEqual(len(guarded), 1, f"{name} must call the ownership/heartbeat guard exactly once")
                self.assertTrue(registry_calls, f"{name} must access the registry")
                self.assertLess(
                    guarded[0].lineno,
                    min(node.lineno for node in registry_calls),
                    f"{name} must verify ownership and heartbeat before registry job access",
                )

    def test_gateway_heartbeat_helper_enforces_boundaries_at_runtime(self):
        checker = load_gateway_heartbeat_checker()
        now = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)

        def device_at(offset_seconds, **overrides):
            seen = (now + timedelta(seconds=offset_seconds)).isoformat()
            value = {"executor_enabled": True, "status": "online", "executor_last_seen": seen}
            value.update(overrides)
            return value

        self.assertTrue(checker(device_at(0), now))
        self.assertTrue(checker(device_at(-120), now))
        self.assertFalse(checker(device_at(-121), now))
        self.assertTrue(checker(device_at(30), now))
        self.assertFalse(checker(device_at(31), now))
        self.assertFalse(checker({"executor_enabled": True, "status": "online"}, now))
        self.assertFalse(checker(device_at(0, status="offline"), now))
        self.assertFalse(checker(device_at(0, executor_enabled=False), now))
        self.assertFalse(checker(device_at(0, executor_last_seen="not-a-timestamp"), now))
        self.assertFalse(checker(device_at(0, executor_last_seen="2026-12-16T12:00:00"), now))
        self.assertFalse(checker({"executor_enabled": True, "status": "online", "last_seen": now.isoformat()}, now))
        self.assertFalse(checker(device_at(0), datetime(2026, 12, 16, 12, 0)))

    def test_gateway_and_configmap_keep_the_same_heartbeat_guard(self):
        helper_source = "def executor_heartbeat_is_fresh"
        self.assertIn(helper_source, GATEWAY)
        self.assertIn(helper_source, GATEWAY_CONFIGMAP)
        self.assertIn("return -30 <= age_seconds <= 120", GATEWAY)
        self.assertIn("return -30 <= age_seconds <= 120", GATEWAY_CONFIGMAP)

    def test_gateway_exposes_browser_session_routes(self):
        self.assertIn("/api/devices/{device_id}/browser-session/pairing", GATEWAY)
        self.assertIn("/api/browser-session/consume", GATEWAY)
        self.assertIn("/api/browser-session/heartbeat", GATEWAY)
        self.assertIn("include_authorization=True", GATEWAY)
        self.assertIn("def consume_browser_session", REGISTRY_CONFIGMAP)
        self.assertIn("def browser_session_heartbeat", REGISTRY_CONFIGMAP)
        self.assertIn("browser_session_pairing", REGISTRY_CONFIGMAP)
        self.assertIn("browser_session_status", REGISTRY_CONFIGMAP)


if __name__ == "__main__":
    unittest.main()
