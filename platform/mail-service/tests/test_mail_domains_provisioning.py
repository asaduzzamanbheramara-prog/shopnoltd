import asyncio
import inspect
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.params import Depends

REPO_ROOT = Path(__file__).resolve().parents[3]
SERVICE_ROOT = REPO_ROOT / "platform" / "mail-service"
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))
if str(REPO_ROOT / "shared" / "libraries" / "python") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "shared" / "libraries" / "python"))

from app.api import domains


class Result:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value

    def scalars(self):
        return self

    def all(self):
        return [] if self.value is None else [self.value]


class Session:
    def __init__(self, value=None):
        self.value = value
        self.added = []
        self.commits = 0
        self.rollbacks = 0

    async def execute(self, _statement):
        return Result(self.value)

    def add(self, item):
        self.added.append(item)
        self.value = item

    async def commit(self):
        self.commits += 1

    async def refresh(self, _item):
        return None

    async def rollback(self):
        self.rollbacks += 1


def run(coro):
    return asyncio.run(coro)


def test_register_domain_creates_unique_dns_txt_challenge():
    session = Session()
    result = run(domains.add(
        domains.DomainIn(name="Example.COM."),
        user={"sub": "user-1", "tenant_id": "tenant-1"},
        s=session,
    ))
    assert result["name"] == "example.com"
    assert result["verification_status"] == "pending"
    assert result["txt_name"] == "_shopnoltd-verify.example.com"
    assert len(result["txt_value"]) >= 32
    assert session.added[0].active is False
    assert session.added[0].owner_user_id == "user-1"
    assert session.commits == 1


def test_domain_name_rejects_invalid_or_platform_domain():
    for name in ("not a domain", "localhost", "shopnoltd.dpdns.org", "-bad.example.com"):
        with pytest.raises(HTTPException):
            run(domains.add(
                domains.DomainIn(name=name),
                user={"sub": "user-1", "tenant_id": "tenant-1"},
                s=Session(),
            ))


def test_domain_registration_requires_tenant_and_user_identity():
    with pytest.raises(HTTPException) as caught:
        run(domains.add(
            domains.DomainIn(name="example.com"),
            user={"sub": "user-1"},
            s=Session(),
        ))
    assert caught.value.status_code == 401


def test_existing_domain_owned_by_another_user_is_not_disclosed():
    existing = SimpleNamespace(
        id="domain-1", name="example.com", tenant_id="tenant-2",
        owner_user_id="other-user", verification_status="pending",
        verification_token="not-returned",
    )
    with pytest.raises(HTTPException) as caught:
        run(domains.add(
            domains.DomainIn(name="example.com"),
            user={"sub": "user-1", "tenant_id": "tenant-1"},
            s=Session(existing),
        ))
    assert caught.value.status_code == 409


def test_verify_domain_requires_exact_txt_token(monkeypatch):
    domain = SimpleNamespace(
        id="domain-1", name="example.com", tenant_id="tenant-1",
        owner_user_id="user-1", verification_status="pending",
        verification_token="expected-token", verified_at=None,
    )
    class Record:
        strings = [b"expected-token"]
    async def resolve(*_args, **_kwargs):
        return [Record()]
    monkeypatch.setattr(domains.dns.asyncresolver, "resolve", resolve)
    session = Session(domain)
    result = run(domains.verify_domain(
        "domain-1", user={"sub": "user-1", "tenant_id": "tenant-1"}, s=session,
    ))
    assert result["verification_status"] == "verified"
    assert domain.verification_status == "verified"
    assert isinstance(domain.verified_at, datetime)
    assert domain.verified_at.tzinfo is not None
    assert session.commits == 1


def test_verify_domain_does_not_accept_wrong_txt_token(monkeypatch):
    domain = SimpleNamespace(
        id="domain-1", name="example.com", tenant_id="tenant-1",
        owner_user_id="user-1", verification_status="pending",
        verification_token="expected-token", verified_at=None,
    )
    class Record:
        strings = [b"wrong-token"]
    async def resolve(*_args, **_kwargs):
        return [Record()]
    monkeypatch.setattr(domains.dns.asyncresolver, "resolve", resolve)
    session = Session(domain)
    with pytest.raises(HTTPException) as caught:
        run(domains.verify_domain(
            "domain-1", user={"sub": "user-1", "tenant_id": "tenant-1"}, s=session,
        ))
    assert caught.value.status_code == 409
    assert domain.verification_status == "pending"
    assert session.commits == 0


def test_verify_domain_is_owner_and_tenant_scoped():
    session = Session(None)
    with pytest.raises(HTTPException) as caught:
        run(domains.verify_domain(
            "domain-1", user={"sub": "other-user", "tenant_id": "tenant-1"}, s=session,
        ))
    assert caught.value.status_code == 404


def test_admin_domain_list_requires_admin_dependency():
    parameter = inspect.signature(domains.list_).parameters["user"]
    assert isinstance(parameter.default, Depends)
    assert parameter.default.dependency is domains.admin


def test_customer_registration_and_verification_require_authenticated_user():
    for function, parameter_name in ((domains.add, "user"), (domains.verify_domain, "user"), (domains.list_mine, "user")):
        parameter = inspect.signature(function).parameters[parameter_name]
        assert isinstance(parameter.default, Depends)
        assert parameter.default.dependency is domains.current_user
