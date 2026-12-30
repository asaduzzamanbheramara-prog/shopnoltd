import asyncio
import json

import pytest
from app.providers.nagad import NagadProvider
from app.providers.sslcommerz import SSLCommerzProvider


def test_nagad_ignores_status_from_redirect():
    p = NagadProvider()
    p.enabled = True

    async def verify(ref):
        return {"status": "Aborted"}

    p._verify = verify
    body = json.dumps({"payment_ref_id": "abc123", "status": "Success"}).encode()
    assert asyncio.run(p.verify_webhook(body, {}))["status"] == "ABORTED"


def test_sslcommerz_rejects_val_id_from_another_transaction():
    p = SSLCommerzProvider()

    async def validate(val_id):
        return {"status": "VALID", "tran_id": "small", "amount": "10"}

    p._validate = validate
    with pytest.raises(ValueError):
        asyncio.run(p.verify_webhook(b"val_id=v1&tran_id=large&amount=5000", {}))
