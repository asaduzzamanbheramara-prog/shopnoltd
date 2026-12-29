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
    release_ai_usage, reserve_ai_usage, settle_ai_usage, start_ai_usage,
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


def settle(user, k, amount, prompt_tokens=None, completion_tokens=None):
    return AIUsageSettle(
        **key(user, k), amount=amount, total_tokens=10,
        prompt_tokens=prompt_tokens, completion_tokens=completion_tokens,
    )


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
    await call(sessions, start_ai_usage, AIUsageKey(**key(user, "request-same")))
    out = await asyncio.gather(*[call(sessions, settle_ai_usage, settle(user, "request-same", "1")) for _ in range(10)])
    assert [o["duplicate"] for o in out].count(False) == 1
    assert await wallet(sessions, user) == (Decimal("9"), Decimal("0"))
    assert await call(sessions, release_ai_usage, AIUsageKey(**key(user, "request-same"))) == 409
    assert await call(sessions, settle_ai_usage, settle(user, "request-same", "2")) == 409


@pytest.mark.asyncio
async def test_settlement_idempotency_rejects_changed_token_breakdown(sessions):
    user = await funded(sessions, "10")
    await call(sessions, reserve_ai_usage, reserve(user, "request-split-usage", "3"))
    await call(sessions, start_ai_usage, AIUsageKey(**key(user, "request-split-usage")))

    original = settle(user, "request-split-usage", "1", 6, 4)
    first = await call(sessions, settle_ai_usage, original)
    assert isinstance(first, dict)
    assert first["duplicate"] is False

    changed_breakdown = settle(user, "request-split-usage", "1", 7, 3)
    assert await call(sessions, settle_ai_usage, changed_breakdown) == 409
    assert await wallet(sessions, user) == (Decimal("9"), Decimal("0"))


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
    await call(sessions, start_ai_usage, AIUsageKey(**key(user, "request-one")))
    await call(sessions, start_ai_usage, AIUsageKey(**key(user, "request-two")))
    out = await call(sessions, settle_ai_usage, settle(user, "request-one", "9"))
    assert Decimal(out["amount"]) == Decimal("6")
    assert Decimal(out["shortfall"]) == Decimal("3")
    assert await wallet(sessions, user) == (Decimal("4"), Decimal("4"))


@pytest.mark.asyncio
async def test_missing_wallet_is_created_and_refused(sessions):
    user = uuid.uuid4().hex
    assert await call(sessions, reserve_ai_usage, reserve(user, "request-new", "1")) == 402
    assert await wallet(sessions, user) == (Decimal("0"), Decimal("0"))

@pytest.mark.asyncio
async def test_sweeper_expires_old_reservations_and_releases_frozen_balance(sessions):
    from datetime import datetime, timedelta
    from app.api.internal_ai_usage import expire_stale_ai_usage_reservations
    from app.models.models import Transaction, TxStatus, TxType

    user = await funded(sessions, "8")
    await call(sessions, reserve_ai_usage, reserve(user, "request-stale", "5"))
    async with sessions() as s:
        tx = await s.scalar(select(Transaction).where(Transaction.user_id == user))
        tx.created_at = datetime.utcnow() - timedelta(minutes=31)
        await s.commit()

    async with sessions() as s:
        count = await expire_stale_ai_usage_reservations(s, batch_size=100)
        assert count == 1
        tx = await s.scalar(select(Transaction).where(Transaction.user_id == user))
        assert tx.status == TxStatus.cancelled
        assert tx.type == TxType.withdrawal

    assert await wallet(sessions, user) == (Decimal("8"), Decimal("0"))


@pytest.mark.asyncio
async def test_sweeper_is_idempotent(sessions):
    from datetime import datetime, timedelta
    from app.api.internal_ai_usage import expire_stale_ai_usage_reservations
    from app.models.models import Transaction

    user = await funded(sessions, "8")
    await call(sessions, reserve_ai_usage, reserve(user, "request-stale-twice", "5"))
    async with sessions() as s:
        tx = await s.scalar(select(Transaction).where(Transaction.user_id == user))
        tx.created_at = datetime.utcnow() - timedelta(minutes=31)
        await s.commit()

    async with sessions() as s:
        assert await expire_stale_ai_usage_reservations(s, batch_size=100) == 1
    async with sessions() as s:
        assert await expire_stale_ai_usage_reservations(s, batch_size=100) == 0
    assert await wallet(sessions, user) == (Decimal("8"), Decimal("0"))


@pytest.mark.asyncio
async def test_started_hold_is_never_released_automatically(sessions):
    from datetime import datetime, timedelta
    from app.api.internal_ai_usage import AIUsageRelease, expire_stale_ai_usage_reservations, start_ai_usage
    from app.models.models import Transaction

    user = await funded(sessions, "8")
    await call(sessions, reserve_ai_usage, reserve(user, "request-started", "5"))
    k = AIUsageKey(**key(user, "request-started"))
    await call(sessions, start_ai_usage, k)
    async with sessions() as s:
        tx = await s.scalar(select(Transaction).where(Transaction.user_id == user))
        tx.created_at = datetime.utcnow() - timedelta(minutes=31)
        await s.commit()
    async with sessions() as s:
        await expire_stale_ai_usage_reservations(s)
    assert await call(sessions, reserve_ai_usage, reserve(user, "request-other", "4")) == 402
    assert await wallet(sessions, user) == (Decimal("8"), Decimal("5"))
    assert await call(sessions, release_ai_usage, k) == 409
    rejected = AIUsageRelease(**key(user, "request-started"), provider_not_billed=True)
    assert isinstance(await call(sessions, release_ai_usage, rejected), dict)
    assert await wallet(sessions, user) == (Decimal("8"), Decimal("0"))


@pytest.mark.asyncio
async def test_settlement_requires_provider_start(sessions):
    user = await funded(sessions, "5")
    await call(sessions, reserve_ai_usage, reserve(user, "request-not-started", "3"))
    assert await call(sessions, settle_ai_usage, settle(user, "request-not-started", "1")) == 409
    assert await wallet(sessions, user) == (Decimal("5"), Decimal("3"))


@pytest.mark.asyncio
async def test_authenticated_http_reserve_settle_and_release_lifecycle(sessions, monkeypatch):
    """Exercise the real HTTP routes and bridge-key dependency against throwaway PostgreSQL."""
    import httpx
    from fastapi import FastAPI
    from app.api.internal_ai_usage import db as request_db, router
    from app.core.config import settings

    app = FastAPI()
    app.include_router(router, prefix="/api/v1/internal/ai-usage")

    async def override_db():
        async with sessions() as session:
            yield session

    app.dependency_overrides[request_db] = override_db
    monkeypatch.setattr(settings, "ai_usage_internal_api_key", "ci-only-ai-usage-bridge-secret")
    transport = httpx.ASGITransport(app=app)
    user = await funded(sessions, "12")
    headers = {"X-Internal-API-Key": "ci-only-ai-usage-bridge-secret"}

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # The dedicated credential is mandatory; wrong credentials cannot create a hold.
        denied = await client.post(
            "/api/v1/internal/ai-usage/reserve",
            headers={"X-Internal-API-Key": "wrong-ci-key"},
            json={"user_id": user, "idempotency_key": "http-denied-001", "amount": "1", "reference": "http-denied-001", "model": "ci-test-model"},
        )
        assert denied.status_code == 403
        assert await wallet(sessions, user) == (Decimal("12"), Decimal("0"))

        reserve_response = await client.post(
            "/api/v1/internal/ai-usage/reserve", headers=headers,
            json={"user_id": user, "idempotency_key": "http-settle-001", "amount": "3", "reference": "http-settle-001", "model": "ci-test-model"},
        )
        assert reserve_response.status_code == 200, reserve_response.text
        assert reserve_response.json()["status"] == "processing"
        assert await wallet(sessions, user) == (Decimal("12"), Decimal("3"))

        started = await client.post(
            "/api/v1/internal/ai-usage/start", headers=headers,
            json={"user_id": user, "idempotency_key": "http-settle-001"},
        )
        assert started.status_code == 200, started.text

        settled = await client.post(
            "/api/v1/internal/ai-usage/settle", headers=headers,
            json={"user_id": user, "idempotency_key": "http-settle-001", "amount": "1.25", "total_tokens": 25, "prompt_tokens": 15, "completion_tokens": 10},
        )
        assert settled.status_code == 200, settled.text
        assert settled.json()["status"] == "completed"
        assert await wallet(sessions, user) == (Decimal("10.75"), Decimal("0"))

        # A separate unstarted request can be released without charging the wallet.
        reserve_release = await client.post(
            "/api/v1/internal/ai-usage/reserve", headers=headers,
            json={"user_id": user, "idempotency_key": "http-release-001", "amount": "2", "reference": "http-release-001", "model": "ci-test-model"},
        )
        assert reserve_release.status_code == 200, reserve_release.text
        released = await client.post(
            "/api/v1/internal/ai-usage/release", headers=headers,
            json={"user_id": user, "idempotency_key": "http-release-001"},
        )
        assert released.status_code == 200, released.text
        assert released.json()["status"] == "cancelled"
        assert await wallet(sessions, user) == (Decimal("10.75"), Decimal("0"))
