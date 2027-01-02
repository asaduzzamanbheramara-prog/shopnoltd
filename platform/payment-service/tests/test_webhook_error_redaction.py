import ast
from pathlib import Path


def test_webhook_exception_responses_never_reflect_provider_errors():
    source = Path("app/api/webhooks.py").read_text(encoding="utf-8")
    tree = ast.parse(source)

    checked = 0
    for handler in (node for node in ast.walk(tree) if isinstance(node, ast.ExceptHandler)):
        for node in ast.walk(handler):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
                continue
            if node.func.id != "HTTPException":
                continue

            detail = node.args[1] if len(node.args) > 1 else None
            if detail is None:
                detail = next(
                    (kw.value for kw in node.keywords if kw.arg == "detail"),
                    None,
                )
            assert isinstance(detail, ast.Constant) and isinstance(detail.value, str), (
                "Webhook exception handlers must return fixed public messages, "
                "not interpolate provider exception or response details."
            )
            checked += 1

    assert checked >= 2, "Expected signature and provider-status error paths to be checked"


def test_webhook_transaction_identity_fails_closed_when_ambiguous():
    source = Path("app/api/webhooks.py").read_text(encoding="utf-8")
    assert "matches = res.scalars().all()" in source
    assert 'if len(matches) != 1:' in source
    assert '"ambiguous transaction identity"' in source
    assert "tx = matches[0]" in source
    assert "res.scalar_one_or_none()" not in source


def test_shopnoltd_pay_webhook_requires_local_transaction_and_owner_metadata():
    source = Path("app/api/webhooks.py").read_text(encoding="utf-8")
    assert 'if method == PaymentMethod.shopnoltd_pay and not local_transaction_id:' in source
    assert 'identity_filters.append(Transaction.id == UUID(str(local_transaction_id)))' in source
    assert 'tx.type != TxType.deposit' in source
    assert 'metadata.get("shopnoltd_tenant_id")' in source
    assert 'metadata.get("shopnoltd_user_id")' in source
    assert 'tx.external_id = str(external)' in source


def test_shopnoltd_pay_success_requires_verified_amount_and_currency():
    source = Path("app/api/webhooks.py").read_text(encoding="utf-8")
    assert 'if method == PaymentMethod.shopnoltd_pay and status in SUCCESS_STATUSES:' in source
    assert '"verified Shopnoltd Pay amount and currency are required"' in source
    assert "provider_amount.is_finite()" in source
    assert "provider_amount != Decimal(str(tx.amount))" in source
    assert 'str(event_currency).upper() != str(tx.currency).upper()' in source
