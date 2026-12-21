"""Unit tests for Shopnoltd Agent Browser configuration validation."""
import unittest

from browser_config import build_catalog, normalize_config


class BrowserConfigTests(unittest.TestCase):
    def test_catalog_has_global_country_and_language_data(self):
        catalog = build_catalog()
        country_codes = {item["code"] for item in catalog["countries"]}
        language_codes = {item["code"] for item in catalog["languages"]}
        self.assertTrue({"BD", "US", "GB", "IN", "AE", "SG"}.issubset(country_codes))
        self.assertIn("bn", language_codes)
        self.assertIn("bn_BD", catalog["locales"])

    def test_default_is_usd_united_states_chromium_direct_egress(self):
        config = normalize_config({})
        self.assertEqual(config["country"], "US")
        self.assertEqual(config["locale"], "en_US")
        self.assertEqual(config["timezone"], "America/New_York")
        self.assertEqual(config["currency"], "USD")
        self.assertEqual(config["ip_route"], "direct")
        self.assertEqual(config["browser_engine"], "chromium")
        self.assertTrue(config["geolocation_enabled"])
        self.assertAlmostEqual(config["latitude"], 40.7128)
        self.assertAlmostEqual(config["longitude"], -74.0060)

    def test_currency_can_be_overridden_without_changing_country(self):
        config = normalize_config({"currency": "BDT"})
        self.assertEqual(config["currency"], "BDT")
        self.assertEqual(config["country"], "US")

    def test_unsupported_currency_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "currency"):
            normalize_config({"currency": "XYZ"})

    def test_country_locale_and_timezone_can_be_selected(self):
        config = normalize_config({
            "country": "US", "locale": "en_US", "timezone": "America/New_York"
        })
        self.assertEqual(config["country"], "US")
        self.assertEqual(config["timezone"], "America/New_York")

    def test_browser_geolocation_can_be_disabled_or_overridden(self):
        config = normalize_config({"geolocation_enabled": False, "latitude": 23.8103, "longitude": 90.4125})
        self.assertFalse(config["geolocation_enabled"])
        self.assertAlmostEqual(config["latitude"], 23.8103)
        self.assertAlmostEqual(config["longitude"], 90.4125)

    def test_invalid_geolocation_coordinates_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "latitude/longitude"):
            normalize_config({"latitude": 91, "longitude": 0})
        with self.assertRaisesRegex(ValueError, "must be numbers"):
            normalize_config({"latitude": "not-a-number"})

    def test_unconfigured_proxy_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "IP route"):
            normalize_config({"ip_route": "country_proxy"})

    def test_uninstalled_browser_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "browser engine"):
            normalize_config({"browser_engine": "firefox"})

    def test_unregistered_os_and_non_desktop_platform_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "operating system"):
            normalize_config({"operating_system": "android"})
        with self.assertRaisesRegex(ValueError, "platform"):
            normalize_config({"platform": "mobile"})

    def test_timezone_is_independent_of_market_country(self):
        config = normalize_config({"country": "US", "locale": "en_US", "timezone": "Asia/Dhaka"})
        self.assertEqual(config["country"], "US")
        self.assertEqual(config["timezone"], "Asia/Dhaka")

    def test_country_defaults_are_coherent_for_us_and_bangladesh(self):
        us = normalize_config({"country": "US"})
        self.assertEqual(us["locale"], "en_US")
        self.assertEqual(us["currency"], "USD")
        self.assertEqual(us["timezone"], "America/New_York")
        self.assertAlmostEqual(us["latitude"], 40.7128)
        self.assertAlmostEqual(us["longitude"], -74.0060)

        bangladesh = normalize_config({"country": "BD"})
        self.assertEqual(bangladesh["locale"], "bn_BD")
        self.assertEqual(bangladesh["currency"], "BDT")
        self.assertEqual(bangladesh["timezone"], "Asia/Dhaka")
        self.assertTrue(bangladesh["geolocation_enabled"])
        self.assertAlmostEqual(bangladesh["latitude"], 23.8103)
        self.assertAlmostEqual(bangladesh["longitude"], 90.4125)

    def test_country_without_curated_coordinates_does_not_reuse_new_york_gps(self):
        config = normalize_config({"country": "GB"})
        self.assertFalse(config["geolocation_enabled"])
        self.assertEqual(config["latitude"], 0.0)
        self.assertEqual(config["longitude"], 0.0)

    def test_explicit_manual_overrides_are_preserved(self):
        config = normalize_config({
            "country": "BD", "locale": "en_US", "timezone": "Asia/Kolkata",
            "currency": "USD", "geolocation_enabled": True,
            "latitude": 22.5726, "longitude": 88.3639,
        })
        self.assertEqual(config["locale"], "en_US")
        self.assertEqual(config["timezone"], "Asia/Kolkata")
        self.assertEqual(config["currency"], "USD")
        self.assertAlmostEqual(config["latitude"], 22.5726)
        self.assertAlmostEqual(config["longitude"], 88.3639)

    def test_catalog_exposes_complete_iana_timezone_set(self):
        catalog = build_catalog()
        self.assertIn("Asia/Dhaka", catalog["timezones"])
        self.assertIn("America/New_York", catalog["timezones"])


if __name__ == "__main__":
    unittest.main()
