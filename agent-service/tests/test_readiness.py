"""Regression tests for Shopno Agent liveness and dependency readiness."""

import asyncio
import os
import unittest
from unittest.mock import AsyncMock, patch

# Keep test imports isolated from any developer or production configuration.
os.environ.setdefault("WORKSPACE", "/tmp/shopno-agent-readiness-tests")
os.environ.setdefault("LITELLM_URL", "")
os.environ.setdefault("LITELLM_KEY", "")
os.environ.setdefault("AGENT_REDIS_URL", "")

import main as agent_main


class _Response:
    def __init__(self, status_code):
        self.status_code = status_code


class _Client:
    def __init__(self, status_code):
        self.status_code = status_code

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def get(self, url, headers=None):
        return _Response(self.status_code)


class ReadinessProbeTests(unittest.IsolatedAsyncioTestCase):
    async def test_http_probe_accepts_success_only(self):
        for status in (200, 204, 299):
            with self.subTest(status=status), patch.object(
                agent_main.httpx, "AsyncClient", return_value=_Client(status)
            ):
                self.assertTrue(await agent_main._ready_http("https://dependency.example/health"))

    async def test_http_probe_rejects_redirect_and_error(self):
        for status in (301, 302, 401, 403, 404, 500):
            with self.subTest(status=status), patch.object(
                agent_main.httpx, "AsyncClient", return_value=_Client(status)
            ):
                self.assertFalse(await agent_main._ready_http("https://dependency.example/health"))

    async def test_http_probe_accepts_auth_required_for_protected_catalog(self):
        for status in (401, 403):
            with self.subTest(status=status), patch.object(
                agent_main.httpx, "AsyncClient", return_value=_Client(status)
            ):
                self.assertTrue(
                    await agent_main._ready_http(
                        "https://catalog.example/models", allow_auth_required=True
                    )
                )

    async def test_http_probe_rejects_missing_url_and_network_error(self):
        self.assertFalse(await agent_main._ready_http(""))
        with patch.object(
            agent_main.httpx,
            "AsyncClient",
            side_effect=agent_main.httpx.ConnectError("private test detail"),
        ):
            self.assertFalse(await agent_main._ready_http("https://dependency.example/health"))

    async def test_browser_probe_requires_configured_websocket_endpoint(self):
        with patch.object(agent_main, "BROWSER_MODE", "cdp"), patch.object(
            agent_main, "BROWSER_WS_ENDPOINT", ""
        ):
            self.assertFalse(await agent_main._ready_browser_runtime())

    async def test_browser_probe_accepts_local_mode(self):
        with patch.object(agent_main, "BROWSER_MODE", "local"):
            self.assertTrue(await agent_main._ready_browser_runtime())

    async def test_redis_probe_requires_ping_success(self):
        class RedisOK:
            async def ping(self):
                return True

        with patch.object(agent_main, "redis_client", RedisOK()), patch.object(
            agent_main, "AGENT_REDIS_URL", "redis://cache.example:6379"
        ):
            self.assertTrue(await agent_main._ready_redis())

        class RedisDown:
            async def ping(self):
                raise OSError("private test detail")

        with patch.object(agent_main, "redis_client", RedisDown()), patch.object(
            agent_main, "AGENT_REDIS_URL", "redis://cache.example:6379"
        ):
            self.assertFalse(await agent_main._ready_redis())

    async def test_redis_probe_rejects_kubernetes_only_endpoint(self):
        class RedisOK:
            async def ping(self):
                return True

        with patch.object(agent_main, "redis_client", RedisOK()), patch.object(
            agent_main, "AGENT_REDIS_URL", "redis://cache.default.svc.cluster.local:6379"
        ):
            self.assertFalse(await agent_main._ready_redis())

    async def test_redis_probe_accepts_in_cluster_service_dns_when_ping_succeeds(self):
        class RedisOK:
            async def ping(self):
                return True

        with (
            patch.object(agent_main, "redis_client", RedisOK()),
            patch.object(agent_main, "AGENT_REDIS_URL", "redis://cache.default.svc.cluster.local:6379"),
            patch.dict(os.environ, {"KUBERNETES_SERVICE_HOST": "10.43.0.1"}),
        ):
            self.assertTrue(await agent_main._ready_redis())

    async def test_health_is_liveness_only(self):
        self.assertEqual(agent_main.health(), {"status": "ok"})

    async def test_readiness_runs_probes_and_exposes_only_boolean_results(self):
        async def healthy(*args, **kwargs):
            await asyncio.sleep(0)
            return True

        with (
            patch.object(agent_main, "_ready_http", new=healthy),
            patch.object(agent_main, "_ready_browser_runtime", new=healthy),
            patch.object(agent_main, "_ready_redis", new=healthy),
            patch.object(agent_main, "LITELLM_URL", "https://gateway.example"),
            patch.object(agent_main, "LITELLM_KEY", "never-return-this-secret"),
            patch.object(agent_main, "AI_MODEL_CATALOG_URL", "https://catalog.example"),
            patch.object(agent_main, "JWKS_URL", "https://auth.example/jwks"),
            patch.object(agent_main, "AFFILIATE_API_URL", ""),
        ):
            result = await agent_main.readiness()

        self.assertEqual(result["status"], "ready")
        self.assertNotIn("affiliate_api", result["checks"])
        self.assertTrue(all(isinstance(value, bool) for value in result["checks"].values()))
        self.assertNotIn("never-return-this-secret", repr(result))

    async def test_optional_affiliate_probe_does_not_gate_readiness(self):
        async def probe(url, headers=None, allow_auth_required=False):
            return url != "https://affiliate.example"

        async def healthy():
            return True

        with (
            patch.object(agent_main, "_ready_http", new=probe),
            patch.object(agent_main, "_ready_browser_runtime", new=healthy),
            patch.object(agent_main, "_ready_redis", new=healthy),
            patch.object(agent_main, "LITELLM_URL", "https://gateway.example"),
            patch.object(agent_main, "LITELLM_KEY", "test-key"),
            patch.object(agent_main, "AI_MODEL_CATALOG_URL", "https://catalog.example"),
            patch.object(agent_main, "JWKS_URL", "https://auth.example/jwks"),
            patch.object(agent_main, "AFFILIATE_API_URL", "https://affiliate.example"),
        ):
            result = await agent_main.readiness()

        self.assertEqual(result["status"], "ready")
        self.assertFalse(result["checks"]["affiliate_api"])


if __name__ == "__main__":
    unittest.main()
