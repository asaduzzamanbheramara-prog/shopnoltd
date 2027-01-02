import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "app" / "api"


def _function(path: str, name: str):
    tree = ast.parse((ROOT / path).read_text())
    return next(
        node for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name
    )


def _calls(node, name: str):
    return [
        call for call in ast.walk(node)
        if isinstance(call, ast.Call)
        and isinstance(call.func, ast.Name)
        and call.func.id == name
    ]


def _source(path: str, node) -> str:
    return ast.get_source_segment((ROOT / path).read_text(), node)


def test_signed_feed_uses_fresh_fx_and_atomic_usd_ledger_credit():
    fn = _function("direct_mfs_feed.py", "_credit_verified_feed")
    source = _source("direct_mfs_feed.py", fn)
    assert "fetch_fx_snapshot(\"BDT\")" in source
    assert "FxProviderUnavailableError" in source
    assert "fresh FX snapshot is invalid; wallet was not credited" in source
    assert "direct-mfs-feed:" in source
    assert 'entry_type="direct_mfs_feed_deposit"' in source
    assert "transaction_id=tx_id" in source
    assert "tx.fx_rate_fetched_at = ledger_entry.fx_rate_fetched_at" in source
    assert source.index('fetch_fx_snapshot("BDT")') < source.index("select(Wallet)")
    assert len(_calls(fn, "post_usd_ledger_entry")) == 1
    assert source.index("await s.flush()") < source.index("post_usd_ledger_entry")


def test_admin_verified_direct_payment_uses_fresh_fx_and_atomic_ledger_credit():
    fn = _function("direct_payments.py", "verify_submission")
    source = _source("direct_payments.py", fn)
    assert "fetch_fx_snapshot(intent.currency)" in source
    assert "direct-payment-verified:" in source
    assert 'entry_type="direct_payment_admin_deposit"' in source
    assert "transaction_id=tx.id" in source
    assert "tx.fx_rate_fetched_at = ledger_entry.fx_rate_fetched_at" in source
    assert source.index("if sub.status == \"verified\"") < source.index("fetch_fx_snapshot(intent.currency)")
    assert source.index("fetch_fx_snapshot(intent.currency)") < source.index("select(Wallet)")
    assert len(_calls(fn, "post_usd_ledger_entry")) == 1
