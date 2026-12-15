"""Regression tests for server-side native setup attachment delivery."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[4]
GATEWAY = ROOT / "platform/remote-device/gateway/app.py"
DEVICE_UI = ROOT / "k8s/services/remote-device/ui-configmap-v2.yaml"
WSL_INSTALLER = ROOT / "platform/remote-device/executor/install-wsl.sh"


class PairingGrantExposureTests(unittest.TestCase):
    def test_setup_download_is_authenticated_and_returns_attachment(self):
        source = GATEWAY.read_text(encoding="utf-8")
        start = source.index('@app.post("/api/devices/{device_id}/setup-download")')
        end = source.index('@app.post("/api/devices/{device_id}/pairing")', start)
        handler = source[start:end]
        self.assertIn("await verify_user(request)", handler)
        self.assertNotIn("access_token", handler)
        self.assertIn('request.headers.get("Origin"', handler)
        self.assertIn('f"/api/devices/{device_id}/pairing"', handler)
        self.assertIn('parse_json=True', handler)
        self.assertIn("Content-Disposition", handler)
        self.assertIn('"Cache-Control": "no-store', handler)
        self.assertIn("base64.b64encode(secret.encode())", handler)
        self.assertIn('re.fullmatch(r"[A-Za-z0-9_-]{10,100}", device_id)', handler)
        self.assertIn('re.fullmatch(r"[A-Za-z0-9_-]{20,128}", secret)', handler)
        self.assertIn('registry_control_request("DELETE"', handler)
        self.assertIn("shlex.quote(device_id)", handler)
        self.assertNotIn("return {", handler)

    def test_json_pairing_endpoint_never_returns_a_grant(self):
        source = GATEWAY.read_text(encoding="utf-8")
        start = source.index('@app.post("/api/devices/{device_id}/pairing")')
        end = source.index('@app.get("/api/devices/{device_id}/pairing")', start)
        handler = source[start:end]
        self.assertIn("status_code=410", handler)
        self.assertNotIn('registry_control_request("POST"', handler)
        self.assertNotIn("pairing_secret", handler)

    def test_browser_uses_authorization_header_and_never_places_token_in_dom(self):
        source = DEVICE_UI.read_text(encoding="utf-8")
        start = source.index("function prepareAutoConnect(id){")
        end = source.index("function copyDevicePageLink()", start)
        handler = source[start:end]
        self.assertIn("setup-download", handler)
        self.assertIn("Authorization:'Bearer '+accessToken", handler)
        self.assertIn("response.blob()", handler)
        self.assertIn("URL.createObjectURL", handler)
        self.assertNotIn("input.name='access_token'", handler)
        self.assertNotIn("pairing_secret", handler)
        self.assertNotIn("pairingSecret", handler)
        self.assertNotIn("response.json()", handler)

    def test_only_verified_native_platforms_enter_auto_connect(self):
        source = DEVICE_UI.read_text(encoding="utf-8")
        connect_start = source.index("function connectDevice(id){")
        connect_end = source.index("async function loadDevices()", connect_start)
        connect_handler = source[connect_start:connect_end]
        self.assertIn('["windows","linux"].includes(platform)', connect_handler)
        self.assertNotIn('["windows","linux","macos","android"].includes(platform)', connect_handler)
        self.assertIn("showConnectionGuide(device)", connect_handler)
        platform_start = source.index("function platformConnectInfo(d){")
        platform_end = source.index("function connectAllDevices()", platform_start)
        platform_handler = source[platform_start:platform_end]
        self.assertIn('p==="macos"', platform_handler)
        self.assertIn('action:"View requirements"', platform_handler)
        self.assertIn('p==="android"', platform_handler)

    def test_wsl_installer_reads_secret_from_private_file_and_unlinks_it(self):
        source = WSL_INSTALLER.read_text(encoding="utf-8")
        self.assertIn("SHOPNOLTD_PAIRING_SECRET_FILE", source)
        self.assertIn("secret_path.unlink()", source)
        self.assertIn('os.environ.pop("SHOPNOLTD_PAIRING_SECRET_FILE", None)', source)

    def test_embedded_gateway_configmap_matches_canonical_source(self):
        configmap = ROOT / "k8s/services/remote-device/gateway-source-configmap.yaml"
        lines = configmap.read_text(encoding="utf-8").splitlines()
        marker_index = lines.index("  app.py: |")
        embedded = "\n".join(line[4:] for line in lines[marker_index + 1:]) + "\n"
        canonical = GATEWAY.read_text(encoding="utf-8")
        self.assertEqual(embedded, canonical)

    def test_setup_artifacts_remove_themselves_after_attempt(self):
        source = GATEWAY.read_text(encoding="utf-8")
        self.assertIn("%~f0", source)
        self.assertIn("rm -f --", source)

    def test_linux_bootstrap_pin_matches_secret_file_aware_installer(self):
        gateway = GATEWAY.read_text(encoding="utf-8")
        installer = WSL_INSTALLER.read_text(encoding="utf-8")
        pinned_commit = "e367a06e0327f806e87daecd105c41dfd7191639"
        self.assertIn(pinned_commit, gateway)
        self.assertIn("SHOPNOLTD_PAIRING_SECRET_FILE", installer)
        self.assertIn("secret_path.unlink()", installer)
        self.assertIn("raw_url =", gateway)


if __name__ == "__main__":
    unittest.main()
