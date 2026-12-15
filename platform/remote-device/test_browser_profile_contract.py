#!/usr/bin/env python3
"""Contract checks preventing browser profiles from being misrepresented as native agents."""
import base64
import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
MANIFEST = json.loads((ROOT / "platform-support.json").read_text(encoding="utf-8"))
COMPATIBILITY = (ROOT / "PLATFORM-COMPATIBILITY.md").read_text(encoding="utf-8")
DEVICES_UI = (REPO / "platform/web-portal/src/pages/Devices.jsx").read_text(encoding="utf-8")
INTEGRATION = (ROOT / "BROWSER-SESSION-INTEGRATION.md").read_text(encoding="utf-8")
AGENT_WORKSPACE = (REPO / "platform/web-portal/src/pages/AgentWorkspace.jsx").read_text(encoding="utf-8")
AUTOMATION_CENTER = (REPO / "platform/web-portal/src/pages/AutomationCenter.jsx").read_text(encoding="utf-8")
GATEWAY = (ROOT / "gateway/app.py").read_text(encoding="utf-8")
GATEWAY_CONFIGMAP = (REPO / "k8s/services/remote-device/gateway-source-configmap.yaml").read_text(encoding="utf-8")
REGISTRY_CONFIGMAP = (REPO / "k8s/services/remote-device/registry-configmap-v4.yaml").read_text(encoding="utf-8")
LEGACY_UI = (REPO / "k8s/services/remote-device/ui-configmap-v2.yaml").read_text(encoding="utf-8")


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
        self.assertIn("const nextNative = [linux, pc2, android, pc1].find(d => d && !(d.executor_enabled && d.status === 'online'))", DEVICES_UI)
        self.assertIn("One-time setup code prepared", DEVICES_UI)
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

    def test_shopno_agent_extension_auto_connect_is_origin_scoped(self):
        extension = REPO / "browser-extension"
        manifest = json.loads((extension / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(
            manifest.get("externally_connectable", {}).get("matches"),
            ["https://shopnoltd.dpdns.org/*"],
        )
        background = (extension / "background.js").read_text(encoding="utf-8")
        popup = (extension / "popup.js").read_text(encoding="utf-8")
        self.assertIn("chrome.runtime.onMessageExternal.addListener", background)
        self.assertIn('origin !== "https://shopnoltd.dpdns.org"', background)
        self.assertIn("SHOPNOLTD_AGENT_CONNECT", background)
        self.assertIn("manualDisconnect: true", background)
        self.assertIn("chrome.storage.session.get([\"agentAuthToken\", \"manualDisconnect\"])", background)
        self.assertIn("chrome.storage.session.set({ agentAuthToken: authToken, manualDisconnect: false })", background)
        self.assertIn("chrome.permissions.request", popup)
        self.assertIn("AGENT_EXTENSION_ID", AGENT_WORKSPACE)
        self.assertIn("SHOPNOLTD_AGENT_CONNECT", AGENT_WORKSPACE)
        digest = hashlib.sha256(base64.b64decode(manifest["key"])).digest()[:16]
        extension_id = "".join(chr(97 + (byte >> 4)) + chr(97 + (byte & 15)) for byte in digest)
        self.assertIn(f"const AGENT_EXTENSION_ID = '{extension_id}'", AGENT_WORKSPACE)
        self.assertEqual(manifest.get("host_permissions"), ["https://agent.shopnoltd.dpdns.org/*"])

    def test_dedicated_profile_launcher_never_uses_personal_browser_profile(self):
        launcher = (ROOT / "launch-agent-browser.ps1").read_text(encoding="utf-8")
        self.assertIn("Shopnoltd\\BrowserProfiles", launcher)
        self.assertIn("--user-data-dir", launcher)
        self.assertIn("--load-extension", launcher)
        self.assertIn("https://shopnoltd.dpdns.org/ai", launcher)
        self.assertNotIn("Default\\", launcher)
        self.assertNotIn("User Data\\Default", launcher)

    def test_pc1_browser_discovery_is_read_only_and_wired_end_to_end(self):
        for source in (GATEWAY, GATEWAY_CONFIGMAP):
            start = source.index("READ_ONLY_DEVICE_OPERATIONS = {")
            end = source.index("async def owned_executor_device", start)
            self.assertIn('"browser.discovery"', source[start:end])
        self.assertIn("'browser.discovery'", AGENT_WORKSPACE)
        self.assertIn("DIAGNOSTIC_OPERATIONS", AUTOMATION_CENTER)
        self.assertIn("browser.discovery", AUTOMATION_CENTER)
        self.assertIn("supportsBrowserDiscovery = selectedPlatform === 'windows'", AUTOMATION_CENTER)
        self.assertIn('"automation_ready": False', (ROOT / "executor/agent.py").read_text(encoding="utf-8"))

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
