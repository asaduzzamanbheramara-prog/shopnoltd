import asyncio
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api import internal_ads as ads
from app.models.models import TxType


def run(hold, **changes):
    fields = dict(user_id="u1", currency="USD", amount=Decimal("1"), operation="credit",
                  idempotency_key="ai:abc:refund", reference="ai:model")
    body = ads.AdWalletOperation(**{**fields, **changes})

    async def scalar(_query):
        return hold

    return asyncio.run(ads.ai_wallet_operation(body, SimpleNamespace(scalar=scalar)))


HOLD = SimpleNamespace(type=TxType.withdrawal, currency="USD", reference="ai:model", amount=Decimal("2"))


def test_valid_refund(monkeypatch):
    async def done(body, s):
        return "ok"

    monkeypatch.setattr(ads, "ad_wallet_operation", done)
    assert run(HOLD) == "ok"


@pytest.mark.parametrize("hold, changes", [
    (None, {}),
    (HOLD, {"amount": Decimal("3")}),
    (HOLD, {"reference": "ai:other"}),
    (HOLD, {"idempotency_key": "ad:abc:refund"}),
])
def test_rejected(hold, changes):
    with pytest.raises(HTTPException) as err:
        run(hold, **changes)
    assert err.value.status_code == 403
