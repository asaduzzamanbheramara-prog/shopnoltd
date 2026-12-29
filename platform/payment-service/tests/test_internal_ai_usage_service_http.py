"""Black-box HTTP lifecycle test against the built Payment Service container."""
import os
import uuid
from decimal import Decimal
import httpx
import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from app.core.db import Base
from app.models.models import Wallet

DATABASE_URL = os.environ["AI_USAGE_TEST_DATABASE_URL"]
SERVICE_URL = os.environ["AI_USAGE_SERVICE_URL"].rstrip("/")
BRIDGE_KEY = os.environ["AI_USAGE_TEST_BRIDGE_KEY"]

@pytest_asyncio.fixture
async def test_wallet():
    engine = create_async_engine(DATABASE_URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    user_id = f"ci-ai-usage-{uuid.uuid4().hex}"
    async with sessions() as session:
        session.add(Wallet(tenant_id="default", user_id=user_id, currency="BDT", balance=Decimal("12"), frozen=Decimal("0")))
        await session.commit()
    try:
        yield sessions, user_id
    finally:
        await engine.dispose()

@pytest.mark.asyncio
async def test_built_payment_service_authenticated_http_wallet_lifecycle(test_wallet):
    sessions, user_id = test_wallet
    headers = {"X-Internal-API-Key": BRIDGE_KEY}
    async def wallet_state():
        async with sessions() as session:
            wallet = await session.scalar(select(Wallet).where(Wallet.tenant_id == "default", Wallet.user_id == user_id, Wallet.currency == "BDT"))
            return Decimal(wallet.balance), Decimal(wallet.frozen)

    async with httpx.AsyncClient(base_url=SERVICE_URL, timeout=10) as client:
        health = await client.get("/healthz")
        assert health.status_code == 200, health.text
        ready = await client.get("/readyz")
        assert ready.status_code == 200, ready.text
        denied = await client.post("/api/v1/internal/ai-usage/reserve", headers={"X-Internal-API-Key": "wrong-ci-key"}, json={"user_id": user_id, "idempotency_key": "container-denied-001", "amount": "1", "reference": "container-denied-001", "model": "ci-test-model"})
        assert denied.status_code == 403
        assert await wallet_state() == (Decimal("12"), Decimal("0"))
        reserved = await client.post("/api/v1/internal/ai-usage/reserve", headers=headers, json={"user_id": user_id, "idempotency_key": "container-settle-001", "amount": "3", "reference": "container-settle-001", "model": "ci-test-model"})
        assert reserved.status_code == 200, reserved.text
        assert reserved.json()["status"] == "processing"
        assert await wallet_state() == (Decimal("12"), Decimal("3"))
        started = await client.post("/api/v1/internal/ai-usage/start", headers=headers, json={"user_id": user_id, "idempotency_key": "container-settle-001"})
        assert started.status_code == 200, started.text
        settled = await client.post("/api/v1/internal/ai-usage/settle", headers=headers, json={"user_id": user_id, "idempotency_key": "container-settle-001", "amount": "1.25", "total_tokens": 25, "prompt_tokens": 15, "completion_tokens": 10})
        assert settled.status_code == 200, settled.text
        assert settled.json()["status"] == "completed"
        assert await wallet_state() == (Decimal("10.75"), Decimal("0"))
        held = await client.post("/api/v1/internal/ai-usage/reserve", headers=headers, json={"user_id": user_id, "idempotency_key": "container-release-001", "amount": "2", "reference": "container-release-001", "model": "ci-test-model"})
        assert held.status_code == 200, held.text
        released = await client.post("/api/v1/internal/ai-usage/release", headers=headers, json={"user_id": user_id, "idempotency_key": "container-release-001"})
        assert released.status_code == 200, released.text
        assert released.json()["status"] == "cancelled"
        assert await wallet_state() == (Decimal("10.75"), Decimal("0"))
