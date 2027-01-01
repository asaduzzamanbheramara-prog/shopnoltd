import base64
import json
import sys
from pathlib import Path

import pytest

SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

from app.providers import domain_authorization


def test_authorization_is_signed_and_scoped(monkeypatch):
    monkeypatch.setattr(domain_authorization.settings, "dms_domain_authorization_key", "x" * 48)
    token = domain_authorization.issue_domain_authorization(
        "Example.COM", "tenant-1", "owner-1", "mailbox-op-123456", "create"
    )
    encoded, signature = token.split(".")
    claims = json.loads(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
    assert claims["iss"] == "shopnoltd-mail-service"
    assert claims["aud"] == "dms-mail-provisioner"
    assert claims["domain"] == "example.com"
    assert claims["tenant_id"] == "tenant-1"
    assert claims["owner_user_id"] == "owner-1"
    assert claims["operation_id"] == "mailbox-op-123456"
    assert claims["action"] == "create"
    assert claims["exp"] - claims["iat"] == 180
    assert signature


def test_authorization_fails_closed_without_key(monkeypatch):
    monkeypatch.setattr(domain_authorization.settings, "dms_domain_authorization_key", "")
    with pytest.raises(RuntimeError):
        domain_authorization.issue_domain_authorization(
            "example.com", "tenant-1", "owner-1", "mailbox-op-123456", "create"
        )


@pytest.mark.parametrize("domain", ["localhost", "not a domain", "-bad.example.com", "x" * 254])
def test_authorization_rejects_invalid_domain(domain, monkeypatch):
    monkeypatch.setattr(domain_authorization.settings, "dms_domain_authorization_key", "x" * 48)
    with pytest.raises(ValueError):
        domain_authorization.issue_domain_authorization(
            domain, "tenant-1", "owner-1", "mailbox-op-123456", "create"
        )


def test_authorization_rejects_invalid_scope_and_action(monkeypatch):
    monkeypatch.setattr(domain_authorization.settings, "dms_domain_authorization_key", "x" * 48)
    with pytest.raises(ValueError):
        domain_authorization.issue_domain_authorization(
            "example.com", "", "owner-1", "mailbox-op-123456", "create"
        )
    with pytest.raises(ValueError):
        domain_authorization.issue_domain_authorization(
            "example.com", "tenant-1", "owner-1", "mailbox-op-123456", "delete"
        )
