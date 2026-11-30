#!/usr/bin/env python3
"""Dependency-free validation for the Cloud Devices platform support manifest."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MANIFEST = json.loads((ROOT / "platform-support.json").read_text(encoding="utf-8"))

class PlatformSupportManifestTests(unittest.TestCase):
    def test_required_platform_categories_exist(self):
        ids = {item["id"] for item in MANIFEST["platforms"]}
        self.assertTrue({
            "windows", "linux", "macos", "android", "android_tv",
            "tizen_tv", "webos_tv", "roku_tv", "ios", "browser",
            "render_service", "other",
        }.issubset(ids))

    def test_each_platform_declares_versions_installer_and_capabilities(self):
        for platform in MANIFEST["platforms"]:
            with self.subTest(platform=platform["id"]):
                self.assertIn("versions", platform)
                self.assertIn("installer", platform)
                self.assertIn("capabilities", platform)
                self.assertIn("status", platform["installer"])

    def test_no_unverified_candidate_is_marked_supported(self):
        for platform in MANIFEST["platforms"]:
            for version in platform["versions"]:
                self.assertIn(version["status"], MANIFEST["policy"]["version_status_values"])
                if version["status"] == "supported_verified":
                    self.assertTrue(platform["installer"]["entrypoint"] or platform["id"] == "browser")

    def test_android_tv_and_smart_tv_are_not_claimed_as_installed(self):
        by_id = {item["id"]: item for item in MANIFEST["platforms"]}
        for key in ("android_tv", "tizen_tv", "webos_tv", "roku_tv"):
            self.assertEqual(by_id[key]["installer"]["status"], "not_implemented")
            self.assertEqual(by_id[key]["capabilities"]["heartbeat"], "not_implemented")

    def test_android_scope_is_explicitly_limited(self):
        android = next(item for item in MANIFEST["platforms"] if item["id"] == "android")
        self.assertEqual(android["installer"]["status"], "experimental_termux_agent")
        self.assertEqual(android["capabilities"]["screen_view"], "not_implemented")
        self.assertEqual(android["capabilities"]["remote_input"], "not_implemented")


    def test_browser_profiles_are_explicit_and_adapter_status_is_truthful(self):
        by_id = {item["id"]: item for item in MANIFEST["platforms"]}
        for key in ("chrome", "edge", "brave", "opera", "firefox", "safari"):
            self.assertIn(key, by_id)
            self.assertEqual(by_id[key]["family"], "browser")
        for key in ("chrome", "edge"):
            self.assertEqual(by_id[key]["installer"]["status"], "implemented_requires_real_browser_e2e")
            self.assertEqual(by_id[key]["capabilities"]["browser_session"], "owner_consent_required")
        for key in ("brave", "opera"):
            self.assertEqual(by_id[key]["installer"]["status"], "experimental_requires_real_browser_e2e")
        for key in ("firefox", "safari"):
            self.assertEqual(by_id[key]["installer"]["status"], "not_implemented")
            self.assertEqual(by_id[key]["capabilities"]["remote_input"], "not_implemented")


    def test_render_is_not_a_host_agent(self):
        render = next(item for item in MANIFEST["platforms"] if item["id"] == "render_service")
        self.assertEqual(render["installer"]["status"], "integration_not_implemented")
        self.assertEqual(render["capabilities"]["host_agent"], "not_applicable")

if __name__ == "__main__":
    unittest.main()
