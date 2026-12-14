#!/usr/bin/env python3
"""Contract tests for the Shopnoltd universal device operator matrix."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MANIFEST = json.loads((ROOT / "platform-support.json").read_text(encoding="utf-8"))
DOC = (ROOT / "UNIVERSAL-DEVICE-OPERATOR.md").read_text(encoding="utf-8")
GATEWAY = (ROOT / "gateway" / "app.py").read_text(encoding="utf-8")


class UniversalDeviceOperatorContractTests(unittest.TestCase):
    def test_shared_operator_contract_is_least_privilege(self):
        contract = MANIFEST["operator_contract"]
        self.assertEqual(contract["version"], 1)
        self.assertEqual(contract["security"]["owner_scope"], "derive from verified OIDC identity on every request")
        self.assertTrue(contract["security"]["least_privilege"])
        self.assertTrue(contract["security"]["explicit_consent_for_interactive_control"])
        self.assertTrue(contract["security"]["per_device_revocation"])
        self.assertTrue(contract["security"]["audit_every_action"])
        self.assertTrue(contract["security"]["no_arbitrary_shell_from_browser_or_mobile"])

    def test_all_device_families_are_in_manifest(self):
        ids = {item["id"] for item in MANIFEST["platforms"]}
        self.assertTrue({"windows", "linux", "macos", "android", "ios", "android_tv",
                         "tizen_tv", "webos_tv", "roku_tv", "browser", "render_service"}.issubset(ids))

    def test_browser_engines_are_separate_candidate_adapters(self):
        browser = next(item for item in MANIFEST["platforms"] if item["id"] == "browser")
        engines = {item["id"]: item for item in browser["browser_engines"]}
        self.assertEqual(set(engines), {"chromium", "gecko", "webkit"})
        self.assertEqual(engines["chromium"]["status"], "candidate_requires_validation")
        self.assertEqual(engines["gecko"]["status"], "candidate_requires_validation")
        self.assertEqual(engines["webkit"]["status"], "candidate_requires_validation")
        self.assertEqual(browser["capabilities"]["live_screen"], "not_implemented")
        self.assertEqual(browser["capabilities"]["tab_control"], "not_implemented")
        self.assertEqual(browser["capabilities"]["page_interaction"], "not_implemented")

    def test_dashboard_must_not_equate_heartbeat_with_control(self):
        self.assertIn("must not infer that a device can be controlled merely because its heartbeat is online", DOC)
        self.assertIn("Capabilities are independent", DOC)
        self.assertIn("No arbitrary shell endpoint", DOC)

    def test_capability_registry_endpoint_is_authenticated_and_manifest_backed(self):
        route = GATEWAY.split('@app.get("/api/platforms")', 1)[1].split(
            '@app.get("/api/connect/{device_id}")', 1
        )[0]
        self.assertIn("await verify_user(request)", route)
        self.assertIn('"platform-support.json"', route)
        self.assertIn('"operator_contract"', route)
        self.assertIn('"platforms"', route)
        self.assertIn("platform capability manifest unavailable", route)

    def test_devices_dashboard_loads_authenticated_platform_capabilities(self):
        ui = (ROOT.parent / "web-portal" / "src" / "pages" / "Devices.jsx").read_text(encoding="utf-8")
        self.assertIn("request('/api/platforms')", ui)
        self.assertIn("Universal Platform Compatibility", ui)
        self.assertIn("item.capabilities", ui)
        self.assertIn("capability manifest unavailable", ui)
        self.assertIn("Open Live Screen (MeshCentral)", ui)
        self.assertIn("Run read-only automation", ui)
        self.assertIn("Live screen", ui)
        self.assertIn("Read-only diagnostics available", ui)
        self.assertIn("MeshCentral linked; open session to verify live stream", ui)
        self.assertIn("async function runApprovedDiagnostic", ui)
        self.assertIn("/automation/jobs", ui)
        self.assertIn("screen_control", DOC)

    def test_docs_cover_supported_and_unimplemented_targets(self):
        for target in ("Windows", "Ubuntu/WSL2", "macOS", "Android", "iOS/iPadOS",
                       "Android/Google TV", "Samsung Tizen", "LG webOS", "Roku",
                       "Firefox", "Safari", "Render"):
            self.assertIn(target, DOC)


if __name__ == "__main__":
    unittest.main()
