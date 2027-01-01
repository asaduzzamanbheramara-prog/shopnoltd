"""Shopnoltd Mail Service."""

from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import generate_latest
from shopno_core.database.redis import redis_client
from shopno_core.database.dependencies import wait_for_dependencies
from starlette.responses import Response
from sqlalchemy import text

from app.core.config import settings
from app.core.db import Base, engine

log = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    async def _check_database():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            # Additive, backwards-compatible domain ownership metadata. Existing
            # domains are deliberately marked legacy_unverified and are not
            # implicitly trusted by the new provisioning path.
            await conn.execute(text("ALTER TABLE domains ADD COLUMN IF NOT EXISTS owner_user_id VARCHAR(128) NULL"))
            await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_domains_owner_user_id ON domains (owner_user_id)"))
            await conn.execute(text("ALTER TABLE domains ADD COLUMN IF NOT EXISTS verification_token VARCHAR(128) NULL"))
            await conn.execute(text("ALTER TABLE domains ADD COLUMN IF NOT EXISTS verification_status VARCHAR(24) NOT NULL DEFAULT 'legacy_unverified'"))
            await conn.execute(text("ALTER TABLE domains ADD COLUMN IF NOT EXISTS verified_at TIMESTAMPTZ NULL"))
            await conn.execute(text("ALTER TABLE mailboxes ADD COLUMN IF NOT EXISTS owner_user_id VARCHAR(128) NULL"))
            await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_mailboxes_owner_user_id ON mailboxes (owner_user_id)"))
            await conn.execute(text("ALTER TABLE mailboxes ADD COLUMN IF NOT EXISTS provisioning_status VARCHAR(32) NOT NULL DEFAULT 'legacy'"))
            await conn.execute(text("UPDATE mailboxes SET provisioning_status = CASE WHEN active THEN 'active' ELSE 'legacy_inactive' END WHERE provisioning_status = 'legacy'"))
            # Retry-safe action state is additive; existing token rows remain valid
            # and no mailbox/session/credential data is rewritten.
            await conn.execute(text("ALTER TABLE mailbox_action_tokens ADD COLUMN IF NOT EXISTS processing_at TIMESTAMPTZ NULL"))
            await conn.execute(text("ALTER TABLE mailbox_action_tokens ADD COLUMN IF NOT EXISTS operation_id VARCHAR(64) NULL"))
            await conn.execute(text("ALTER TABLE mailbox_action_tokens ADD COLUMN IF NOT EXISTS completed_at TIMESTAMPTZ NULL"))
            await conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_mailbox_action_tokens_operation_id ON mailbox_action_tokens (operation_id) WHERE operation_id IS NOT NULL"))
            await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_mailbox_action_tokens_processing_at ON mailbox_action_tokens (processing_at)"))
    await wait_for_dependencies("mail-service", _check_database, redis_client)
    log.info("mail-service.started", env=settings.env)
    yield
    await engine.dispose()
    await redis_client.aclose()


app = FastAPI(
    title="Shopnoltd Mail Service",
    version="0.1.0",
    lifespan=lifespan,
    swagger_ui_init_oauth={
        "clientId": settings.keycloak_client_id,
        "usePkceWithAuthorizationCodeGrant": True,
        "scopes": "openid profile email",
    },
)
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=settings.cors_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(
    __import__("app.api.domains", fromlist=["router"]).router,
    prefix="/api/v1/domains",
    tags=["domains"],
)
app.include_router(
    __import__("app.api.mailboxes", fromlist=["router"]).router,
    prefix="/api/v1/mailboxes",
    tags=["mailboxes"],
)
app.include_router(
    __import__("app.api.messages", fromlist=["router"]).router,
    prefix="/api/v1/messages",
    tags=["messages"],
)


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
