import os
import tempfile
import unittest
import socket
from unittest.mock import patch

import httpx

os.environ.setdefault("LITELLM_MASTER_KEY", "ci-only-not-a-real-key")
os.environ.setdefault("WORKSPACE", tempfile.mkdtemp(prefix="shopno-agent-tests-"))

import main


class BrowserRequestGuardTests(unittest.IsolatedAsyncioTestCase):
    async def test_rejects_private_dns_answer_during_navigation(self):
        class Request:
            url = "https://attacker.example/redirected"

        class Route:
            request = Request()
            aborted = False
            continued = False

            async def abort(self, reason):
                self.aborted = True

            async def continue_(self):
                self.continued = True

        private_answer = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.8", 443))]
        route = Route()
        with patch("main.socket.getaddrinfo", return_value=private_answer):
            await main.guard_browser_request(route)
        self.assertTrue(route.aborted)
        self.assertFalse(route.continued)

    async def test_rejects_non_http_scheme_requests(self):
        class Request:
            url = "file:///etc/passwd"

        class Route:
            request = Request()
            aborted = False
            continued = False

            async def abort(self, reason):
                self.aborted = True

            async def continue_(self):
                self.continued = True

        route = Route()
        await main.guard_browser_request(route)
        self.assertTrue(route.aborted)
        self.assertFalse(route.continued)


class BrowserArgumentTests(unittest.TestCase):
    def test_accepts_public_http_url(self):
        public_answer = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
        with patch("main.socket.getaddrinfo", return_value=public_answer):
            self.assertEqual(
                main.validate_public_http_url("https://example.com/path"),
                "https://example.com/path",
            )

    def test_rejects_localhost_and_private_networks(self):
        for url in (
            "http://localhost/",
            "http://127.0.0.1/",
            "http://10.0.0.5/",
            "http://192.168.1.10/",
            "http://service.shopno-apps.svc/",
            "file:///etc/passwd",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                main.validate_public_http_url(url)

    def test_rejects_hostname_resolving_to_private_address(self):
        private_answer = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.8", 80))]
        with patch("main.socket.getaddrinfo", return_value=private_answer):
            with self.assertRaisesRegex(ValueError, "private and non-global"):
                main.validate_public_http_url("http://attacker.example/")

    def test_rejects_hostname_if_any_dns_answer_is_non_global(self):
        mixed_answers = [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443)),
            (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("fd00::8", 443, 0, 0)),
        ]
        with patch("main.socket.getaddrinfo", return_value=mixed_answers):
            with self.assertRaisesRegex(ValueError, "private and non-global"):
                main.validate_public_http_url("https://mixed.example/")

    def test_rejects_hostname_when_dns_resolution_fails(self):
        with patch("main.socket.getaddrinfo", side_effect=socket.gaierror("no answer")):
            with self.assertRaisesRegex(ValueError, "DNS could not be safely resolved"):
                main.validate_public_http_url("https://unresolvable.example/")

    def test_accepts_hostname_resolving_only_to_public_addresses(self):
        public_answer = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
        with patch("main.socket.getaddrinfo", return_value=public_answer):
            self.assertEqual(
                main.validate_public_http_url("https://example.com/"),
                "https://example.com/",
            )

    def test_requires_selector_for_wait_for(self):
        with self.assertRaisesRegex(ValueError, "selector required"):
            main.clean_browser_args({"action": "wait_for"})

    def test_accepts_wait_for_selector(self):
        self.assertEqual(
            main.clean_browser_args({"action": "wait_for", "selector": "#ready"}),
            {"action": "wait_for", "selector": "#ready"},
        )

    def test_rejects_unknown_browser_action(self):
        with self.assertRaisesRegex(ValueError, "unknown browser action"):
            main.clean_browser_args({"action": "download_all_secrets"})


class ModelFailoverTests(unittest.TestCase):
    def setUp(self):
        self.previous = dict(main.model_cooldowns)
        main.model_cooldowns.clear()

    def tearDown(self):
        main.model_cooldowns.clear()
        main.model_cooldowns.update(self.previous)

    def test_auto_candidates_include_only_explicit_free_models(self):
        catalog = [
            {"model_key": "provider:free-a", "free_tier": True},
            {"model_key": "provider:paid-b", "free_tier": False},
            {"model_key": "provider:unknown-c"},
        ]
        self.assertEqual(main.eligible_free_models(catalog, set(), now=100), ["provider:free-a"])

    def test_auto_candidates_skip_failed_and_cooling_models(self):
        main.model_cooldowns["provider:cooling"] = 200
        catalog = [
            {"model_key": "provider:failed", "free_tier": True},
            {"model_key": "provider:cooling", "free_tier": True},
            {"model_key": "provider:ready", "free_tier": True},
        ]
        self.assertEqual(main.eligible_free_models(catalog, {"provider:failed"}, now=100), ["provider:ready"])

    def test_quota_and_provider_outages_are_retryable(self):
        request = httpx.Request("POST", "https://provider.example/v1/chat/completions")
        for status in (402, 408, 425, 429, 500, 502, 503, 504):
            response = httpx.Response(status, request=request)
            error = httpx.HTTPStatusError("provider error", request=request, response=response)
            with self.subTest(status=status):
                self.assertTrue(main.is_retryable_model_error(error))

    def test_bad_request_and_auth_errors_are_not_retryable(self):
        request = httpx.Request("POST", "https://provider.example/v1/chat/completions")
        for status in (400, 401, 403, 404, 422):
            response = httpx.Response(status, request=request)
            error = httpx.HTTPStatusError("client error", request=request, response=response)
            with self.subTest(status=status):
                self.assertFalse(main.is_retryable_model_error(error))

    def test_network_timeout_is_retryable(self):
        self.assertTrue(main.is_retryable_model_error(httpx.TimeoutException("timeout")))


class WorkspaceIsolationTests(unittest.TestCase):
    def setUp(self):
        self.previous_workspace = main.WORKSPACE
        self.temp = tempfile.TemporaryDirectory()
        main.WORKSPACE = self.temp.name

    def tearDown(self):
        main.WORKSPACE = self.previous_workspace
        self.temp.cleanup()

    def test_user_workspaces_are_separate(self):
        a = main.user_path("user-a", "notes.txt")
        b = main.user_path("user-b", "notes.txt")
        self.assertNotEqual(a, b)
        self.assertTrue(a.startswith(os.path.join(self.temp.name, "user-a") + os.sep))
        self.assertTrue(b.startswith(os.path.join(self.temp.name, "user-b") + os.sep))

    def test_rejects_parent_traversal(self):
        with self.assertRaisesRegex(ValueError, "path escapes workspace"):
            main.user_path("user-a", "../../outside.txt")

    def test_rejects_symlink_escape(self):
        user_root = main.user_path("user-a", ".")
        outside = os.path.join(self.temp.name, "outside")
        os.makedirs(outside)
        os.symlink(outside, os.path.join(user_root, "escape"))
        with self.assertRaisesRegex(ValueError, "path escapes workspace"):
            main.user_path("user-a", "escape/secret.txt")


if __name__ == "__main__":
    unittest.main()
