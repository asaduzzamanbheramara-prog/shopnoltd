# Agent service durable-state cutover

## What this change provides

- Optional PostgreSQL persistence for per-user conversation history and browser configuration.
- Uses the Render service's existing `DATABASE_URL` only when explicitly enabled.
- Does not auto-create or auto-migrate schema at application startup.
- Keeps current in-memory behavior by default (`AGENT_STATE_BACKEND=memory`).
- When configured for PostgreSQL, startup fails closed if the reviewed migration has not been applied.
- Provides explicit `delete_user(user_id)` and `purge_before(cutoff)` store operations for account-lifecycle and retention integrations. These operations do not run automatically.

## Required staged rollout

1. Establish the authoritative production database from the live social-service runtime identity and reconcile it with Neon. The two Neon databases currently have matching table names/counts, which is not proof that either is authoritative.
2. Take and verify a restorable backup of the selected database.
3. Apply `migrations/001_agent_user_state.sql` to the selected database in a reviewed maintenance step.
4. Set `AGENT_STATE_BACKEND=postgres` on Render #2 only after confirming its existing `DATABASE_URL` points to that exact database. Never copy the URL into GitHub or logs.
5. Deploy the agent service and verify history/config survive a controlled service restart using a test account.
6. Keep the in-memory fallback deployment and rollback path available until smoke tests pass.

## Lifecycle policy required before production activation

- No retention period is selected by this change. Product/legal requirements must determine the retention window before any scheduled purge is configured.
- `purge_before(cutoff)` deletes rows older than an explicit timezone-aware cutoff; it is an operator/integration primitive, not a background job.
- `delete_user(user_id)` removes both history and browser configuration for one user. It must be called by the approved account-deletion workflow before that workflow is considered complete.
- Neither operation is wired to Keycloak account deletion or an automated retention scheduler yet. Do not claim account erasure or retention enforcement until those integrations are implemented and tested.
- Browser configuration may contain user preferences; access remains scoped by the authenticated user ID.

## Still not migrated

- User workspace files under `/workspace` remain container-local and ephemeral.
- Browser sessions, active sockets, running tasks, extension connections and pending approvals are live process state and must reconnect after restart.
- This migration does not change Render #1, Cloudflare routing, production authentication, device pairing, or PC-1 services.

## Environment

- `DATABASE_URL`: existing PostgreSQL connection string; never commit it.
- `AGENT_STATE_BACKEND`: `memory` (default) or `postgres`.
