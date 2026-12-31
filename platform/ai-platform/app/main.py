"""Shopnoltd AI Platform."""

import asyncio
import contextlib
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import generate_latest
from shopno_core.database.redis import redis_client
from shopno_core.database.dependencies import wait_for_dependencies
from starlette.responses import Response

from app.core.config import settings
from app.db import models as ai_db_models  # noqa: F401
from app.db.base import Base
from app.db.session import AsyncSessionLocal, engine
from app.services.bootstrap import bootstrap_providers
from app.services.model_catalog import sync_all_providers

log = structlog.get_logger()


async def _model_catalog_loop(interval_hours: float) -> None:
    interval = max(interval_hours, 0.25) * 3600
    await asyncio.sleep(10)
    while True:
        try:
            async with AsyncSessionLocal() as db:
                reports = await sync_all_providers(db, activation="all")
            log.info("ai-platform.model_catalog_sync", reports=reports)
        except Exception:
            log.exception("ai-platform.model_catalog_sync_failed")
        await asyncio.sleep(interval)


@asynccontextmanager
async def lifespan(app: FastAPI):
    async def _check_database():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    await wait_for_dependencies("ai-platform", _check_database, redis_client)
    async with AsyncSessionLocal() as db:
        configured = await bootstrap_providers(db)
    sync_task = asyncio.create_task(_model_catalog_loop(settings.model_sync_interval_hours))
    log.info("ai-platform.started", env=settings.env, configured_providers=configured)
    try:
        yield
    finally:
        sync_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await sync_task
    await engine.dispose()
    await redis_client.aclose()


app = FastAPI(title="Shopnoltd AI Platform", version="0.1.0", lifespan=lifespan)


@app.middleware("http")
async def diagnose_agent_catalog_auth(request, call_next):
    if request.url.path == "/api/v1/inference/models":
        authorization = request.headers.get("authorization", "")
        scheme = authorization.partition(" ")[0].lower()

        log.info(
            "ai-platform.catalog_auth_diagnostic",
            authorization_present=bool(authorization),
            bearer_scheme=scheme == "bearer",
        )

    response = await call_next(request)

    if (
        request.url.path == "/api/v1/inference/models"
        and response.status_code in (401, 403)
    ):
        log.warning(
            "ai-platform.catalog_auth_rejected",
            status_code=response.status_code,
        )

    return response

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=settings.cors_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(
    __import__("app.api.inference", fromlist=["router"]).router,
    prefix="/api/v1/inference",
    tags=["inference"],
)
app.include_router(
    __import__("app.api.embeddings", fromlist=["router"]).router,
    prefix="/api/v1/embeddings",
    tags=["embeddings"],
)
app.include_router(
    __import__("app.api.documents", fromlist=["router"]).router,
    prefix="/api/v1/documents",
    tags=["documents"],
)
app.include_router(
    __import__("app.api.agents", fromlist=["router"]).router,
    prefix="/api/v1/agents",
    tags=["agents"],
)
app.include_router(
    __import__("app.api.media", fromlist=["router"]).router,
)
app.include_router(
    __import__("app.api.connections", fromlist=["router"]).router,
)
app.include_router(
    __import__("app.api.ai_corrections", fromlist=["router"]).router,
)

app.include_router(
    __import__("app.api.ai_providers", fromlist=["router"]).router,
)

app.include_router(
    __import__("app.api.ai_models", fromlist=["router"]).router,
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
