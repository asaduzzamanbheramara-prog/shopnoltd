import unittest

from app.url_policy import is_allowed_session_target_url


class SessionTargetUrlPolicyTests(unittest.TestCase):
    def test_allows_apex_and_subdomain_https_urls(self):
        allowed = [
            "https://shopnoltd.dpdns.org/",
            "https://www.shopnoltd.dpdns.org/dashboard",
            "https://auth.shopnoltd.dpdns.org/realms/shopnoltd",
            "https://agent.shopnoltd.dpdns.org:8443/health",
            "HTTPS://SHOPNOLTD.DPDNS.ORG/path",
        ]
        for url in allowed:
            with self.subTest(url=url):
                self.assertTrue(is_allowed_session_target_url(url))

    def test_rejects_non_https_and_external_hosts(self):
        rejected = [
            "http://shopnoltd.dpdns.org/",
            "javascript://shopnoltd.dpdns.org/",
            "//shopnoltd.dpdns.org/",
            "https://shopnoltd.dpdns.org.evil.example/",
            "https://evilshopnoltd.dpdns.org/",
            "https://example.com/",
            "",
        ]
        for url in rejected:
            with self.subTest(url=url):
                self.assertFalse(is_allowed_session_target_url(url))

    def test_rejects_userinfo_and_url_parser_confusion(self):
        rejected = [
            "https://attacker@shopnoltd.dpdns.org/",
            "https://shopnoltd.dpdns.org@evil.example/",
            "https://shopnoltd.dpdns.org\\\\@evil.example/",
            "https://shopnoltd.dpdns.org\\\\evil.example/",
            "https://shopnoltd.dpdns.org:99999/",
            "https://shopnoltd.dpdns.org:not-a-port/",
            "https:///dashboard",
            "https://shopnoltd.dpdns.org/has space",
            "https://shopnoltd.dpdns.org/line\nbreak",
        ]
        for url in rejected:
            with self.subTest(url=url):
                self.assertFalse(is_allowed_session_target_url(url))


if __name__ == "__main__":
    unittest.main()
