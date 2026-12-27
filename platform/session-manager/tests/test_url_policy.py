import unittest

from app.url_policy import (
    enforce_session_navigation_policy,
    is_allowed_session_target_url,
)


class FakeFrame:
    def __init__(self, page):
        self.page = page


class FakePage:
    def __init__(self):
        self.main_frame = FakeFrame(self)


class FakeRequest:
    def __init__(self, url, *, navigation=True, frame=None):
        self.url = url
        self._navigation = navigation
        self.frame = frame

    def is_navigation_request(self):
        return self._navigation


class FakeRoute:
    def __init__(self, request):
        self.request = request
        self.action = None

    async def continue_(self):
        self.action = "continued"

    async def abort(self):
        self.action = "aborted"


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
            "https://shopnoltd.dpdns.org/line\\nbreak",
        ]
        for url in rejected:
            with self.subTest(url=url):
                self.assertFalse(is_allowed_session_target_url(url))


class SessionNavigationGuardTests(unittest.IsolatedAsyncioTestCase):
    async def _route(self, url, *, navigation=True, main_frame=True):
        page = FakePage()
        frame = page.main_frame if main_frame else FakeFrame(page)
        route = FakeRoute(FakeRequest(url, navigation=navigation, frame=frame))
        await enforce_session_navigation_policy(route)
        return route

    async def test_blocks_external_redirect_hop(self):
        # Each redirect hop is independently routed before the browser follows it.
        route = await self._route("https://outside.example/redirect-target")
        self.assertEqual(route.action, "aborted")

    async def test_allows_internal_redirect_hop(self):
        route = await self._route("https://auth.shopnoltd.dpdns.org/login")
        self.assertEqual(route.action, "continued")

    async def test_blocks_external_popup_main_frame_navigation(self):
        # A popup's first document request is a main-frame navigation too.
        route = await self._route("https://outside.example/popup")
        self.assertEqual(route.action, "aborted")

    async def test_allows_external_subresources(self):
        route = await self._route(
            "https://cdn.example/assets.js", navigation=False
        )
        self.assertEqual(route.action, "continued")

    async def test_allows_external_iframe_navigation(self):
        route = await self._route(
            "https://embed.example/frame", main_frame=False
        )
        self.assertEqual(route.action, "continued")

    async def test_fails_closed_when_navigation_frame_is_unavailable(self):
        route = FakeRoute(
            FakeRequest("https://outside.example/", navigation=True, frame=None)
        )
        await enforce_session_navigation_policy(route)
        self.assertEqual(route.action, "aborted")


if __name__ == "__main__":
    unittest.main()
