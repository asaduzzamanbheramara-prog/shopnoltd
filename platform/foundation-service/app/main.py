"""Shopnoltd Foundation Service."""

from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import generate_latest
from shopno_core.database.redis import redis_client
from shopno_core.database.dependencies import wait_for_dependencies
from starlette.responses import Response

from app.core.config import settings
from app.core.db import Base, engine

log = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    async def _check_database():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    log.info("foundation-service.startup_dependency_retry_enabled", max_attempts=60, initial_delay_seconds=1, max_delay_seconds=10)
    await wait_for_dependencies("foundation-service", _check_database, redis_client)
    log.info("foundation-service.started", env=settings.env)
    yield
    await engine.dispose()
    await redis_client.aclose()


app = FastAPI(title="Shopnoltd Foundation Service", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=settings.cors_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(
    __import__("app.api.donors", fromlist=["router"]).router,
    prefix="/api/v1/donors",
    tags=["donors"],
)
app.include_router(
    __import__("app.api.donations", fromlist=["router"]).router,
    prefix="/api/v1/donations",
    tags=["donations"],
)
app.include_router(
    __import__("app.api.grants", fromlist=["router"]).router,
    prefix="/api/v1/grants",
    tags=["grants"],
)
app.include_router(
    __import__("app.api.beneficiaries", fromlist=["router"]).router,
    prefix="/api/v1/beneficiaries",
    tags=["beneficiaries"],
)
app.include_router(
    __import__("app.api.campaigns", fromlist=["router"]).router,
    prefix="/api/v1/campaigns",
    tags=["campaigns"],
)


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
