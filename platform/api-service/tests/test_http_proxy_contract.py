"""Regression tests for pooled and streaming API proxy behavior."""

import asyncio
import httpx
from fastapi import FastAPI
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
