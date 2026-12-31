import asyncio
from decimal import Decimal

import pytest
from app.api import direct_mfs_feed as feed
from app.api import direct_payments as dp
from app.models.models import Base, DirectPaymentAccount, Wallet
from app.schemas.schemas import DirectPaymentVerificationIn
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.ext.compiler import compiles


@compiles(JSONB, "sqlite")
def _jsonb(*_, **__):
    return "JSON"


USER = {"sub": "u1", "tenant_id": "default"}
ADMIN = {"sub": "a1", "roles": ["admin"]}


async def setup():
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as c:
        await c.run_sync(Base.metadata.create_all)
    s = async_sessionmaker(engine, expire_on_commit=False)()
    s.add(DirectPaymentAccount(tenant_id="default", provider="bkash", account_type="personal",
                               account_number="01700000000", verification_mode="authorized_feed"))
    await s.commit()
    return s


async def submit(s, txid):
    i = await dp.create_intent({"provider": "bkash", "amount": 500}, USER, s)
    r = await dp.submit_evidence(i["id"], {"txid": txid}, USER, s)
    return r["id"]


def approval():
    return DirectPaymentVerificationIn(manual_review_reason="checked statement", amount=500,
                                       receiver_number="01700000000")


async def balance(s):
    w = await s.scalar(select(Wallet))
    return Decimal(str(w.balance)) if w else Decimal(0)


def sms(s, txid, amount=500):
    return feed._credit_verified_feed(
        s, provider="bkash", txid=txid, amount=Decimal(amount), receiver_number="01700000000",
        sender_number=None, reference=None, occurred_at=None, raw_message=None, balance=None, source_device=None)


def test_approve_once_and_reject_blocks_approval():
    async def run():
        s = await setup()
        good, bad = await submit(s, "AAAA1111"), await submit(s, "BBBB2222")
        await dp.verify_submission(good, approval(), ADMIN, s)
        await dp.verify_submission(good, approval(), ADMIN, s)
        await dp.reject_submission(bad, {"reason": "not on statement"}, ADMIN, s)
        with pytest.raises(HTTPException):
            await dp.verify_submission(bad, approval(), ADMIN, s)
        assert await balance(s) == 500
    asyncio.run(run())


def test_feed_needs_matching_txid_and_amount():
    async def run():
        s = await setup()
        await dp.create_intent({"provider": "bkash", "amount": 500}, USER, s)
        with pytest.raises(HTTPException):
            await sms(s, "CCCC3333")
        await submit(s, "dddd4444")
        with pytest.raises(HTTPException):
            await sms(s, "DDDD4444", 400)
        assert (await sms(s, "DDDD4444"))["status"] == "verified"
        assert (await sms(s, "DDDD4444"))["status"] == "duplicate"
        assert await balance(s) == 500
    asyncio.run(run())


def test_screenshot_is_validated_and_stored():
    async def run():
        s = await setup()
        i = await dp.create_intent({"provider": "bkash", "amount": 10}, USER, s)
        with pytest.raises(HTTPException):
            await dp.submit_evidence(i["id"], {"txid": "EEEE5555", "screenshot": "data:text/html;base64,PGI+"}, USER, s)
        shot = "data:image/jpeg;base64,/9j/4AAQ"
        r = await dp.submit_evidence(i["id"], {"txid": "EEEE5555", "screenshot": shot}, USER, s)
        assert (await dp.submission_screenshot(r["id"], ADMIN, s))["screenshot"] == shot
    asyncio.run(run())
