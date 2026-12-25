"""Shopnoltd Unified API Service."""

from contextlib import asynccontextmanager
import os

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import generate_latest
from shopno_core.database.redis import redis_client
from shopno_core.database.dependencies import wait_for_dependencies
from sqlalchemy import text
from starlette.responses import Response

from app.core.config import settings
from app.core.db import Base, engine
from app.models.work import Work, WorkAssignment, WorkSubmission  # noqa: F401
from app.models.work_evidence import WorkTaskConfig, WorkSession, WorkEvidence, WorkEvent, GlobalTaskRate  # noqa: F401
from app.models.work_rating import WorkRating  # noqa: F401
from app.models.referral import ReferralCode, Referral, ReferralPolicy, ReferralReward, ReferralSystemIdentity  # noqa: F401
from app.models.service_order import ServiceOrder, ServiceOrderEvent  # noqa: F401
from app.models.affiliate import AffiliateOffer, AffiliateClick, AffiliateConversion, AffiliateSandboxConversion, AdGemPostbackEvent  # noqa: F401

log = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    async def _check_database():
        async with engine.begin() as conn:
            # Migrate an existing legacy referrals table BEFORE create_all: ReferralReward
            # has a VARCHAR foreign key to referrals.id, while the legacy table stores an
            # integer. Running create_all first can fail while creating referral_rewards.
            if await conn.scalar(text("SELECT to_regclass('public.referrals')")) is not None:
                # Referral compatibility migration: the legacy referrals table used integer
                # user_id/referred_user_id columns. The current ORM uses string identifiers
                # and expects referrer_id, referral_code, claimed_at, and active. Preserve
                # legacy rows by converting IDs to text and carrying forward their mapping.
                await conn.execute(text("ALTER TABLE referrals ALTER COLUMN id TYPE VARCHAR(64) USING id::text"))
                await conn.execute(text("ALTER TABLE referrals ALTER COLUMN referred_id TYPE VARCHAR(128) USING referred_id::text"))
                await conn.execute(text("ALTER TABLE referrals ADD COLUMN IF NOT EXISTS referrer_id VARCHAR(128)"))
                await conn.execute(text("ALTER TABLE referrals ADD COLUMN IF NOT EXISTS referral_code VARCHAR(32) NOT NULL DEFAULT ''"))
                await conn.execute(text("ALTER TABLE referrals ADD COLUMN IF NOT EXISTS source VARCHAR(24) NOT NULL DEFAULT 'direct'"))
                await conn.execute(text("ALTER TABLE referrals ADD COLUMN IF NOT EXISTS claimed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP"))
                await conn.execute(text("ALTER TABLE referrals ADD COLUMN IF NOT EXISTS active INTEGER NOT NULL DEFAULT 1"))
                await conn.execute(text("UPDATE referrals SET referrer_id = user_id::text WHERE referrer_id IS NULL AND user_id IS NOT NULL"))
                await conn.execute(text("UPDATE referrals SET referred_id = referred_user_id::text WHERE referred_id IS NULL AND referred_user_id IS NOT NULL"))
                await conn.execute(text("UPDATE referrals SET referral_code = 'LEGACY-' || upper(substr(md5(referrer_id), 1, 12)) WHERE referral_code = '' AND referrer_id IS NOT NULL"))
                await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_referrals_referrer_id ON referrals (referrer_id)"))
                await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_referrals_referral_code ON referrals (referral_code)"))
            await conn.run_sync(Base.metadata.create_all)
            # Idempotent compatibility migration for the reference image added to works.
            # Keep this DDL static; it is safe to run on every startup and upgrades
            # existing databases where create_all cannot add a missing column.
            await conn.execute(text("ALTER TABLE works ADD COLUMN IF NOT EXISTS reference_image TEXT"))
            await conn.execute(text("ALTER TABLE works ADD COLUMN IF NOT EXISTS before_post_screenshot TEXT"))
            await conn.execute(text("ALTER TABLE works ADD COLUMN IF NOT EXISTS task_type VARCHAR(32) NOT NULL DEFAULT 'simple'"))
            await conn.execute(text("ALTER TABLE works ADD COLUMN IF NOT EXISTS platform VARCHAR(64) NOT NULL DEFAULT 'shopnoltd'"))
            # Preserve historical task promises; only newly created tasks opt into the 70/30 split.
            await conn.execute(text("ALTER TABLE works ADD COLUMN IF NOT EXISTS payout_share_percent INTEGER NOT NULL DEFAULT 100"))
            await conn.execute(text("ALTER TABLE work_sessions ADD COLUMN IF NOT EXISTS payout_share_percent INTEGER NOT NULL DEFAULT 100"))
            await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_works_task_type ON works (task_type)"))
            await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_works_platform ON works (platform)"))
            # Affiliate feed metadata compatibility columns.
            await conn.execute(text("ALTER TABLE shopnoltd_affiliate_offers ADD COLUMN IF NOT EXISTS allowed_platform VARCHAR(64) NOT NULL DEFAULT '1,2,3,4,5'"))
            await conn.execute(text("ALTER TABLE shopnoltd_affiliate_offers ADD COLUMN IF NOT EXISTS network_incentive VARCHAR(16) NOT NULL DEFAULT 'unknown'"))
            await conn.execute(text("ALTER TABLE shopnoltd_affiliate_conversions ADD COLUMN IF NOT EXISTS provider_payment_reference VARCHAR(128)"))
            await conn.execute(text("ALTER TABLE shopnoltd_affiliate_conversions ADD COLUMN IF NOT EXISTS wallet_transaction_id VARCHAR(64)"))
            await conn.execute(text("ALTER TABLE referral_policies ADD COLUMN IF NOT EXISTS fallback_referrer_id VARCHAR(128) NOT NULL DEFAULT 'admin_office'"))
            await conn.execute(text("UPDATE referral_policies SET fallback_referrer_id = 'admin_office' WHERE fallback_referrer_id IS NULL OR fallback_referrer_id = ''"))
            await conn.execute(text("""
                CREATE TABLE IF NOT EXISTS referral_system_identities (
                    alias VARCHAR(64) PRIMARY KEY,
                    user_id VARCHAR(128) NOT NULL UNIQUE,
                    tenant_id VARCHAR(64) NOT NULL DEFAULT 'default',
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """))
            # CREATE TABLE IF NOT EXISTS does not add defaults to an existing table.
            # Upgrade legacy tables so inserts that omit timestamps remain valid.
            await conn.execute(text(
                "ALTER TABLE referral_system_identities "
                "ALTER COLUMN created_at SET DEFAULT CURRENT_TIMESTAMP"
            ))
            await conn.execute(text(
                "ALTER TABLE referral_system_identities "
                "ALTER COLUMN updated_at SET DEFAULT CURRENT_TIMESTAMP"
            ))
            await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_referral_system_identities_user_id ON referral_system_identities (user_id)"))
            await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_referral_system_identities_tenant_id ON referral_system_identities (tenant_id)"))
            # Prefer an explicitly configured canonical identity ID. For deployments
            # that still maintain public.users, resolve only the current Shopnoltd
            # Admin Office email; never fall back to the retired kesug.com domain.
            # Keycloak-only deployments must configure the ID explicitly.
            admin_office_user_id = os.getenv("SHOPNOLTD_ADMIN_OFFICE_REFERRAL_USER_ID", "").strip()
            admin_office_tenant_id = os.getenv("SHOPNOLTD_ADMIN_OFFICE_REFERRAL_TENANT_ID", "default").strip()
            admin_office_email = os.getenv(
                "SHOPNOLTD_ADMIN_OFFICE_REFERRAL_EMAIL",
                "admin@shopnoltd.dpdns.org",
            ).strip().lower()
            if not admin_office_user_id and admin_office_email:
                users_table = await conn.execute(text("SELECT to_regclass('public.users')"))
                if users_table.scalar_one_or_none() is not None:
                    user_columns = (
                        await conn.execute(
                            text("""
                                SELECT column_name
                                FROM information_schema.columns
                                WHERE table_schema = 'public'
                                  AND table_name = 'users'
                                  AND column_name IN ('id', 'email')
                            """)
                        )
                    ).scalars().all()
                    if {"id", "email"}.issubset(set(user_columns)):
                        matches = (
                            await conn.execute(
                                text("""
                                    SELECT id::text
                                    FROM public.users
                                    WHERE lower(email) = :email
                                    ORDER BY id
                                    LIMIT 2
                                """),
                                {"email": admin_office_email},
                            )
                        ).scalars().all()
                        if len(matches) == 1:
                            admin_office_user_id = matches[0]
                        elif len(matches) > 1:
                            log.error(
                                "referral.admin_office_email_ambiguous",
                                email=admin_office_email,
                                matches=len(matches),
                            )
                    else:
                        log.warning(
                            "referral.admin_office_users_schema_unexpected",
                            required_columns=["id", "email"],
                            found_columns=sorted(user_columns),
                        )
            if admin_office_user_id and admin_office_tenant_id:
                await conn.execute(
                    text("""
                        INSERT INTO referral_system_identities (alias, user_id, tenant_id, active)
                        VALUES ('admin_office', :user_id, :tenant_id, 1)
                        ON CONFLICT DO NOTHING
                    """),
                    {"user_id": admin_office_user_id, "tenant_id": admin_office_tenant_id},
                )
            else:
                log.warning(
                    "referral.admin_office_unconfigured",
                    required_env="SHOPNOLTD_ADMIN_OFFICE_REFERRAL_USER_ID",
                    email_lookup=admin_office_email,
                )
            # Global task rates are keyed by task type + currency. This compatibility
            # migration upgrades databases created by the earlier single-currency model.
            await conn.execute(text("ALTER TABLE global_task_rates ADD COLUMN IF NOT EXISTS platform VARCHAR(64) NOT NULL DEFAULT 'shopnoltd'"))
            await conn.execute(text("ALTER TABLE global_task_rates ADD COLUMN IF NOT EXISTS currency VARCHAR(16) NOT NULL DEFAULT 'USD'"))
            await conn.execute(text("ALTER TABLE global_task_rates DROP CONSTRAINT IF EXISTS global_task_rates_pkey"))
            await conn.execute(text("ALTER TABLE global_task_rates ADD PRIMARY KEY (platform, task_type, currency)"))
    await wait_for_dependencies("api-service", _check_database, redis_client)
    log.info("api-service.started", env=settings.env)
    yield
    await engine.dispose()
    await redis_client.aclose()


app = FastAPI(title="Shopnoltd Unified API Service", version="0.4.2", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins_list, allow_origin_regex=settings.cors_origin_regex, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.include_router(__import__("app.api.analytics_proxy", fromlist=["router"]).router, prefix="/api/v1", tags=["analytics"])
app.include_router(__import__("app.api.ad_proxy", fromlist=["router"]).router, prefix="/api/v1", tags=["advertising"])
app.include_router(__import__("app.api.v1", fromlist=["router"]).router, prefix="/api/v1", tags=["v1"])
app.include_router(__import__("app.api.direct_payment_proxy", fromlist=["router"]).router, prefix="/api/v1", tags=["direct-payments"])
app.include_router(__import__("app.api.payment_account_proxy", fromlist=["router"]).router, prefix="/api/v1", tags=["payment-accounts"])
app.include_router(__import__("app.api.admin_proxy", fromlist=["router"]).router, prefix="/api/v1", tags=["admin-data-facade"])
app.include_router(__import__("app.api.database_control_plane", fromlist=["router"]).router, prefix="/api/v1", tags=["admin-database-control-plane"])
app.include_router(__import__("app.api.database_control", fromlist=["router"]).router, prefix="/api/v1", tags=["admin-database"])
app.include_router(__import__("app.api.domain_proxy", fromlist=["router"]).router, prefix="/api/v1", tags=["domain-facade"])
app.include_router(__import__("app.api.freedomain_proxy", fromlist=["router"]).router, prefix="/api/v1", tags=["free-domain-facade"])
app.include_router(__import__("app.api.ai_proxy", fromlist=["router"]).router, prefix="/api/v1", tags=["ai-facade"])
app.include_router(__import__("app.api.storage_proxy", fromlist=["router"]).router, prefix="/api/v1", tags=["storage-facade"])
app.include_router(__import__("app.api.v2", fromlist=["router"]).router, prefix="/api/v2", tags=["social-work"])
app.include_router(__import__("app.api.v2_blog_user", fromlist=["router"]).router, prefix="/api/v2", tags=["blog-user"])
app.include_router(__import__("app.api.v2_blog", fromlist=["router"]).router, prefix="/api/v2", tags=["blog"])
app.include_router(__import__("app.api.v3_work", fromlist=["router"]).router, prefix="/api/v3", tags=["verified-work"])
app.include_router(__import__("app.api.referrals", fromlist=["router"]).router, prefix="/api/v1", tags=["referrals"])
app.include_router(__import__("app.api.affiliate", fromlist=["router"]).router, prefix="/api/v1", tags=["affiliate"])
app.include_router(__import__("app.api.affiliate_providers", fromlist=["router"]).router, prefix="/api/v1", tags=["affiliate-providers"])
app.include_router(__import__("app.api.service_orders", fromlist=["router"]).router, prefix="/api/v1", tags=["service-orders"])
app.include_router(__import__("app.api.integrations", fromlist=["router"]).router, prefix="/api/v1", tags=["integrations"])
app.include_router(__import__("app.api.graphql", fromlist=["router"]).router, prefix="/graphql", tags=["graphql"])
app.include_router(__import__("app.api.health", fromlist=["router"]).router, prefix="", tags=["health"])


@app.get("/health", include_in_schema=False)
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
