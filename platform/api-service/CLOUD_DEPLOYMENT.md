# Cloud deployment gate for the unified API

This service is not a drop-in replacement for the existing root `app_platform` payment API.
Deploy it as a separately reviewed service or explicitly verify route compatibility before changing an existing Render service.

## Required runtime configuration

Set these values in the Render service environment (never commit their values):

- `CLOUD_RUNTIME=true`: enables fail-closed validation before the API starts. The cloud replica refuses localhost, private/link-local/reserved IPs, Kubernetes service DNS, and Shopnoltd's `*.dpdns.org` public tunnel domains because those domains may still route to PC-1.
- `DATABASE_URL`: Neon PostgreSQL connection string using the async SQLAlchemy driver expected by this service. Use a dedicated least-privilege runtime role; do not use an owner/admin role.
- `REDIS_URL`: reachable Redis-compatible endpoint. The application now constructs its Redis client from this setting. The default remains the in-cluster address for existing Kubernetes deployments, so a cloud deployment MUST override it.
- `CLOUD_RUNTIME=true`: required on Render/cloud deployments. Startup fails closed if automatic migrations are still enabled.
- `AUTO_MIGRATE_DATABASE=false`: required with `CLOUD_RUNTIME=true`, and only after a reviewed, versioned migration has been applied and schema compatibility has been verified. With this setting disabled, startup performs a connection check only and does not run the startup DDL/DML block.
- `KEYCLOAK_ISSUER` and `KEYCLOAK_AUDIENCE`: set explicitly to the verified production identity configuration.
- Explicit cloud downstream URLs: `AI_PLATFORM_URL`, `AD_SERVICE_URL`, `ANALYTICS_SERVICE_URL`, `BILLING_SERVICE_URL`, `DOMAIN_SERVICE_URL`, `EXCHANGE_SERVICE_URL`, `FREE_DOMAIN_SERVICE_URL`, `LIVE_SERVICE_URL`, `MEET_SERVICE_URL`, `MESSAGING_SERVICE_URL`, `NOTIFICATION_SERVICE_URL`, `OAUTH_SERVICE_URL`, `PAYMENT_SERVICE_URL`, `SOCIAL_SERVICE_URL`, and `STORAGE_SERVICE_URL`. Every URL must resolve to a separately deployed, reachable cloud service; do not point them at the public Shopnoltd domains until their routing is independently verified off PC-1.
- `CORS_ORIGINS`: exact additional origins if needed; Shopnoltd HTTPS subdomains are covered by the configured origin regex.

Do not paste secrets into GitHub, this document, build arguments, or logs. Configure them through the Render environment-variable interface.

## Health and smoke checks

- `GET /healthz` (or `GET /health`) checks process health only.
- `GET /readyz` checks PostgreSQL and Redis connectivity.
- Verify authenticated read-only API routes, browser CORS, payment handoff, and the agent/dashboard integration against staging before routing production traffic.
- Check logs for database/Redis connection errors and confirm no migration statements are executed when `AUTO_MIGRATE_DATABASE=false`.

## Cutover safeguards

1. Identify the authoritative source database and Redis dataset from sanitized runtime configuration; do not infer them from code defaults.
2. Take and verify restorable backups before any migration.
3. Compare required tables, row counts, indexes, constraints, and representative records between source and Neon.
4. Apply schema changes through reviewed migration scripts, not API startup.
5. Keep the current service and PC-1 workloads available until cloud smoke tests and rollback are proven.
6. Do not change DNS, OAuth, payment routing, device pairing, or production secrets as part of an unverified deployment.

## Resource offload boundaries

Render hosts application compute; Neon hosts PostgreSQL; Cloudflare Pages hosts static frontend assets; GitHub hosts source, configuration, CI/CD and encrypted backup artifacts within repository/file limits. GitHub and Pages do not replace live compute, Redis, or general-purpose persistent application storage. PC-1 RAM/storage pressure is not considered offloaded until production traffic and background workloads have demonstrably moved and local workload shutdown has been separately approved.
