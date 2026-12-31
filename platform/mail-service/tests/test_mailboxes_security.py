import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

# Allow pytest to run from the repository root or this service directory.
SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

from app.api import mailboxes


class FakeResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


class FakeSession:
    def __init__(self, domain):
        self.domain = domain
        self.added = []
        self.committed = False
        self.rolled_back = False
        self.refreshed = False

    async def execute(self, _statement):
        return FakeResult(self.domain)

    def add(self, value):
        self.added.append(value)

    async def flush(self):
        return None

    async def commit(self):
        self.committed = True

    async def rollback(self):
        self.rolled_back = True

    async def refresh(self, _value):
        self.refreshed = True


def run(coro):
    return asyncio.run(coro)


def setup(monkeypatch, provider):
    from app.core.config import settings
    monkeypatch.setattr(settings, "mail_provider", "mailcow")
    monkeypatch.setattr(settings, "mailbox_activation_enabled", True)
    domain = SimpleNamespace(id="domain-1", name="example.test", active=True)
    session = FakeSession(domain)
    monkeypatch.setattr(mailboxes, "call_mailcow", provider)
    return session


def test_mailbox_uses_random_provider_password_and_does_not_return_it(monkeypatch):
    captured = {}

    async def provider(action, payload):
        captured.update(action=action, payload=payload)
        return [{"type": "success", "msg": "mailbox added"}]

    session = setup(monkeypatch, provider)
    result = run(
        mailboxes.add(
            "domain-1",
            mailboxes.MailboxIn(local_part="alice", quota_mb=512),
            user={"tenant_id": "tenant-1"},
            s=session,
        )
    )

    assert captured["action"] == "add/mailbox"
    password = captured["payload"]["password"]
    assert password != "change-me-immediately"
    assert len(password) >= 32
    assert captured["payload"]["password2"] == password
    assert captured["payload"]["active"] == "0"
    assert "password" not in result
    assert result["active"] is False
    assert result["status"] == "pending_activation"
    assert result["activation_required"] is True
    assert session.committed is True
    assert session.rolled_back is False


def test_provider_exception_rolls_back_and_never_reports_success(monkeypatch):
    async def provider(_action, _payload):
        raise RuntimeError("provider unavailable")

    session = setup(monkeypatch, provider)
    with pytest.raises(HTTPException) as raised:
        run(
            mailboxes.add(
                "domain-1",
                mailboxes.MailboxIn(local_part="alice", quota_mb=512),
                user={"tenant_id": "tenant-1"},
                s=session,
            )
        )

    assert raised.value.status_code == 502
    assert "provider unavailable" not in raised.value.detail
    assert session.rolled_back is True
    assert session.committed is False


@pytest.mark.parametrize(
    "provider_response",
    [
        [{"type": "error", "msg": "mailbox already exists"}],
        {"success": True},
        [],
    ],
)
def test_provider_non_success_response_rolls_back(monkeypatch, provider_response):
    async def provider(_action, _payload):
        return provider_response

    session = setup(monkeypatch, provider)
    with pytest.raises(HTTPException) as raised:
        run(
            mailboxes.add(
                "domain-1",
                mailboxes.MailboxIn(local_part="alice", quota_mb=512),
                user={"tenant_id": "tenant-1"},
                s=session,
            )
        )

    assert raised.value.status_code == 502
    assert session.rolled_back is True
    assert session.committed is False


def test_nonpositive_quota_is_rejected_before_provider_call(monkeypatch):
    calls = []

    async def provider(action, payload):
        calls.append((action, payload))
        return [{"type": "success", "msg": "mailbox added"}]

    session = setup(monkeypatch, provider)
    with pytest.raises(HTTPException) as raised:
        run(
            mailboxes.add(
                "domain-1",
                mailboxes.MailboxIn(local_part="alice", quota_mb=0),
                user={"tenant_id": "tenant-1"},
                s=session,
            )
        )

    assert raised.value.status_code == 422
    assert calls == []
    assert session.committed is False



def test_mailcow_placeholder_key_fails_closed_before_network_call(monkeypatch):
    from app.core import mailcow

    monkeypatch.setattr(mailcow.settings, "mailcow_api_key", "CHANGE_ME_MAILCOW_KEY")

    class NetworkMustNotBeUsed:
        def __init__(self, *args, **kwargs):
            raise AssertionError("network client must not be created with a placeholder key")

    monkeypatch.setattr(mailcow.httpx, "AsyncClient", NetworkMustNotBeUsed)
    with pytest.raises(RuntimeError, match="API key is not configured"):
        run(mailcow.call_mailcow("add/mailbox", {"local_part": "alice"}))


def test_mailcow_blank_key_fails_closed(monkeypatch):
    from app.core import mailcow

    monkeypatch.setattr(mailcow.settings, "mailcow_api_key", "   ")
    with pytest.raises(RuntimeError, match="API key is not configured"):
        run(mailcow.call_mailcow("add/mailbox", {"local_part": "alice"}))

def test_mailbox_listing_requires_admin_authentication():
    import inspect
    from fastapi.params import Depends

    parameter = inspect.signature(mailboxes.list_mb).parameters["user"]
    assert isinstance(parameter.default, Depends)
    assert parameter.default.dependency is mailboxes.admin


def test_admin_can_assign_existing_mailbox_owner(monkeypatch):
    from types import SimpleNamespace
    from app.schemas.schemas import MailboxOwnerIn

    mailbox = SimpleNamespace(
        id="mailbox-1",
        full_address="alice@example.test",
        owner_user_id=None,
    )
    session = FakeSession(mailbox)
    result = run(
        mailboxes.assign_owner(
            "mailbox-1",
            MailboxOwnerIn(owner_user_id="keycloak-subject-1"),
            user={"tenant_id": "tenant-1"},
            s=session,
        )
    )
    assert mailbox.owner_user_id == "keycloak-subject-1"
    assert result["owner_user_id"] == "keycloak-subject-1"
    assert session.committed is True


def test_mailbox_owner_assignment_requires_admin_dependency():
    import inspect
    from fastapi.params import Depends

    parameter = inspect.signature(mailboxes.assign_owner).parameters["user"]
    assert isinstance(parameter.default, Depends)
    assert parameter.default.dependency is mailboxes.admin



def test_mailcow_unconfigured_endpoint_fails_closed_before_network_call(monkeypatch):
    from app.core import mailcow

    monkeypatch.setattr(mailcow.settings, "mailcow_api_key", "configured-test-key")
    monkeypatch.setattr(mailcow.settings, "mailcow_api_url", "")

    class NetworkMustNotBeUsed:
        def __init__(self, *args, **kwargs):
            raise AssertionError("network client must not be created without a provider URL")

    monkeypatch.setattr(mailcow.httpx, "AsyncClient", NetworkMustNotBeUsed)
    with pytest.raises(RuntimeError, match="API URL is not configured"):
        run(mailcow.call_mailcow("add/mailbox", {"local_part": "alice"}))


def test_platform_admin_realm_role_is_accepted(monkeypatch):
    from app.core import security

    async def claims(_token):
        return {"realm_access": {"roles": ["platform_admin"]}, "resource_access": {}}

    monkeypatch.setattr(security, "verify_token", claims)
    result = run(security.verify_token_admin("signed-test-token"))
    assert "platform_admin" in result["realm_access"]["roles"]


def test_unrelated_client_admin_role_is_not_accepted(monkeypatch):
    from app.core import security

    async def claims(_token):
        return {
            "realm_access": {"roles": ["customer"]},
            "resource_access": {"unrelated-client": {"roles": ["admin"]}},
        }

    monkeypatch.setattr(security, "verify_token", claims)
    with pytest.raises(HTTPException) as raised:
        run(security.verify_token_admin("signed-test-token"))
    assert raised.value.status_code == 403


class SequenceSession(FakeSession):
    def __init__(self, results):
        super().__init__(None)
        self.results = list(results)

    async def execute(self, _statement):
        return FakeResult(self.results.pop(0))


def test_admin_can_assign_exactly_one_free_mailbox_to_a_user():
    from app.schemas.schemas import MailboxOwnerIn

    mailbox = SimpleNamespace(
        id="mailbox-free-1",
        full_address="alice@example.test",
        owner_user_id=None,
        is_free=False,
    )
    free_domain = SimpleNamespace(id="domain-1", owner_user_id="keycloak-user-1", is_free=True)
    session = SequenceSession([mailbox, free_domain, None])
    result = run(
        mailboxes.assign_owner(
            "mailbox-free-1",
            MailboxOwnerIn(owner_user_id="keycloak-user-1", is_free=True),
            user={"realm_access": {"roles": ["platform_admin"]}},
            s=session,
        )
    )
    assert mailbox.owner_user_id == "keycloak-user-1"
    assert mailbox.is_free is True
    assert result["is_free"] is True
    assert session.committed is True


def test_admin_can_unassign_mailbox_and_clear_free_entitlement():
    from app.schemas.schemas import MailboxOwnerIn

    mailbox = SimpleNamespace(
        id="mailbox-1",
        full_address="alice@example.test",
        owner_user_id="keycloak-user-1",
        is_free=True,
        domain_id="domain-1",
    )
    session = FakeSession(mailbox)
    result = run(
        mailboxes.assign_owner(
            "mailbox-1",
            MailboxOwnerIn(owner_user_id="", is_free=False),
            user={"realm_access": {"roles": ["platform_admin"]}},
            s=session,
        )
    )
    assert mailbox.owner_user_id is None
    assert mailbox.is_free is False
    assert result["owner_user_id"] is None
    assert result["is_free"] is False
    assert session.committed is True


def test_second_free_mailbox_for_same_user_is_rejected():
    from app.schemas.schemas import MailboxOwnerIn

    mailbox = SimpleNamespace(
        id="mailbox-free-2",
        full_address="alice2@example.test",
        owner_user_id=None,
        is_free=False,
    )
    existing = SimpleNamespace(id="mailbox-free-1")
    free_domain = SimpleNamespace(id="domain-1", owner_user_id="keycloak-user-1", is_free=True)
    session = SequenceSession([mailbox, free_domain, existing])
    with pytest.raises(HTTPException) as raised:
        run(
            mailboxes.assign_owner(
                "mailbox-free-2",
                MailboxOwnerIn(owner_user_id="keycloak-user-1", is_free=True),
                user={"realm_access": {"roles": ["platform_admin"]}},
                s=session,
            )
        )
    assert raised.value.status_code == 409
    assert session.committed is False


def test_mailbox_model_has_partial_unique_index_for_one_free_mailbox_per_user():
    from app.models.models import Mailbox

    index = next(
        item for item in Mailbox.__table__.indexes
        if item.name == "uq_mailboxes_one_free_per_user"
    )
    assert index.unique is True
    assert "owner_user_id" in [column.name for column in index.columns]
    assert index.dialect_options["postgresql"]["where"] is not None


def test_free_mailbox_creation_requires_owner_before_provider_call(monkeypatch):
    calls = []

    async def provider(action, payload):
        calls.append((action, payload))
        return [{"type": "success", "msg": "mailbox added"}]

    session = setup(monkeypatch, provider)
    with pytest.raises(HTTPException) as raised:
        run(
            mailboxes.add(
                "domain-1",
                mailboxes.MailboxIn(local_part="alice", is_free=True),
                user={"tenant_id": "tenant-1"},
                s=session,
            )
        )
    assert raised.value.status_code == 422
    assert calls == []


def test_mailcow_http_endpoint_fails_closed_before_network_call(monkeypatch):
    from app.core import mailcow

    monkeypatch.setattr(mailcow.settings, "mailcow_api_key", "configured-test-key")
    monkeypatch.setattr(mailcow.settings, "mailcow_api_url", "http://mail.example.test/api/v1")

    class NetworkMustNotBeUsed:
        def __init__(self, *args, **kwargs):
            raise AssertionError("API key must never be sent over plaintext HTTP")

    monkeypatch.setattr(mailcow.httpx, "AsyncClient", NetworkMustNotBeUsed)
    with pytest.raises(RuntimeError, match="must use HTTPS"):
        run(mailcow.call_mailcow("add/mailbox", {"local_part": "alice"}))


def test_smtp_only_provider_cannot_create_imap_mailbox(monkeypatch):
    from app.core.config import settings

    calls = []

    async def provider(action, payload):
        calls.append((action, payload))
        return [{"type": "success", "msg": "unexpected"}]

    session = setup(monkeypatch, provider)
    monkeypatch.setattr(settings, "mail_provider", "smtp")
    with pytest.raises(HTTPException) as raised:
        run(
            mailboxes.add(
                "domain-1",
                mailboxes.MailboxIn(local_part="alice", quota_mb=512),
                user={"tenant_id": "tenant-1"},
                s=session,
            )
        )

    assert raised.value.status_code == 503
    assert calls == []
    assert session.added == []
    assert session.committed is False


def test_mailcow_provider_still_cannot_create_mailbox_without_verified_activation(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "mail_provider", "mailcow")
    monkeypatch.setattr(settings, "mailbox_activation_enabled", False)
    calls = []

    async def provider(action, payload):
        calls.append((action, payload))
        return [{"type": "success", "msg": "unexpected"}]

    session = setup(monkeypatch, provider)
    with pytest.raises(HTTPException) as raised:
        run(
            mailboxes.add(
                "domain-1",
                mailboxes.MailboxIn(local_part="alice", quota_mb=512),
                user={"tenant_id": "tenant-1"},
                s=session,
            )
        )

    assert raised.value.status_code == 503
    assert "verified owner activation" in raised.value.detail
    assert calls == []
    assert session.added == []
    assert session.committed is False
