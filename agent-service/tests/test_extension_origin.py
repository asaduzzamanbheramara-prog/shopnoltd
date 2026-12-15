import unittest

from extension_origin import is_allowed_extension_origin


class ExtensionOriginTests(unittest.TestCase):
    def setUp(self):
        self.extension_id = "a" * 32

    def test_exact_allowlisted_origin_is_accepted(self):
        self.assertTrue(is_allowed_extension_origin(
            f"chrome-extension://{self.extension_id}", [self.extension_id]
        ))

    def test_missing_allowlist_fails_closed(self):
        self.assertFalse(is_allowed_extension_origin(
            f"chrome-extension://{self.extension_id}", []
        ))

    def test_non_allowlisted_extension_is_rejected(self):
        self.assertFalse(is_allowed_extension_origin(
            f"chrome-extension://{'b' * 32}", [self.extension_id]
        ))

    def test_web_origin_is_rejected(self):
        self.assertFalse(is_allowed_extension_origin(
            "https://shopnoltd.dpdns.org", [self.extension_id]
        ))

    def test_origin_with_path_is_rejected(self):
        self.assertFalse(is_allowed_extension_origin(
            f"chrome-extension://{self.extension_id}/extra", [self.extension_id]
        ))

    def test_malformed_extension_id_is_rejected(self):
        self.assertFalse(is_allowed_extension_origin(
            "chrome-extension://not-an-extension-id", ["not-an-extension-id"]
        ))

    def test_malformed_port_is_rejected_without_exception(self):
        self.assertFalse(is_allowed_extension_origin(
            f"chrome-extension://{self.extension_id}:invalid", [self.extension_id]
        ))


if __name__ == "__main__":
    unittest.main()
