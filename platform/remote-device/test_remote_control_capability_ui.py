#!/usr/bin/env python3
"""Guard the device UI against advertising unsupported remote-control capabilities."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UI = (ROOT / "k8s/services/remote-device/ui-configmap-v2.yaml").read_text(encoding="utf-8")


class RemoteControlCapabilityUiTests(unittest.TestCase):
    def test_android_is_not_advertised_as_screen_view_ready(self):
        self.assertNotIn("Android screen view only", UI)
        self.assertIn("Not available — native Android screen/input agent required", UI)
        self.assertIn("Termux heartbeat and diagnostics only; phone live screen/input are not implemented.", UI)

    def test_live_desktop_tiles_require_supported_desktop_and_mesh_link(self):
        self.assertIn('return ["windows","linux","macos"].includes(p)&&!!d.meshcentral_node_id', UI)
        self.assertIn("Live screen is stopped. Select Show screen", UI)

    def test_browser_and_mobile_profiles_do_not_receive_meshcentral_connect_controls(self):
        self.assertIn('d.shared_access||mobile||browser?"":mesh?', UI)
        self.assertIn('browser?"Not available for browser profiles"', UI)


if __name__ == "__main__":
    unittest.main()
