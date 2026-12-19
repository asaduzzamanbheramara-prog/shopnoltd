import unittest

from extension_origin import is_allowed_extension_origin


class ExtensionOriginTests(unittest.TestCase):
    def test_exact_allowlisted_chrome_extension_origin(self):
        extension_id = "ljgfebpfnjjogghaglblhdkihblpcgja"
        self.assertTrue(is_allowed_extension_origin("chrome-extension://" + extension_id, [extension_id]))

    def test_rejects_unlisted_or_non_exact_origins(self):
        extension_id = "ljgfebpfnjjogghaglblhdkihblpcgja"
        self.assertFalse(is_allowed_extension_origin("chrome-extension://" + extension_id, []))
        self.assertFalse(is_allowed_extension_origin("chrome-extension://" + extension_id + "/path", [extension_id]))
        self.assertFalse(is_allowed_extension_origin("https://" + extension_id, [extension_id]))
