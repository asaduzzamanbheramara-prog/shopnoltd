"""Shopnoltd Payment Service."""

import asyncio
import time
from contextlib import asynccontextmanager

import structlog
from app.api import admin, admin_tables, admin_reports, admin_backups, deposits, direct_mfs_feed, direct_payments, exchanges, internal_ads, internal_affiliate, internal_ai_usage, methods, payment_accounts, transactions, transfers, wallets, webhooks, withdrawals, work_escrow
from app.core.config import settings
from app.core.db import SessionLocal, engine
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import Counter, Histogram, generate_latest
from shopno_core.database.redis import redis_client
from shopno_core.database.dependencies import wait_for_dependencies
from sqlalchemy import text
from app.api.internal_ai_usage import expire_stale_ai_usage_reservations
from starlette.responses import Response

log = structlog.get_logger()
REQUESTS = Counter("shopno_payments_http_requests_total", "HTTP requests", ["method", "path", "code"])
LATENCY = Histogram("shopno_payments_http_latency_seconds", "HTTP latency", ["path"])


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Database schema changes are owned by the canonical migration job/Alembic
    # chain. The application runtime role must not execute DDL or data migrations.
    async def _check_database():
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    await wait_for_dependencies("payment-service", _check_database, redis_client)

    async def _ai_usage_reservation_sweeper():
        # A short initial delay avoids adding startup load. The DB row locks
        # and SKIP LOCKED make this safe across multiple service replicas.
        while True:
            await asyncio.sleep(60)
            try:
                async with SessionLocal() as session:
                    released = await expire_stale_ai_usage_reservations(session, batch_size=100)
                if released:
                    log.info("payment-service.ai_usage_reservations_expired", wallets=released)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("payment-service.ai_usage_reservation_sweeper_failed")
                await asyncio.sleep(30)

    sweeper_task = asyncio.create_task(_ai_usage_reservation_sweeper())
    log.info("payment-service.started", env=settings.env, version=settings.version)
    try:
        yield
    finally:
        sweeper_task.cancel()
        try:
            await sweeper_task
        except asyncio.CancelledError:
            pass
        await engine.dispose()
    await redis_client.aclose()


app = FastAPI(title="Shopnoltd Payment Service", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origin_regex=r"https://([a-z0-9-]+\.)?shopnoltd\.dpdns\.org", allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def metrics_middleware(request, call_next):
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as exc:
        log.exception("unhandled.error", path=request.url.path, err=str(exc))
        REQUESTS.labels(request.method, request.url.path, "500").inc()
        return JSONResponse({"detail": "Internal error"}, status_code=500)
    elapsed = time.perf_counter() - start
    LATENCY.labels(request.url.path).observe(elapsed)
    REQUESTS.labels(request.method, request.url.path, str(response.status_code)).inc()
    return response


app.include_router(wallets.router, prefix="/api/v1/wallets", tags=["wallets"])
app.include_router(deposits.router, prefix="/api/v1/deposits", tags=["deposits"])
app.include_router(direct_payments.router, prefix="/api/v1/direct-payments", tags=["direct-payments"])
app.include_router(direct_mfs_feed.router, prefix="/api/v1/direct-payments", tags=["direct-mfs-feed"])
app.include_router(payment_accounts.router, prefix="/api/v1/payment-accounts", tags=["payment-accounts"])
app.include_router(withdrawals.router, prefix="/api/v1/withdrawals", tags=["withdrawals"])
app.include_router(transfers.router, prefix="/api/v1/transfers", tags=["transfers"])
app.include_router(transactions.router, prefix="/api/v1/transactions", tags=["transactions"])
app.include_router(exchanges.router, prefix="/api/v1/exchanges", tags=["exchanges"])
app.include_router(webhooks.router, prefix="/api/v1/webhooks", tags=["webhooks"])
app.include_router(methods.router, prefix="/api/v1/methods", tags=["methods"])
app.include_router(admin.router, prefix="/api/v1/admin", tags=["admin"])
app.include_router(admin_tables.router, prefix="/api/v1/admin", tags=["admin-tables"])
app.include_router(admin_reports.router, prefix="/api/v1/admin", tags=["admin-data-reports"])
app.include_router(admin_backups.router, prefix="/api/v1/admin", tags=["admin-backups"])
app.include_router(internal_ads.router, prefix="/api/v1/internal/ad-network", tags=["internal-ad-network"])
app.include_router(internal_affiliate.router, prefix="/api/v1/internal/affiliate", tags=["internal-affiliate-settlement"])
app.include_router(internal_ai_usage.router, prefix="/api/v1/internal/ai-usage", tags=["internal-ai-usage"])
app.include_router(work_escrow.router, prefix="/api/v1/internal/work-escrow", tags=["internal-work-escrow"])


@app.get("/healthz", include_in_schema=False)
async def healthz():
    return {"status": "ok"}


@app.get("/readyz", include_in_schema=False)
async def readyz():
    async with engine.connect() as c:
        await c.execute(text("SELECT 1"))
    await redis_client.ping()
    return {"status": "ready"}


@app.get("/metrics", include_in_schema=False)
def metrics():
    return Response(generate_latest(), media_type="text/plain; version=0.0.4")
