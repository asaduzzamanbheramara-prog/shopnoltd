import unittest

from browser_url import canonical_http_url


class CanonicalHttpUrlTests(unittest.TestCase):
    def test_empty_path_matches_root_slash(self):
        self.assertEqual(
            canonical_http_url("https://Example.com"),
            canonical_http_url("https://example.com/"),
        )

    def test_default_ports_are_normalized(self):
        self.assertEqual(
            canonical_http_url("https://example.com:443/path"),
            canonical_http_url("https://example.com/path"),
        )
        self.assertEqual(
            canonical_http_url("http://example.com:80/path"),
            canonical_http_url("http://example.com/path"),
        )

    def test_path_and_query_remain_distinct(self):
        self.assertNotEqual(
            canonical_http_url("https://example.com/a"),
            canonical_http_url("https://example.com/b"),
        )
        self.assertNotEqual(
            canonical_http_url("https://example.com/?a=1"),
            canonical_http_url("https://example.com/?a=2"),
        )

    def test_non_http_and_invalid_urls_fail_closed(self):
        self.assertEqual(canonical_http_url("javascript:alert(1)"), "")
        self.assertEqual(canonical_http_url("https://example.com:bad"), "")


if __name__ == "__main__":
    unittest.main()
