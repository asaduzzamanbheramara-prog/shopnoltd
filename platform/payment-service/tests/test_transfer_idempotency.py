from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.transfers import _validate_existing_transfer
from app.schemas.schemas import TransferIn


def existing_transfer(*, to="platform-wallet", currency="USD", amount=Decimal("12.00"), note="Domain registration: example.com (1yr)"):
    return SimpleNamespace(
        meta={"to": to, "note": note},
        currency=currency,
        amount=-amount,
    )


def request(*, to="platform-wallet", currency="USD", amount="12.00", note="Domain registration: example.com (1yr)"):
    return TransferIn(
        to_user_id=to,
        currency=currency,
        amount=Decimal(amount),
        note=note,
        idempotency_key="request-key-0001",
    )


def test_same_key_and_same_payload_can_be_retried():
    _validate_existing_transfer(existing_transfer(), request(), "USD", Decimal("12.00"))


@pytest.mark.parametrize(
    "body,currency,amount",
    [
        (request(to="different-wallet"), "USD", Decimal("12.00")),
        (request(currency="EUR"), "EUR", Decimal("12.00")),
        (request(amount="24.00"), "USD", Decimal("24.00")),
        (request(note="Domain renewal: example.com (1yr)"), "USD", Decimal("12.00")),
    ],
)
def test_same_key_with_changed_payload_is_rejected(body, currency, amount):
    with pytest.raises(HTTPException) as exc:
        _validate_existing_transfer(existing_transfer(), body, currency, amount)
    assert exc.value.status_code == 409


def test_transaction_enums_match_existing_varchar_schema():
    """Keep ORM enum mappings compatible with the existing VARCHAR schema."""
    from sqlalchemy import Enum as SqlAlchemyEnum
    from app.models.models import Transaction

    expected_lengths = {"type": 16, "method": 16, "status": 24}
    for column_name, expected_length in expected_lengths.items():
        column_type = Transaction.__table__.c[column_name].type
        assert isinstance(column_type, SqlAlchemyEnum)
        assert column_type.native_enum is False
        assert column_type.length == expected_length



def test_internal_transfer_posts_paired_signed_usd_ledger_entries_in_one_session():
    import ast
    from pathlib import Path

    source = Path("app/api/transfers.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "post_usd_ledger_entry"
    ]
    assert len(calls) == 2
    assert "internal_transfer_debit" in source
    assert "internal_transfer_credit" in source
    assert "native_amount=-amount" in source
    assert "native_amount=amount" in source
    assert "idempotency_key=f\"transfer:{src_tx.id}:debit\"" in source
    assert "idempotency_key=f\"transfer:{dst_tx.id}:credit\"" in source
    assert "Wallet.tenant_id == tenant_id" in source
    # Initial lookup, post-lock recheck and unique-conflict recovery must all
    # remain tenant-scoped; a same-user ID in another tenant must never match.
    assert source.count("Transaction.tenant_id == tenant_id") >= 3
    assert "await s.flush()" in source
    assert "await s.commit()" in source
    assert source.index("await post_usd_ledger_entry") < source.index("await s.commit()")
    assert "a fresh live USD FX quote is required to transfer funds" in source
