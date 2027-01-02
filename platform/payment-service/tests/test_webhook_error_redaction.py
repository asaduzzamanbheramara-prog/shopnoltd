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



def test_successful_provider_settlement_posts_usd_ledger_in_same_session():
    source = Path("app/api/webhooks.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "post_usd_ledger_entry"
    ]
    assert len(calls) == 1, "Provider settlement must use one centralized USD ledger posting path"
    keywords = {item.arg: item.value for item in calls[0].keywords}
    assert "s" in ast.unparse(calls[0].args[0])
    assert ast.unparse(keywords["native_amount"]) == "settled_native_amount"
    assert ast.unparse(keywords["fx_snapshot"]) == "fx_snapshot"
    assert ast.unparse(keywords["transaction_id"]) == "tx.id"
    assert ast.unparse(keywords["idempotency_key"]) == "f'provider-settlement:{tx.id}'"
    assert "provider_withdrawal_settlement" in source
    assert "provider_deposit_settlement" in source
    assert "w.frozen = Decimal(str(w.frozen)) - Decimal(str(tx.amount))" in source
    assert 'raise HTTPException(503, "a fresh live USD FX quote is required to settle this payment")' in source



def test_admin_approval_posts_signed_usd_ledger_atomically_and_reject_freese_only():
    source = Path("app/api/admin.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "post_usd_ledger_entry"
    ]
    assert len(calls) == 1
    keywords = {item.arg: item.value for item in calls[0].keywords}
    assert ast.unparse(keywords["tenant_id"]) == "tx.tenant_id"
    assert ast.unparse(keywords["user_id"]) == "tx.user_id"
    assert ast.unparse(keywords["native_amount"]) == "signed_amount"
    assert ast.unparse(keywords["fx_snapshot"]) == "fx_snapshot"
    assert ast.unparse(keywords["transaction_id"]) == "tx.id"
    assert ast.unparse(keywords["idempotency_key"]) == "f'admin-approval:{tx.id}'"
    assert "signed_amount = -amount if tx.type.value == \"withdrawal\" else amount" in source
    assert "w.frozen = Decimal(str(w.frozen or 0)) - amount" in source
    assert "admin-approval:" in source
    reject_body = ast.get_source_segment(source, next(
        node for node in ast.walk(tree)
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "reject"
    ))
    assert "post_usd_ledger_entry" not in reject_body
    assert "fetch_fx_snapshot" not in reject_body
    assert "a fresh live USD FX quote is required to approve this payment" in source
