"""Real-PostgreSQL concurrency and idempotency tests.

Set AI_USAGE_TEST_DATABASE_URL to a throwaway postgresql+asyncpg database.
"""
import asyncio
import os
import uuid
from decimal import Decimal

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api.internal_ai_usage import (
    AIUsageKey, AIUsageReserve, AIUsageSettle,
    release_ai_usage, reserve_ai_usage, settle_ai_usage,
)
from app.core.db import Base
from app.models.models import Wallet

URL = os.getenv("AI_USAGE_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="needs a throwaway PostgreSQL")


@pytest_asyncio.fixture
async def sessions():
    engine = create_async_engine(URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


async def call(sessions, fn, body):
    async with sessions() as s:
        try:
            return await fn(body, s)
        except HTTPException as exc:
            return exc.status_code


async def funded(sessions, balance):
    user = uuid.uuid4().hex
    async with sessions() as s:
        s.add(Wallet(tenant_id="default", user_id=user, currency="BDT", balance=Decimal(balance), frozen=0))
        await s.commit()
    return user


async def wallet(sessions, user):
    async with sessions() as s:
        w = await s.scalar(select(Wallet).where(Wallet.user_id == user))
        return w.balance, w.frozen


def key(user, k):
    return {"user_id": user, "idempotency_key": k}


def reserve(user, k, amount):
    return AIUsageReserve(**key(user, k), amount=amount, reference=k, model="m")


def settle(user, k, amount):
    return AIUsageSettle(**key(user, k), amount=amount, total_tokens=10)


@pytest.mark.asyncio
async def test_concurrent_reserves_cannot_overspend(sessions):
    user = await funded(sessions, "10")
    out = await asyncio.gather(*[call(sessions, reserve_ai_usage, reserve(user, f"request-{i:03}", "3")) for i in range(20)])
    assert sum(isinstance(o, dict) for o in out) == 3
    assert out.count(402) == 17
    assert await wallet(sessions, user) == (Decimal("10"), Decimal("9"))


@pytest.mark.asyncio
async def test_same_request_is_reserved_and_charged_once(sessions):
    user = await funded(sessions, "10")
    out = await asyncio.gather(*[call(sessions, reserve_ai_usage, reserve(user, "request-same", "3")) for _ in range(10)])
    assert out.count(409) == 9
    out = await asyncio.gather(*[call(sessions, settle_ai_usage, settle(user, "request-same", "1")) for _ in range(10)])
    assert [o["duplicate"] for o in out].count(False) == 1
    assert await wallet(sessions, user) == (Decimal("9"), Decimal("0"))
    assert await call(sessions, release_ai_usage, AIUsageKey(**key(user, "request-same"))) == 409
    assert await call(sessions, settle_ai_usage, settle(user, "request-same", "2")) == 409


@pytest.mark.asyncio
async def test_release_returns_the_hold_and_allows_retry(sessions):
    user = await funded(sessions, "5")
    await call(sessions, reserve_ai_usage, reserve(user, "request-retry", "5"))
    await call(sessions, release_ai_usage, AIUsageKey(**key(user, "request-retry")))
    assert await wallet(sessions, user) == (Decimal("5"), Decimal("0"))
    assert await call(sessions, settle_ai_usage, settle(user, "request-retry", "1")) == 409
    assert isinstance(await call(sessions, reserve_ai_usage, reserve(user, "request-retry", "5")), dict)


@pytest.mark.asyncio
async def test_overage_never_takes_other_held_funds(sessions):
    user = await funded(sessions, "10")
    await call(sessions, reserve_ai_usage, reserve(user, "request-one", "4"))
    await call(sessions, reserve_ai_usage, reserve(user, "request-two", "4"))
    out = await call(sessions, settle_ai_usage, settle(user, "request-one", "9"))
    assert Decimal(out["amount"]) == Decimal("6")
    assert Decimal(out["shortfall"]) == Decimal("3")
    assert await wallet(sessions, user) == (Decimal("4"), Decimal("4"))


@pytest.mark.asyncio
async def test_missing_wallet_is_created_and_refused(sessions):
    user = uuid.uuid4().hex
    assert await call(sessions, reserve_ai_usage, reserve(user, "request-new", "1")) == 402
    assert await wallet(sessions, user) == (Decimal("0"), Decimal("0"))
