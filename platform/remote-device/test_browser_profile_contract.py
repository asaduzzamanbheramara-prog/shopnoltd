#!/usr/bin/env python3
"""Contract checks preventing browser profiles from being misrepresented as native agents."""
import json
import unittest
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


class BrowserProfileContractTests(unittest.TestCase):
    def test_browser_profile_is_not_a_native_executor(self):
        browser = next(item for item in MANIFEST["platforms"] if item["id"] == "browser")
        self.assertEqual(browser["installer"]["status"], "profile_only_extension_not_implemented")
        self.assertEqual(browser["capabilities"]["browser_session"], "profile_only")
        self.assertEqual(browser["capabilities"]["native_agent"], "not_applicable")

    def test_compatibility_matrix_discloses_missing_extension(self):
        self.assertIn("| Browser | Authenticated browser profile only | Profile record only; extension and authenticated browser-session control not implemented |", COMPATIBILITY)

    def test_ui_does_not_offer_browser_auto_connect(self):
        self.assertIn("const supported = ['windows', 'linux', 'macos', 'android', 'termux'].includes(platform)", DEVICES_UI)
        self.assertIn("Browser profiles do not run a native agent; extension and session control are not implemented yet.", DEVICES_UI)
        self.assertIn("browserProfileOnly ? 'Profile only'", DEVICES_UI)
        self.assertIn("platform === 'browser' ? 'Register Profile' : 'Connect Device'", DEVICES_UI)
        self.assertIn("device.meshcentral_node_id && !mobile && !browserProfileOnly", DEVICES_UI)

    def test_browser_profiles_are_blocked_from_meshcentral_routes(self):
        gateway_message = "Browser profiles cannot use MeshCentral; browser-session integration is not implemented."
        registry_message = "Browser profiles cannot be linked to MeshCentral; browser-session integration is not implemented."
        self.assertGreaterEqual(GATEWAY.count(gateway_message), 3)
        self.assertGreaterEqual(GATEWAY_CONFIGMAP.count(gateway_message), 2)
        self.assertIn(registry_message, REGISTRY_CONFIGMAP)
        self.assertIn('if str(device.get("platform") or "").strip().lower() == "browser":', REGISTRY_CONFIGMAP)
        self.assertIn('browser?"Profile only":esc(d.status)', LEGACY_UI)
        self.assertIn('d.shared_access||mobile||browser', LEGACY_UI)

    def test_future_integration_requires_separate_auth_and_consent(self):
        self.assertIn("derive ownership from the verified identity", INTEGRATION)
        self.assertIn("explicit browser permissions", INTEGRATION)
        self.assertIn("must not inherit host shell", INTEGRATION)
        self.assertIn("cross-user access", INTEGRATION)


if __name__ == "__main__":
    unittest.main()
