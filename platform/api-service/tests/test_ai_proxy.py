import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app.api import ai_proxy


def test_raw_token_verifies_bearer_token(monkeypatch):
    verify = AsyncMock(return_value={"sub": "user-1"})
    monkeypatch.setattr(ai_proxy, "verify_token", verify)
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials="user-jwt")

    result = asyncio.run(ai_proxy.raw_token(credentials))

    assert result == "user-jwt"
    verify.assert_awaited_once_with("user-jwt")


def test_raw_token_rejects_invalid_token(monkeypatch):
    monkeypatch.setattr(
        ai_proxy, "verify_token", AsyncMock(side_effect=ValueError("invalid"))
    )
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials="bad")

    try:
        asyncio.run(ai_proxy.raw_token(credentials))
    except HTTPException as exc:
        assert exc.status_code == 401
    else:
        raise AssertionError("invalid bearer token must be rejected")


def test_proxy_forwards_user_token_query_and_body(monkeypatch):
    calls = {}

    class FakeResponse:
        content = b'{"ok":true}'
        status_code = 202
        headers = {"content-type": "application/json; charset=utf-8"}

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def request(self, method, url, **kwargs):
            calls.update(method=method, url=url, kwargs=kwargs)
            return FakeResponse()

    async def body():
        return b'{"prompt":"hello"}'

    request = SimpleNamespace(
        headers={"accept": "application/json", "content-type": "application/json"},
        method="POST",
        query_params={"stream": "false"},
        body=body,
    )
    monkeypatch.setattr(ai_proxy, "AI", "https://ai.example")
    monkeypatch.setattr(ai_proxy.httpx, "AsyncClient", lambda **kwargs: FakeClient())

    response = asyncio.run(ai_proxy.proxy(request, "/api/v1/inference", "user-jwt"))

    assert response.status_code == 202
    assert response.body == b'{"ok":true}'
    assert calls["method"] == "POST"
    assert calls["url"] == "https://ai.example/api/v1/inference"
    assert calls["kwargs"]["headers"]["Authorization"] == "Bearer user-jwt"
    assert calls["kwargs"]["params"] == {"stream": "false"}
    assert calls["kwargs"]["content"] == b'{"prompt":"hello"}'
