import asyncio
from unittest.mock import AsyncMock, patch

import httpx
from fastapi import HTTPException

from app.api import v1


def _fake_client(statuses, attempts):
    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return False

        async def request(self, method, url, headers=None, **kwargs):
            attempts.append((method, url))
            status = statuses.pop(0)
            request = httpx.Request(method, url)
            if status == 200:
                return httpx.Response(200, json={"ok": True}, request=request)
            return httpx.Response(status, text="upstream response", request=request)

    return FakeAsyncClient


def test_authenticated_get_retries_transient_gateway_errors():
    attempts = []
    fake_client = _fake_client([502, 503, 200], attempts)

    async def run():
        with (
            patch.object(v1.httpx, "AsyncClient", fake_client),
            patch.object(v1.asyncio, "sleep", new=AsyncMock()),
        ):
            return await v1.call("GET", "https://upstream.example/wallet", "user-token")

    result = asyncio.run(run())
    assert result == {"ok": True}
    assert len(attempts) == 3
    assert all(method == "GET" for method, _ in attempts)


def test_public_get_retries_transient_gateway_503():
    attempts = []
    fake_client = _fake_client([503, 200], attempts)

    async def run():
        with (
            patch.object(v1.httpx, "AsyncClient", fake_client),
            patch.object(v1.asyncio, "sleep", new=AsyncMock()),
        ):
            return await v1.public_call("GET", "https://upstream.example/catalog")

    result = asyncio.run(run())
    assert result == {"ok": True}
    assert len(attempts) == 2


def test_state_changing_post_is_never_replayed_after_gateway_502():
    attempts = []
    fake_client = _fake_client([502, 200], attempts)

    async def run():
        with patch.object(v1.httpx, "AsyncClient", fake_client):
            return await v1.call("POST", "https://upstream.example/transfer", "user-token", json={"amount": 1})

    try:
        asyncio.run(run())
    except HTTPException as exc:
        assert exc.status_code == 502
    else:
        raise AssertionError("A failed upstream POST must surface its error")
    assert len(attempts) == 1


def test_authentication_failure_is_not_retried():
    attempts = []
    fake_client = _fake_client([401, 200], attempts)

    async def run():
        with patch.object(v1.httpx, "AsyncClient", fake_client):
            return await v1.call("GET", "https://upstream.example/private", "user-token")

    try:
        asyncio.run(run())
    except HTTPException as exc:
        assert exc.status_code == 401
    else:
        raise AssertionError("An upstream 401 must remain an authorization error")
    assert len(attempts) == 1
