"""PostgreSQL integration tests for USD ledger transaction boundaries.

Set TEST_DATABASE_URL to an isolated disposable PostgreSQL database. CI supplies
a dedicated service database; local runs without it skip these integration tests.
"""
import asyncio
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.db import Base
from app.models.models import AccountingLedgerEntry, Transaction, Wallet
from app.services.accounting_ledger import FxSnapshot, post_usd_ledger_entry


DATABASE_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="TEST_DATABASE_URL is not configured")
NOW = datetime(2027, 1, 1, 12, 0, tzinfo=timezone.utc)


def run(coro):
    return asyncio.run(coro)


async def database():
    engine = create_async_engine(DATABASE_URL, pool_pre_ping=True)
    tables = [Wallet.__table__, Transaction.__table__, AccountingLedgerEntry.__table__]
    async with engine.begin() as conn:
        await conn.run_sync(lambda sync: Base.metadata.create_all(sync, tables=tables))
    return engine, async_sessionmaker(engine, expire_on_commit=False)


def arguments(tenant, user, key):
    return dict(
        tenant_id=tenant,
        user_id=user,
        entry_type="wallet_credit",
        native_amount=Decimal("10.00"),
        native_currency="EUR",
        fx_snapshot=FxSnapshot(Decimal("1.10"), "ci-fx", NOW - timedelta(minutes=1)),
        idempotency_key=key,
        now=NOW,
    )


def test_posting_and_wallet_mutation_roll_back_together():
    async def scenario():
        engine, sessions = await database()
        tenant, user = f"t-{uuid4()}", f"u-{uuid4()}"
        wallet_id = uuid4()
        try:
            with pytest.raises(RuntimeError, match="simulate caller failure"):
                async with sessions() as session:
                    async with session.begin():
                        session.add(Wallet(
                            id=wallet_id, tenant_id=tenant, user_id=user,
                            currency="EUR", balance=Decimal("10.00"), frozen=Decimal("0"),
                        ))
                        await session.flush()
                        await post_usd_ledger_entry(
                            session, **arguments(tenant, user, "rollback-event")
                        )
                        raise RuntimeError("simulate caller failure")

            async with sessions() as session:
                wallet = await session.get(Wallet, wallet_id)
                count = await session.scalar(
                    select(func.count()).select_from(AccountingLedgerEntry).where(
                        AccountingLedgerEntry.tenant_id == tenant,
                        AccountingLedgerEntry.idempotency_key == "rollback-event",
                    )
                )
                assert wallet is None
                assert count == 0
        finally:
            await engine.dispose()

    run(scenario())


def test_persisted_replay_returns_one_database_row():
    async def scenario():
        engine, sessions = await database()
        tenant, user = f"t-{uuid4()}", f"u-{uuid4()}"
        try:
            async with sessions() as session:
                async with session.begin():
                    first = await post_usd_ledger_entry(
                        session, **arguments(tenant, user, "persisted-event")
                    )
                    first_id = first.id

            async with sessions() as session:
                async with session.begin():
                    replay = await post_usd_ledger_entry(
                        session, **arguments(tenant, user, "persisted-event")
                    )
                    assert replay.id == first_id

            async with sessions() as session:
                count = await session.scalar(
                    select(func.count()).select_from(AccountingLedgerEntry).where(
                        AccountingLedgerEntry.tenant_id == tenant,
                        AccountingLedgerEntry.idempotency_key == "persisted-event",
                    )
                )
                assert count == 1
        finally:
            await engine.dispose()

    run(scenario())
