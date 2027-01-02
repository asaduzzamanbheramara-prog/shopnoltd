import asyncio
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.work_escrow import PayoutIn, ReserveIn, ReleaseIn, reserve_work_budget, router
from app.models.models import TxStatus


class FakeSession:
    def __init__(self, scalar_results):
        self.scalar_results = list(scalar_results)
        self.added = []
        self.commits = 0

    async def scalar(self, _query):
        return self.scalar_results.pop(0)

    def add(self, item):
        self.added.append(item)

    async def commit(self):
        self.commits += 1


def reserve_body(amount="25.00"):
    return ReserveIn(tenant_id="tenant-1", creator_id="creator-1", work_id="work-1", currency="BDT", amount=amount)


def test_reserve_freezes_full_task_budget_and_writes_idempotent_journal():
    wallet = SimpleNamespace(balance=Decimal("100"), frozen=Decimal("5"), id="wallet-1")
    session = FakeSession([None, wallet, None])
    result = asyncio.run(reserve_work_budget(reserve_body(), session))
    assert result["status"] == "reserved"
    assert result["reserved_amount"] == "25.00"
    assert wallet.frozen == Decimal("30.00")
    assert session.commits == 1
    journal = session.added[0]
    assert journal.status == TxStatus.requires_approval
    assert journal.reference == "work-escrow:work-1"
    assert journal.meta["remaining_amount"] == "25.00"


def test_reserve_retry_is_idempotent_and_does_not_freeze_twice():
    existing = SimpleNamespace(
        currency="BDT", amount=Decimal("25.00"), status=TxStatus.requires_approval,
        meta={"reserved_amount": "25.00", "remaining_amount": "25.00"},
    )
    session = FakeSession([existing])
    result = asyncio.run(reserve_work_budget(reserve_body(), session))
    assert result["duplicate"] is True
    assert result["remaining_amount"] == "25.00"
    assert not session.added
    assert session.commits == 0


def test_reserve_refuses_insufficient_available_balance_without_freezing():
    wallet = SimpleNamespace(balance=Decimal("30"), frozen=Decimal("10"), id="wallet-1")
    session = FakeSession([None, wallet, None])
    with pytest.raises(HTTPException) as error:
        asyncio.run(reserve_work_budget(reserve_body("25"), session))
    assert error.value.status_code == 409
    assert wallet.frozen == Decimal("10")
    assert not session.added
    assert session.commits == 0


def test_escrow_request_contracts_require_positive_amount_and_stable_identifiers():
    assert [route.path for route in router.routes] == ["/reserve", "/payout", "/release-unused"]
    payout = PayoutIn(
        tenant_id="tenant-1", creator_id="creator-1", work_id="work-1",
        recipient_id="worker-1", currency="BDT", amount="7.5",
        idempotency_key="work-escrow-pay:abc12345",
    )
    assert payout.amount == Decimal("7.5")
    with pytest.raises(ValidationError):
        ReserveIn(tenant_id="tenant-1", creator_id="creator-1", work_id="work-1", currency="BDT", amount="0")
    with pytest.raises(ValidationError):
        ReleaseIn(tenant_id="tenant-1", creator_id="creator-1", work_id="work-1")


def test_work_escrow_requires_its_own_internal_key(monkeypatch):
    from app.core.config import settings
    from app.core.security import require_work_escrow_key

    monkeypatch.setattr(settings, "work_escrow_internal_api_key", "separate-escrow-key")
    monkeypatch.setattr(settings, "affiliate_internal_api_key", "affiliate-credit-only-key")
    assert require_work_escrow_key("separate-escrow-key") is True
    with pytest.raises(HTTPException) as error:
        require_work_escrow_key("affiliate-credit-only-key")
    assert error.value.status_code == 403



def test_work_escrow_payout_posts_paired_signed_usd_entries_atomically():
    import ast
    from pathlib import Path

    source = Path("app/api/work_escrow.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    payout = next(
        node for node in ast.walk(tree)
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "payout_from_work_escrow"
    )
    calls = [
        node for node in ast.walk(payout)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "post_usd_ledger_entry"
    ]
    assert len(calls) == 2
    assert "work_escrow_payout_debit" in source
    assert "work_escrow_payout_credit" in source
    assert "native_amount=-body.amount" in source
    assert "native_amount=body.amount" in source
    assert "fx_snapshot=fx_snapshot" in source
    assert "await s.flush()" in source
    assert "await s.commit()" in source
    payout_source = ast.get_source_segment(source, payout)
    assert payout_source.index("await post_usd_ledger_entry") < payout_source.index("await s.commit()")
    assert "a fresh live USD FX quote is required for escrow payout" in source
