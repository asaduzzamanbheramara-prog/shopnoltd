# Shopnoltd Editorial Read API

A separately deployable, public **read-only** API for published blog articles. It is intentionally independent of the full social-service application and does not import its startup hooks, Redis clients, background workers, auth providers, or schema-creation code.

## Routes

- `GET /api/v2/blog` — the same first 20 published articles as the existing public facade, ordered by `published_at DESC`. Query strings are intentionally ignored to preserve the current `/api/v2/blog` facade contract.
- `GET /api/v2/blog/{slug}` — one published article; drafts and missing slugs both return 404.
- Matching `HEAD` routes.
- `GET /healthz` and `GET /readyz`.

Only GET and HEAD are exposed. There are no authoring, admin, like, comment, save, share, upload, account, payment, or authentication routes.

## Database safety

Set `EDITORIAL_DATABASE_URL` to a dedicated PostgreSQL connection string. Never commit the URL or credentials.

The connection pool requires TLS, is capped at three connections, and sets PostgreSQL `default_transaction_read_only=on` for every connection. Production must additionally use a dedicated database role granted only CONNECT, schema USAGE, and SELECT on the exact editorial tables/columns needed. Do not use the social-service, api-service, owner, migration, or general application database credential. Do not point this service at either Neon database until the actual production database identity is verified and a dedicated read-only role has been provisioned and tested.

No migrations, DDL, table creation, inserts, updates, deletes, or schema discovery run at startup. The API reads the existing `blog_posts` table only. `/readyz` verifies that this table and all ten required columns exist and that the active PostgreSQL session is read-only; a successful TCP/database connection alone is not sufficient to mark the service ready.

## Local validation

```sh
python -m pip install -r requirements-dev.txt
pytest -q
```

## Deployment boundary

Deploy as a separate Render web service using this directory as its root directory and this Dockerfile. Configure `EDITORIAL_DATABASE_URL` as a secret environment variable only after the database identity and read-only role have been reviewed. Set a small instance/pool budget; do not reuse the existing Payment Platform or Agent service. No service is provisioned automatically by this repository change.

Before routing any Pages traffic here, run list/detail JSON parity tests against the existing public API using a safe staging or read-only database. Compare ordering, query-string handling, published-only filtering, timestamps, null handling, canonical/media URLs, 404 and 503 behavior. Keep the current API upstream as the rollback path until a separately reviewed cutover.

This service does not by itself reduce PC-1 load. That benefit occurs only after the service is independently deployed, parity-verified, and the editorial Pages Function is deliberately pointed at it.

## Existing production source verification (2026-12-17)

The repository's current `k8s/services/social-service/deployment.yaml` imports both `social-service-config` and `social-service-secret` through `envFrom`. The checked-in ConfigMap does not define `DATABASE_URL`; the secret's key names and values have not been inspected here. The application settings file contains an in-cluster PostgreSQL default targeting database `social`, but that default is not proof of the effective production connection because the secret can override it.

Accordingly, the effective runtime database hostname, database name, schema, and role remain **unverified**. Do not create a Neon read replica, grant access, configure this service, or change traffic based on the code default alone. The next verification must inspect only sanitized connection identity fields (scheme, hostname, port, database path, and role name) from a live social-service pod; never print the URL, username/password pair, environment dump, or secret contents. Then inspect the actual source table schema and establish a separately reviewed replication/initial-load plan. The existing diagnostic workflow runs on the self-hosted Linux runner and emits pod logs, so it must not be launched as-is for this task.


## Neon compatibility check (2026-12-19)

A read-only inspection of both databases on the existing Neon production branch found that neither `neondb` nor `shopnoltd_db` contains `public.blog_posts`. Both contain a `public.posts` table, but its columns and semantics do not match the `BlogPost` model or this API's published editorial contract. The two databases also contain overlapping user data, so table counts do not establish which one is the authoritative production source.

**Deployment is blocked:** do not configure `EDITORIAL_DATABASE_URL` to either database, create the read-only role, add a guessed table/view, or change Pages routing until the live social-service database identity and actual editorial data source have been reconciled. The new readiness check intentionally returns HTTP 503 for this incompatible schema rather than falsely advertising the candidate as ready. No Neon data, roles, schemas, Render services, or production routes were changed by this check.
