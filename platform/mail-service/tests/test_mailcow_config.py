import asyncio

import pytest

from app.core import mailcow


def run(coro):
    return asyncio.run(coro)


@pytest.mark.parametrize(
    "url",
    [
        "",
        "http://mail.example.test/api/v1",
        "https:///api/v1",
        "https://user:pass@mail.example.test/api/v1",
        "https://mail.example.test/api/v1?token=secret",
        "https://mail.example.test/api/v1#fragment",
    ],
)
def test_invalid_or_missing_provider_url_fails_closed(monkeypatch, url):
    monkeypatch.setattr(mailcow.settings, "mailcow_api_url", url)
    monkeypatch.setattr(mailcow.settings, "mailcow_api_key", "real-looking-test-key")
    with pytest.raises(RuntimeError, match="HTTPS base URL"):
        mailcow._configured_provider()


@pytest.mark.parametrize("key", ["", "   ", "CHANGE_ME_MAILCOW_KEY", "changeme", "your_api_key"])
def test_missing_or_placeholder_key_fails_closed(monkeypatch, key):
    monkeypatch.setattr(mailcow.settings, "mailcow_api_url", "https://mail.example.test/api/v1")
    monkeypatch.setattr(mailcow.settings, "mailcow_api_key", key)
    with pytest.raises(RuntimeError, match="API key is not configured"):
        mailcow._configured_provider()


def test_provider_url_is_normalized(monkeypatch):
    monkeypatch.setattr(mailcow.settings, "mailcow_api_url", "https://mail.example.test/api/v1///")
    monkeypatch.setattr(mailcow.settings, "mailcow_api_key", "test-only-key")
    assert mailcow._configured_provider() == (
        "https://mail.example.test/api/v1",
        "test-only-key",
    )


def test_unsupported_action_is_rejected_before_network(monkeypatch):
    monkeypatch.setattr(mailcow.settings, "mailcow_api_url", "https://mail.example.test/api/v1")
    monkeypatch.setattr(mailcow.settings, "mailcow_api_key", "test-only-key")

    class NetworkMustNotBeUsed:
        def __init__(self, *args, **kwargs):
            raise AssertionError("network client must not be created for unsupported action")

    monkeypatch.setattr(mailcow.httpx, "AsyncClient", NetworkMustNotBeUsed)
    with pytest.raises(ValueError, match="Unsupported Mailcow action"):
        run(mailcow.call_mailcow("delete/domain", {}))
