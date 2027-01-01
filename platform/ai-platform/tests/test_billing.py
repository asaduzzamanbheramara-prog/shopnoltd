import asyncio
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from app.services import billing
from app.services.adapters.base import InferenceResult

MODEL = SimpleNamespace(model_name="m", capabilities={"billing": {"input_per_1m": 1, "output_per_1m": 2}})
USER = {"sub": "u1"}


def run(call, wallet):
    with patch.object(billing, "_wallet", wallet):
        return asyncio.run(billing.metered(USER, MODEL, "hi", [], call))


def test_success_refunds_unused_hold():
    wallet = AsyncMock()
    run(AsyncMock(return_value=InferenceResult("ok", 30, {}, 10, 20)), wallet)
    debit, credit = [c.args for c in wallet.await_args_list]
    assert (debit[1], credit[1]) == ("debit", "credit")
    assert debit[2] - credit[2] == billing.cost(MODEL, 10, 20)


def test_provider_failure_refunds_everything():
    wallet = AsyncMock()
    with pytest.raises(RuntimeError):
        run(AsyncMock(side_effect=RuntimeError("down")), wallet)
    debit, credit = [c.args for c in wallet.await_args_list]
    assert debit[2] == credit[2]


def test_insufficient_balance_never_calls_provider():
    call = AsyncMock()
    with pytest.raises(billing.BillingError):
        run(call, AsyncMock(side_effect=billing.BillingError("Insufficient")))
    call.assert_not_awaited()


def test_unpriced_model_is_refused():
    with pytest.raises(billing.BillingError, match="no price"):
        billing.cost(SimpleNamespace(model_name="x", capabilities={}), 1, 1)


def test_openrouter_catalog_price():
    model = SimpleNamespace(model_name="o", capabilities={"pricing": {"prompt": "0.000001", "completion": "0.000002"}})
    assert billing.price_per_token(model) == (Decimal("0.000001"), Decimal("0.000002"))
