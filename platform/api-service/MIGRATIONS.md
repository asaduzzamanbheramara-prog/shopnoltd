# API database migrations

The unified API intentionally skips schema changes at startup when
`AUTO_MIGRATE_DATABASE=false`. Apply reviewed migrations explicitly before
enabling endpoints that depend on the new schema.

## Verified Work API schema

The additive migration creates these new tables only:

- `works`
- `work_assignments`
- `work_submissions`
- `work_task_configs`
- `work_sessions`
- `work_evidence`
- `work_events`
- `global_task_rates`
- `work_ratings`

It uses the SQLAlchemy models as the source of truth and records its migration
ID in `shopnoltd_schema_migrations`. It does not modify or migrate the legacy
integer-keyed `jobs`, `job_work`, `job_assignments`, or
`job_submissions` tables. It does not touch users, Keycloak, wallets, or
payment records.

## Explicit execution

1. Confirm the target is the intended production Neon project, branch, and
   database; confirm a current recoverable backup exists.
2. In the API service shell/release environment, with the correct
   `DATABASE_URL`, run:

   ```sh
   python -m app.migrations.run_verified_work_schema
   ```

3. Verify all nine tables and their indexes/foreign keys exist.
4. Deploy/enable the API only after the migration and endpoint smoke tests pass.

Do not set `AUTO_MIGRATE_DATABASE=true` to bypass this process. The migration
is not invoked automatically by application startup.
