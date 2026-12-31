"""Regression tests for pooled and streaming API proxy behavior."""

import asyncio
import json
import httpx
from fastapi import FastAPI, HTTPException
from starlette.requests import Request
from starlette.responses import StreamingResponse

from app.api import ai_proxy
from app.core.http_client import get_outbound_http_client


def _request(app, *, path="/ai/inference/stream", body=b'{"prompt":"test"}'):
    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"trace=1",
        "headers": [
            (b"content-type", b"application/json"),
            (b"accept", b"text/event-stream"),
        ],
        "server": ("testserver", 80),
        "client": ("127.0.0.1", 12345),
        "app": app,
    }
    return Request(scope, receive)


def test_outbound_client_is_application_scoped():
    app = FastAPI()
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(200)))
    app.state.outbound_http = client
    request = _request(app)

    assert get_outbound_http_client(request) is client

    asyncio.run(client.aclose())


def test_ai_stream_proxy_returns_streaming_response_and_forwards_auth():
    async def run():
        observed = {}

        class EventStream(httpx.AsyncByteStream):
            async def __aiter__(self):
                yield b"data: first\n\n"
                yield b"data: second\n\n"

        async def handler(request):
            observed["url"] = str(request.url)
            observed["authorization"] = request.headers.get("authorization")
            observed["body"] = await request.aread()
            return httpx.Response(
                200,
                headers={
                    "content-type": "text/event-stream",
                    "cache-control": "no-cache",
                },
                stream=EventStream(),
            )

        app = FastAPI()
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        app.state.outbound_http = client
        request = _request(app)
        original_ai = ai_proxy.AI
        ai_proxy.AI = "https://ai.example.test"
        try:
            response = await ai_proxy.proxy(
                request,
                "/api/v1/inference/stream",
                "test-bearer-token",
            )
            assert isinstance(response, StreamingResponse)
            chunks = [chunk async for chunk in response.body_iterator]
            assert b"".join(chunks) == b"data: first\n\ndata: second\n\n"
            assert response.status_code == 200
            assert response.headers["content-type"] == "text/event-stream"
            assert response.headers["cache-control"] == "no-cache"
            assert observed["url"] == "https://ai.example.test/api/v1/inference/stream?trace=1"
            assert observed["authorization"] == "Bearer test-bearer-token"
            assert observed["body"] == b'{"prompt":"test"}'
        finally:
            ai_proxy.AI = original_ai
            await client.aclose()

    asyncio.run(run())


def test_ai_proxy_returns_upstream_status_and_body():
    async def run():
        async def handler(request):
            return httpx.Response(
                429,
                headers={"content-type": "application/json; charset=utf-8"},
                json={"detail": "rate limited"},
            )

        app = FastAPI()
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        app.state.outbound_http = client
        request = _request(app, path="/ai/inference")
        original_ai = ai_proxy.AI
        ai_proxy.AI = "https://ai.example.test"
        try:
            response = await ai_proxy.proxy(request, "/api/v1/inference", "test-token")
            assert response.status_code == 429
            assert response.body == b'{"detail": "rate limited"}'
        finally:
            ai_proxy.AI = original_ai
            await client.aclose()

    asyncio.run(run())


def test_ai_proxy_maps_pool_exhaustion_to_service_unavailable():
    async def run():
        async def handler(request):
            raise httpx.PoolTimeout("outbound connection pool exhausted", request=request)

        app = FastAPI()
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        app.state.outbound_http = client
        original_ai = ai_proxy.AI
        ai_proxy.AI = "https://ai.example.test"
        try:
            for upstream_path, request_path in (
                ("/api/v1/inference", "/ai/inference"),
                ("/api/v1/inference/stream", "/ai/inference/stream"),
            ):
                request = _request(app, path=request_path)
                try:
                    await ai_proxy.proxy(request, upstream_path, "test-token")
                except HTTPException as exc:
                    assert exc.status_code == 503
                    assert exc.detail == "AI service unavailable"
                else:
                    raise AssertionError("pool exhaustion must return HTTP 503")
        finally:
            ai_proxy.AI = original_ai
            await client.aclose()

    asyncio.run(run())


def test_service_health_checks_reuse_application_client(monkeypatch):
    async def run():
        from app.services import services

        observed = []

        async def handler(request):
            observed.append(str(request.url))
            return httpx.Response(200)

        app = FastAPI()
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        app.state.outbound_http = client
        request = _request(app)
        monkeypatch.setattr(services, "SERVICE_NAMES", ("auth", "payment"))
        monkeypatch.setattr(services, "service_url", lambda name: f"https://{name}.example.test")
        try:
            result = await services.health(request)
            assert result == {"auth": "ok", "payment": "ok"}
            assert observed == [
                "https://auth.example.test/healthz",
                "https://payment.example.test/healthz",
            ]
        finally:
            await client.aclose()

    asyncio.run(run())


def test_authenticated_blog_proxy_reuses_application_client(monkeypatch):
    async def run():
        from app.api import v2_blog_user

        observed = {}

        async def handler(request):
            observed["url"] = str(request.url)
            observed["authorization"] = request.headers.get("authorization")
            return httpx.Response(200, json={"posts": []})

        app = FastAPI()
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        app.state.outbound_http = client
        request = _request(app, path="/blog/mine")
        monkeypatch.setattr(v2_blog_user, "SOCIAL", "https://social.example.test")
        try:
            result = await v2_blog_user.call(request, "/api/v1/blog/mine", "blog-token")
            assert result == {"posts": []}
            assert observed == {
                "url": "https://social.example.test/api/v1/blog/mine",
                "authorization": "Bearer blog-token",
            }
        finally:
            await client.aclose()

    asyncio.run(run())


def test_work_escrow_uses_shared_client_and_internal_auth(monkeypatch):
    async def run():
        from app.services import work_escrow

        observed = {}

        async def handler(request):
            observed["url"] = str(request.url)
            observed["auth"] = request.headers.get("x-work-escrow-api-key")
            observed["payload"] = await request.aread()
            return httpx.Response(200, json={"status": "reserved"})

        monkeypatch.setenv("WORK_ESCROW_INTERNAL_API_KEY", "test-internal-key")
        monkeypatch.setattr(work_escrow, "PAYMENTS", "https://payments.example.test")
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        try:
            result = await work_escrow._request(
                "reserve", {"work_id": "work-1"}, http_client=client
            )
            assert result == {"status": "reserved"}
            assert observed["url"] == "https://payments.example.test/api/v1/internal/work-escrow/reserve"
            assert observed["auth"] == "test-internal-key"
            assert json.loads(observed["payload"]) == {"work_id": "work-1"}
        finally:
            await client.aclose()

    asyncio.run(run())


def test_work_escrow_pool_timeout_returns_retryable_503(monkeypatch):
    async def run():
        from app.services import work_escrow

        async def handler(request):
            raise httpx.PoolTimeout("outbound pool exhausted", request=request)

        monkeypatch.setenv("WORK_ESCROW_INTERNAL_API_KEY", "test-internal-key")
        monkeypatch.setattr(work_escrow, "PAYMENTS", "https://payments.example.test")
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        try:
            try:
                await work_escrow._request(
                    "reserve", {"work_id": "work-1"}, http_client=client
                )
            except HTTPException as exc:
                assert exc.status_code == 503
                assert "payment service unavailable" in exc.detail
            else:
                raise AssertionError("pool timeout must return HTTP 503")
        finally:
            await client.aclose()

    asyncio.run(run())
