from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import generate_latest
from starlette.responses import Response

from app.api import convert, history, providers, rates
from app.api import admin_control
from shopno_core.database.dependencies import wait_for_dependencies

from app.core.config import settings
from app.core.db import Base, engine
from app.core.rate_updater import RateUpdater
from app.core.redis_client import redis_client

log = structlog.get_logger()
updater = RateUpdater()


@asynccontextmanager
async def lifespan(app: FastAPI):
    async def _check_database():
        if settings.auto_create_schema:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
    await wait_for_dependencies("exchange-service", _check_database, redis_client)
    await updater.start()
    log.info("exchange-service.started", env=settings.env)
    yield
    await updater.stop()
    await engine.dispose()
    await redis_client.aclose()


app = FastAPI(title="Shopnoltd Exchange Service", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=settings.cors_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(rates.router, prefix="/api/v1/rates", tags=["rates"])
app.include_router(convert.router, prefix="/api/v1/convert", tags=["convert"])
app.include_router(providers.router, prefix="/api/v1/providers", tags=["providers"])
app.include_router(history.router, prefix="/api/v1/history", tags=["history"])
app.include_router(admin_control.router, prefix="/api/v1", tags=["database-control-plane"])


@app.get("/healthz", include_in_schema=False)
async def healthz():
    return {"status": "ok"}


@app.get("/readyz", include_in_schema=False)
async def readyz():
    from sqlalchemy import text

    async with engine.connect() as c:
        await c.execute(text("SELECT 1"))
    await redis_client.ping()
    return {"status": "ready"}


@app.get("/metrics", include_in_schema=False)
def metrics():
    return Response(generate_latest(), media_type="text/plain; version=0.0.4")
