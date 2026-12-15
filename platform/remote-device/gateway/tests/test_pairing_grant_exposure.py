"""Regression contract for the native Auto Connect security hold.

These source-level tests intentionally avoid importing the gateway app (which
requires deployment dependencies) while asserting that the browser-facing
pairing endpoint cannot create or return a native pairing grant.
"""
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[4]
GATEWAY = ROOT / "platform/remote-device/gateway/app.py"
DEVICE_UI = ROOT / "k8s/services/remote-device/ui-configmap-v2.yaml"


class PairingGrantExposureTests(unittest.TestCase):
    def test_browser_facing_native_pairing_endpoint_is_fail_closed(self):
        source = GATEWAY.read_text(encoding="utf-8")
        match = re.search(
            r'@app\.post\("/api/devices/\{device_id\}/pairing"\)\s+'
            r'async def create_pairing_session\([^\n]+\):(?P<body>.*?)(?=\n\n@app\.|\Z)',
            source,
            re.S,
        )
        self.assertIsNotNone(match, "native pairing endpoint must remain explicit")
        body = match.group("body")
        self.assertIn('await verify_user(request)', body)
        self.assertIn('status_code=410', body)
        self.assertNotIn('registry_control_request("POST"', body)
        self.assertNotIn('pairing_secret', body)
        self.assertNotIn('pairingSecret', body)

    def test_device_ui_does_not_fetch_or_render_native_pairing_grants(self):
        source = DEVICE_UI.read_text(encoding="utf-8")
        start = source.index("async function prepareAutoConnect(id){")
        end = source.index("function copyDevicePageLink()", start)
        handler = source[start:end]
        self.assertIn("temporarily unavailable", handler)
        self.assertNotIn("/pairing", handler)
        self.assertNotIn("pairing_secret", handler)
        self.assertNotIn("pairingSecret", handler)


if __name__ == "__main__":
    unittest.main()
