import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

REPO_ROOT = Path(__file__).resolve().parents[3]
SERVICE_ROOT = REPO_ROOT / "platform" / "oauth-service"
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))
if str(REPO_ROOT / "shared" / "libraries" / "python") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "shared" / "libraries" / "python"))

from app.api import users
from app.core.config import settings


class FakeResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


class FakeSession:
    def __init__(self, user=None):
        self.user = user
        self.execute_calls = 0

    async def execute(self, statement):
        self.execute_calls += 1
        return FakeResult(self.user)


def call_endpoint(subject="kc-user-123", header="internal-test-key", session=None):
    return asyncio.run(
        users.mailbox_membership(
            keycloak_id=subject,
            x_account_provisioning_key=header,
            s=session or FakeSession(),
        )
    )


def test_membership_endpoint_requires_configured_shared_key(monkeypatch):
    monkeypatch.setattr(settings, "account_provisioning_internal_key", "")
    session = FakeSession()
    with pytest.raises(HTTPException) as exc:
        call_endpoint(session=session)
    assert exc.value.status_code == 401
    assert session.execute_calls == 0


@pytest.mark.parametrize("header", [None, "", "wrong-key"])
def test_membership_endpoint_rejects_missing_or_wrong_key(monkeypatch, header):
    monkeypatch.setattr(settings, "account_provisioning_internal_key", "internal-test-key")
    session = FakeSession()
    with pytest.raises(HTTPException) as exc:
        call_endpoint(header=header, session=session)
    assert exc.value.status_code == 401
    assert session.execute_calls == 0


@pytest.mark.parametrize("subject", ["../admin", "user?x=1", "user#fragment", "bad subject", "x" * 65])
def test_membership_endpoint_rejects_unsafe_subject(monkeypatch, subject):
    monkeypatch.setattr(settings, "account_provisioning_internal_key", "internal-test-key")
    session = FakeSession()
    with pytest.raises(HTTPException) as exc:
        call_endpoint(subject=subject, session=session)
    assert exc.value.status_code == 404
    assert session.execute_calls == 0


@pytest.mark.parametrize(
    "user",
    [
        None,
        SimpleNamespace(keycloak_id="kc-user-123", tenant_id="tenant-1", active=False),
        SimpleNamespace(keycloak_id="kc-user-123", tenant_id=None, active=True),
        SimpleNamespace(keycloak_id="kc-user-123", tenant_id="", active=True),
    ],
)
def test_membership_endpoint_fails_closed_for_missing_inactive_or_unscoped_user(
    monkeypatch, user
):
    monkeypatch.setattr(settings, "account_provisioning_internal_key", "internal-test-key")
    with pytest.raises(HTTPException) as exc:
        call_endpoint(session=FakeSession(user))
    assert exc.value.status_code == 404


def test_membership_endpoint_returns_only_minimum_active_membership(monkeypatch):
    monkeypatch.setattr(settings, "account_provisioning_internal_key", "internal-test-key")
    user = SimpleNamespace(
        keycloak_id="kc-user-123",
        tenant_id="tenant-1",
        active=True,
        email="private@example.com",
        roles=["admin"],
    )
    result = call_endpoint(session=FakeSession(user))
    assert result == {
        "keycloak_id": "kc-user-123",
        "tenant_id": "tenant-1",
        "active": True,
    }
    assert "email" not in result
    assert "roles" not in result
