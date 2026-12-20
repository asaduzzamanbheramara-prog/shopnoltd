import unittest
from unittest.mock import patch

from app.services.services import _SERVICE_TARGETS, _target


class GatewayServiceRegistryTests(unittest.TestCase):
    def test_registry_only_contains_manifest_verified_services(self):
        self.assertEqual(
            set(_SERVICE_TARGETS),
            {
                "auth",
                "payment",
                "exchange",
                "domain",
                "notification",
                "storage",
                "analytics",
                "api",
            },
        )

    def test_cloud_overrides_use_matching_existing_contract_names(self):
        self.assertIsNone(_SERVICE_TARGETS["auth"][1])
        self.assertEqual(_SERVICE_TARGETS["payment"][1], "SHOPNOLTD_PAYMENT_SERVICE_URL")
        self.assertEqual(_SERVICE_TARGETS["domain"][1], "SHOPNOLTD_DOMAIN_SERVICE_URL")

    def test_missing_override_keeps_kubernetes_fallback(self):
        with patch.dict("os.environ", {}, clear=True):
            self.assertEqual(
                _target("http://internal.svc.cluster.local:80", "SHOPNOLTD_TEST_UPSTREAM"),
                "http://internal.svc.cluster.local:80",
            )

    def test_https_override_is_normalized(self):
        with patch.dict("os.environ", {"SHOPNOLTD_TEST_UPSTREAM": "https://service.example.com/"}):
            self.assertEqual(
                _target("http://internal.svc.cluster.local:80", "SHOPNOLTD_TEST_UPSTREAM"),
                "https://service.example.com",
            )

    def test_http_cloud_override_is_rejected(self):
        with patch.dict("os.environ", {"SHOPNOLTD_TEST_UPSTREAM": "http://service.example.com"}):
            with self.assertRaises(ValueError):
                _target("http://internal.svc.cluster.local:80", "SHOPNOLTD_TEST_UPSTREAM")

    def test_credentials_in_url_are_rejected(self):
        with patch.dict("os.environ", {"SHOPNOLTD_TEST_UPSTREAM": "https://user:secret@service.example.com"}):
            with self.assertRaises(ValueError):
                _target("http://internal.svc.cluster.local:80", "SHOPNOLTD_TEST_UPSTREAM")


if __name__ == "__main__":
    unittest.main()
