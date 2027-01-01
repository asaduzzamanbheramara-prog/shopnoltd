from decimal import Decimal
from pathlib import Path
import ast

import pytest

from app.api.exchanges import (
    _cross_rate_to_destination,
    _validate_exchange_provider_rate,
)


def test_cross_rate_is_derived_from_two_usd_native_snapshots():
    # 1 EUR = 1.10 USD; 1 GBP = 1.25 USD => 1 EUR = 0.88 GBP.
    assert _cross_rate_to_destination(
        Decimal("1.10"), Decimal("1.25")
    ) == Decimal("0.88")


@pytest.mark.parametrize(
    "source_rate,destination_rate",
    [(Decimal("0"), Decimal("1")), (Decimal("1"), Decimal("-1"))],
)
def test_cross_rate_rejects_non_positive_fx(source_rate, destination_rate):
    with pytest.raises(ValueError, match="positive"):
        _cross_rate_to_destination(source_rate, destination_rate)


def test_exchange_provider_rate_must_match_accounting_snapshot_within_one_basis_point():
    _validate_exchange_provider_rate(Decimal("0.88005"), Decimal("0.88"))
    with pytest.raises(ValueError, match="does not match"):
        _validate_exchange_provider_rate(Decimal("0.881"), Decimal("0.88"))


def test_exchange_route_uses_paired_signed_ledger_entries_and_same_snapshots():
    source = Path("app/api/exchanges.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    route = next(
        node for node in ast.walk(tree)
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "do_convert"
    )
    calls = [
        node for node in ast.walk(route)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "post_usd_ledger_entry"
    ]
    assert len(calls) == 3  # source, destination, optional fee branch
    assert "fetch_fx_snapshots([frm, to])" in source
    assert "source_fx, destination_fx = fx_snapshots[frm], fx_snapshots[to]" in source
    assert "source_fx" in source and "destination_fx" in source
    assert "native_amount=-from_amount" in source
    assert "native_amount=to_amount" in source
    assert "native_amount=-fee" in source
    assert "exchange_source_debit" in source
    assert "exchange_destination_credit" in source
    assert "exchange_fee_debit" in source
    assert "Wallet.tenant_id == tenant_id" in source
    assert "Transaction.tenant_id == tenant_id" in source
    assert "await s.rollback()" in source
    assert source.index("fetch_fx_snapshots([frm, to])") < source.index("select(Wallet)")
    assert source.index("await post_usd_ledger_entry") < source.index("await s.commit()")


def test_exchange_rate_preview_uses_the_same_billing_engine_snapshot_source():
    source = Path("app/api/exchanges.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    route = next(
        node for node in ast.walk(tree)
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "rate"
    )
    route_source = ast.get_source_segment(source, route)
    assert "fetch_fx_snapshots([frm, to])" in route_source
    assert "_cross_rate_to_destination(" in route_source
    assert "get_rate(" not in route_source



def test_exchange_idempotency_replay_rejects_changed_payload():
    from types import SimpleNamespace
    from fastapi import HTTPException
    from app.api.exchanges import _existing_result

    existing = SimpleNamespace(
        meta={
            "from_amount": "25.00000000",
            "to_amount": "22.00000000",
            "rate": "0.88",
            "from_currency": "EUR",
            "to_currency": "GBP",
        },
        amount=Decimal("-25.00000000"),
        fee=Decimal("0.00"),
        id="exchange-transaction",
    )
    result = _existing_result(
        existing, "EUR", "GBP", "exchange:stable", Decimal("25.00000000")
    )
    assert result.from_amount == 25.0
    with pytest.raises(HTTPException) as error:
        _existing_result(
            existing, "EUR", "USD", "exchange:stable", Decimal("25.00000000")
        )
    assert error.value.status_code == 409
    with pytest.raises(HTTPException) as error:
        _existing_result(
            existing, "EUR", "GBP", "exchange:stable", Decimal("26.00000000")
        )
    assert error.value.status_code == 409
