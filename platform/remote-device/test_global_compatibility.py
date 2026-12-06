#!/usr/bin/env python3
"""Dependency-free contract tests for Shopnoltd's global compatibility baseline."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = json.loads((ROOT / "global-compatibility.json").read_text(encoding="utf-8"))
PLATFORMS = json.loads((ROOT / "platform-support.json").read_text(encoding="utf-8"))

class GlobalCompatibilityTests(unittest.TestCase):
    def test_country_catalog_is_complete_iso_alpha2_set(self):
        codes = DATA["countries"]["country_codes"]
        self.assertEqual(len(codes), 249)
        self.assertEqual(len(codes), len(set(codes)))
        self.assertTrue(all(re.fullmatch(r"[A-Z]{2}", code) for code in codes))
        self.assertIn("BD", codes)
        self.assertIn("US", codes)

    def test_language_catalog_is_iso639_1_and_contains_major_locales(self):
        codes = DATA["languages"]["language_codes"]
        self.assertEqual(len(codes), 184)
        self.assertEqual(len(codes), len(set(codes)))
        self.assertTrue(all(re.fullmatch(r"[a-z]{2}", code) for code in codes))
        for code in ("en", "bn", "ar", "hi", "zh", "es", "fr", "pt", "ur"):
            self.assertIn(code, codes)

    def test_bcp47_regional_and_script_tags_are_allowed(self):
        self.assertIn("BCP-47", DATA["languages"]["additional_bcp47_tags"])
        self.assertIn("zh-Hans", DATA["languages"]["additional_bcp47_tags"])
        self.assertIn("pt-BR", DATA["languages"]["additional_bcp47_tags"])

    def test_country_geo_is_not_access_control(self):
        countries = DATA["countries"]
        self.assertFalse(countries["block_by_default"])
        self.assertEqual(countries["geo_detection"], "advisory_only")
        self.assertEqual(countries["compliance"].split(";")[0], "Apply legal, sanctions, export-control and payment-provider restrictions to the specific product or transaction using maintained policy data")

    def test_ip_support_is_dual_stack_and_safe_behind_proxies(self):
        ip = DATA["ip_network"]
        self.assertEqual(set(ip["ip_families"]), {"IPv4", "IPv6"})
        self.assertEqual(ip["default_ip_allowlist"], [])
        self.assertEqual(ip["default_country_denylist"], [])
        self.assertIn("explicitly configured", ip["proxy_trust"])

    def test_every_device_platform_maps_to_existing_platform_manifest(self):
        expected = {p["id"] for p in PLATFORMS["platforms"]}
        self.assertTrue(set(DATA["operating_systems"]["platform_ids"]).issubset(expected))

    def test_browser_families_are_distinct_and_not_falsely_verified(self):
        browsers = DATA["browsers"]
        ids = [b["id"] for b in browsers]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue({"chrome", "edge", "firefox", "safari", "opera", "brave", "samsung_internet"}.issubset(ids))
        self.assertTrue(all(b["status"] == "candidate_requires_validation" for b in browsers))

    def test_profile_detection_is_not_identity(self):
        self.assertIn("Never use IP/browser fingerprint as identity", DATA["profiles"]["privacy"])
        self.assertTrue(DATA["rollout"]["device_and_browser_detection_advisory"])
        self.assertFalse(DATA["rollout"]["automatic_geo_blocking"])

if __name__ == "__main__":
    unittest.main()
