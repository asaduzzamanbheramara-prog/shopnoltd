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

No migrations, DDL, table creation, inserts, updates, deletes, or schema discovery run at startup. The API reads the existing `blog_posts` table only.

## Local validation

```sh
python -m pip install -r requirements-dev.txt
pytest -q
```

## Deployment boundary

Deploy as a separate Render web service using this directory as its root directory and this Dockerfile. Configure `EDITORIAL_DATABASE_URL` as a secret environment variable only after the database identity and read-only role have been reviewed. Set a small instance/pool budget; do not reuse the existing Payment Platform or Agent service. No service is provisioned automatically by this repository change.

Before routing any Pages traffic here, run list/detail JSON parity tests against the existing public API using a safe staging or read-only database. Compare ordering, query-string handling, published-only filtering, timestamps, null handling, canonical/media URLs, 404 and 503 behavior. Keep the current API upstream as the rollback path until a separately reviewed cutover.

This service does not by itself reduce PC-1 load. That benefit occurs only after the service is independently deployed, parity-verified, and the editorial Pages Function is deliberately pointed at it.
