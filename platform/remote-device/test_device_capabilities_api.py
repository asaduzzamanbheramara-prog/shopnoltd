"""Contract tests for the normalized cross-platform device capabilities API."""
import importlib.util
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location(
    "shopnoltd_capabilities_gateway_test", ROOT / "gateway" / "app.py"
)
GATEWAY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GATEWAY)


class DeviceCapabilitiesApiTests(unittest.TestCase):
    def setUp(self):
        self.devices = [
            {"id": "win-1", "owner_id": "owner", "platform": "windows",
             "meshcentral_node_id": "mesh-node"},
            {"id": "linux-1", "owner_id": "owner", "platform": "linux"},
            {"id": "mac-1", "owner_id": "owner", "platform": "macos",
             "meshcentral_node_id": "mesh-mac"},
            {"id": "android-1", "owner_id": "owner", "platform": "android",
             "executor_enabled": True, "status": "online",
             "executor_last_seen": datetime.now(timezone.utc).isoformat()},
            {"id": "android-stale", "owner_id": "owner", "platform": "android",
             "executor_enabled": True, "status": "offline",
             "executor_last_seen": "2020-01-01T00:00:00+00:00"},
            {"id": "ios-1", "owner_id": "owner", "platform": "ios"},
            {"id": "browser-1", "owner_id": "owner", "platform": "browser",
             "browser_session_status": "connected"},
            {"id": "tv-1", "owner_id": "owner", "platform": "tizen_tv"},
            {"id": "other-1", "owner_id": "owner", "platform": "unknown_os"},
        ]

        async def verify_user(_request):
            return {"subject": "owner", "is_platform_admin": False}

        async def registry_control_request(method, path, body=None, parse_json=False):
            self.assertEqual((method, path), ("GET", "/api/devices"))
            return self.devices

        self.identity_patch = patch.object(GATEWAY, "verify_user", new=verify_user)
        self.registry_patch = patch.object(
            GATEWAY, "registry_control_request", new=registry_control_request
        )
        self.identity_patch.start()
        self.registry_patch.start()
        self.addCleanup(self.identity_patch.stop)
        self.addCleanup(self.registry_patch.stop)
        self.client = TestClient(GATEWAY.app)
        self.headers = {"Authorization": "Bearer test-token"}

    def get_caps(self, device_id):
        return self.client.get(
            f"/api/devices/{device_id}/capabilities", headers=self.headers
        )

    def test_bulk_capabilities_returns_only_visible_devices(self):
        response = self.client.get("/api/devices/capabilities", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        rows = response.json()["devices"]
        self.assertEqual({row["device_id"] for row in rows}, {d["id"] for d in self.devices})
        self.assertTrue(all("capabilities" in row for row in rows))

    def test_linked_desktops_advertise_meshcentral_control(self):
        for device_id in ("win-1", "mac-1"):
            with self.subTest(device=device_id):
                response = self.get_caps(device_id)
                self.assertEqual(response.status_code, 200)
                caps = response.json()["capabilities"]
                self.assertEqual(caps["screen_view"], "configured_via_meshcentral")
                self.assertEqual(caps["remote_input"], "configured_via_meshcentral")

    def test_unlinked_desktop_does_not_claim_live_control(self):
        caps = self.get_caps("linux-1").json()["capabilities"]
        self.assertEqual(caps["screen_view"], "not_implemented")
        self.assertEqual(caps["remote_input"], "not_implemented")
        self.assertIn("MeshCentral", caps["requirements"][0])

    def test_android_and_ios_are_not_misrepresented_as_control_ready(self):
        android = self.get_caps("android-1").json()["capabilities"]
        ios = self.get_caps("ios-1").json()["capabilities"]
        self.assertEqual(android["screen_view"], "not_implemented")
        self.assertEqual(android["remote_input"], "not_implemented")
        self.assertEqual(android["diagnostics"], "available")
        self.assertEqual(ios["screen_view"], "not_implemented")
        self.assertEqual(ios["remote_input"], "not_implemented")

    def test_termux_is_explicitly_diagnostics_only(self):
        self.devices.append({
            "id": "termux-1", "owner_id": "owner", "platform": "termux",
            "executor_enabled": True, "status": "online",
            "executor_last_seen": datetime.now(timezone.utc).isoformat(),
        })
        caps = self.get_caps("termux-1").json()["capabilities"]
        self.assertEqual(caps["diagnostics"], "available")
        self.assertEqual(caps["screen_view"], "not_implemented")
        self.assertEqual(caps["remote_input"], "not_implemented")
        self.assertTrue(any("diagnostics-only" in item for item in caps["requirements"]))

    def test_stale_executor_is_not_reported_as_available(self):
        caps = self.get_caps("android-stale").json()["capabilities"]
        self.assertEqual(caps["heartbeat"], "stale")
        self.assertEqual(caps["diagnostics"], "not_available")

    def test_browser_session_is_limited_to_browser_scope(self):
        caps = self.get_caps("browser-1").json()["capabilities"]
        self.assertEqual(caps["screen_view"], "browser_tab_only")
        self.assertEqual(caps["remote_input"], "browser_session_only")
        self.assertIn("not the host operating system", caps["requirements"][0])

    def test_tv_and_unknown_platforms_fail_closed(self):
        for device_id in ("tv-1", "other-1"):
            with self.subTest(device=device_id):
                caps = self.get_caps(device_id).json()["capabilities"]
                self.assertEqual(caps["screen_view"], "not_implemented")
                self.assertEqual(caps["remote_input"], "not_implemented")

    def test_non_owner_cannot_read_device_capabilities(self):
        async def other_user(_request):
            return {"subject": "stranger", "is_platform_admin": False}

        with patch.object(GATEWAY, "verify_user", new=other_user):
            response = self.get_caps("win-1")
        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
