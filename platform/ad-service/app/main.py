import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from .api import router as ads_router
from .traffic import router as traffic_router
from .db import get_db

app = FastAPI(title="Shopnoltd Ad Service", version="0.4.1")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Accept", "Authorization", "Content-Type"],
    max_age=600,
)
app.include_router(ads_router)
app.include_router(traffic_router)


@app.get("/healthz", include_in_schema=False)
async def healthz():
    return {"status": "ok", "service": "ad-service"}


@app.get("/readyz", include_in_schema=False)
async def readyz(db: AsyncSession = Depends(get_db)):
    await db.execute(text("SELECT 1"))
    return {"status": "ready", "service": "ad-service", "database": "ok"}


@app.get("/v1/network")
async def network_info():
    return {
        "service": "shopnoltd-ad-network",
        "mode": "publisher-authorized",
        "status": "authenticated-foundation",
        "supported_pricing": ["CPM", "CPC", "CPA", "FLAT"],
        "inventory_requires_site_verification": True,
        "paid_serving_enabled": False,
        "traffic_promotion_enabled": True,
        "traffic_promotion_measurement": "consented_verified_destination_page_load",
        "publisher_clicks_reported_separately": True,
        "publisher_earnings_accrual": "fractional_minor_unit_ledger",
        "publisher_payouts": "idempotent_shopnoltd_wallet_credit",
        "paid_website_visit_funding": "enabled_after_recent_country_supply_check",
        "publisher_payout_settlement": "automatic_threshold_plus_admin_retry_idempotent_wallet_credit",
        "traffic_promotion_currencies": ["USD", "BDT", "EUR", "GBP", "CAD", "AUD", "INR", "SGD", "HKD", "NZD", "CHF"],
    }


@app.get("/v1/db-check")
async def db_check(db: AsyncSession = Depends(get_db)):
    result = await db.execute(text("SELECT current_database() AS database"))
    return {"database": result.scalar_one(), "status": "ok"}


@app.post("/v1/serve")
async def serve(site_id: str, zone_id: str, db: AsyncSession = Depends(get_db)):
    # Fail closed until funding, consent/privacy, fraud, signed delivery IDs,
    # and idempotent financial/event accounting are complete.
    eligible = await db.scalar(text("""
      SELECT 1
      FROM ad_zones z
      JOIN publisher_sites s ON s.id=z.site_id
      JOIN publishers p ON p.id=s.publisher_id
      WHERE z.id=:zone_id AND s.id=:site_id
        AND z.status='active'
        AND s.verification_status='verified'
        AND p.status='approved'
      LIMIT 1
    """), {"site_id": site_id, "zone_id": zone_id})
    if not eligible:
        return {"fill": False, "reason": "INVENTORY_NOT_ELIGIBLE"}
    return {"fill": False, "reason": "PAID_SERVING_NOT_ENABLED"}

from .delivery import (
    _retry_pending_publisher_payouts,
    router as delivery_router,
)
app.include_router(delivery_router)

logger = logging.getLogger(__name__)


async def _publisher_payout_retry_loop():
    while True:
        try:
            await _retry_pending_publisher_payouts(max_publishers=5)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Publisher payout retry pass failed; it will retry")
        await asyncio.sleep(60)


@asynccontextmanager
async def lifespan(app: FastAPI):
    retry_task = asyncio.create_task(
        _publisher_payout_retry_loop(), name="publisher-payout-retry"
    )
    try:
        yield
    finally:
        retry_task.cancel()
        try:
            await retry_task
        except asyncio.CancelledError:
            pass


app.router.lifespan_context = lifespan
