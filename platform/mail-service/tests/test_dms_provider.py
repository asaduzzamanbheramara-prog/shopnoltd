import asyncio
import sys
from pathlib import Path

import pytest

SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

from app.core.config import settings
from app.providers import dms


def run(coro):
    return asyncio.run(coro)


def test_dms_provider_fails_closed_without_agent_credentials(monkeypatch):
    monkeypatch.setattr(settings, "dms_provisioner_url", "https://mail-provisioner.shopno-mail.svc")
    monkeypatch.setattr(settings, "dms_provisioner_token", "CHANGE_ME_DMS_TOKEN")
    with pytest.raises(dms.DMSProvisioningError, match="not configured"):
        run(dms.create_mailbox("alice@example.test", "a-long-random-password-123", 512, "mailbox-op-123456"))


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com",
        "http://mail-provisioner.shopno-mail.svc",
        "http://127.0.0.1:8080",
        "http://user:pass@mail-provisioner.shopno-mail.svc",
        "https://mail-provisioner.shopno-mail.svc/private-path",
        "https://mail-provisioner.shopno-mail.svc?redirect=https://example.com",
    ],
)
def test_dms_provider_rejects_non_internal_or_ambiguous_agent_urls(monkeypatch, url):
    monkeypatch.setattr(settings, "dms_provisioner_url", url)
    monkeypatch.setattr(settings, "dms_provisioner_token", "unit-test-token")
    with pytest.raises(dms.DMSProvisioningError, match="URL is invalid"):
        dms._configured()


@pytest.mark.parametrize(
    "address,password,quota",
    [
        ("not-an-email", "a-long-random-password-123", 512),
        ("alice @example.test", "a-long-random-password-123", 512),
        ("alice@example.test ", "a-long-random-password-123", 512),
        ("alice@example.test", "short", 512),
        ("alice@example.test", "a-long-random-password-123", 0),
    ],
)
def test_dms_provider_rejects_invalid_input_before_network(monkeypatch, address, password, quota):
    monkeypatch.setattr(settings, "dms_provisioner_url", "https://mail-provisioner.shopno-mail.svc")
    monkeypatch.setattr(settings, "dms_provisioner_token", "unit-test-token")

    class NoNetwork:
        def __init__(self, *args, **kwargs):
            raise AssertionError("network must not be used")

    monkeypatch.setattr(dms.httpx, "AsyncClient", NoNetwork)
    with pytest.raises(dms.DMSProvisioningError):
        run(dms.create_mailbox(address, password, quota, "mailbox-op-123456"))


def test_dms_provider_sends_authenticated_request_without_proxy_or_redirects(monkeypatch):
    monkeypatch.setattr(settings, "dms_provisioner_url", "https://mail-provisioner.shopno-mail.svc/")
    monkeypatch.setattr(settings, "dms_provisioner_token", "unit-test-token")
    captured = {}

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"status": "created", "address": "alice@example.test", "operation_id": "mailbox-op-123456"}

    class Client:
        def __init__(self, **kwargs):
            captured.update(kwargs)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, headers, json):
            captured.update(url=url, headers=headers, payload=json)
            return Response()

    monkeypatch.setattr(dms.httpx, "AsyncClient", Client)
    result = run(dms.create_mailbox("alice@example.test", "a-long-random-password-123", 512, "mailbox-op-123456"))

    assert result == {"status": "created", "address": "alice@example.test", "operation_id": "mailbox-op-123456"}
    assert captured["url"] == "https://mail-provisioner.shopno-mail.svc/v1/mailboxes"
    assert captured["headers"]["Authorization"] == "Bearer unit-test-token"
    assert captured["payload"]["password"] == "a-long-random-password-123"
    assert captured["payload"]["operation_id"] == "mailbox-op-123456"
    assert captured["trust_env"] is False
    assert captured["verify"] is True
    assert captured["follow_redirects"] is False
    assert "password" not in result


def test_dms_provider_rejects_wrong_operation_acknowledgement(monkeypatch):
    monkeypatch.setattr(settings, "dms_provisioner_url", "https://mail-provisioner.shopno-mail.svc")
    monkeypatch.setattr(settings, "dms_provisioner_token", "unit-test-token")

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"status": "created", "address": "alice@example.test", "operation_id": "different-operation"}

    class Client:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, *args, **kwargs):
            return Response()

    monkeypatch.setattr(dms.httpx, "AsyncClient", Client)
    with pytest.raises(dms.DMSProvisioningError, match="did not confirm"):
        run(dms.create_mailbox("alice@example.test", "a-long-random-password-123", 512, "mailbox-op-123456"))


def test_dms_provider_rejects_unconfirmed_response(monkeypatch):
    monkeypatch.setattr(settings, "dms_provisioner_url", "https://mail-provisioner.shopno-mail.svc")
    monkeypatch.setattr(settings, "dms_provisioner_token", "unit-test-token")

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"status": "created", "address": "other@example.test", "operation_id": "mailbox-op-123456"}

    class Client:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, *args, **kwargs):
            return Response()

    monkeypatch.setattr(dms.httpx, "AsyncClient", Client)
    with pytest.raises(dms.DMSProvisioningError, match="did not confirm"):
        run(dms.create_mailbox("alice@example.test", "a-long-random-password-123", 512, "mailbox-op-123456"))
