import asyncio
import inspect
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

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


def test_domain_registration_fails_closed_until_dns_ownership_is_implemented(monkeypatch):
    session = SimpleNamespace()
    provider = AsyncMock(side_effect=AssertionError("legacy Mailcow provisioning must never run"))
    monkeypatch.setattr(domains, "call_mailcow", provider, raising=False)

    with pytest.raises(HTTPException) as caught:
        asyncio.run(
            domains.add(
                body=SimpleNamespace(name="example.test"),
                user={"tenant_id": "tenant-1"},
                s=session,
            )
        )

    assert caught.value.status_code == 503
    assert "DNS ownership verification" in caught.value.detail
    provider.assert_not_called()


def test_domain_listing_requires_admin_dependency():
    parameter = inspect.signature(domains.list_).parameters["user"]
    assert isinstance(parameter.default, Depends)
    assert parameter.default.dependency is domains.admin


def test_domain_registration_requires_admin_dependency():
    parameter = inspect.signature(domains.add).parameters["user"]
    assert isinstance(parameter.default, Depends)
    assert parameter.default.dependency is domains.admin
