# Shopnoltd Strict Free-Only Cloud Migration Plan

**Status:** Planning/preflight only. No production resource, DNS record, secret, database, or deployment is changed by this document.

## Non-negotiable constraints

- $0 recurring spend; do not enable Pay-as-you-go, paid plans, paid add-ons, trial-only compute, or over-quota billing.
- Do not use PC-2 or Android Realme 35 as compute or migration dependencies.
- Preserve the current production database, Keycloak realm/users/clients, payment records, webhook state, files, DNS, and secrets.
- Never copy secret values into Git, logs, chat, CI artifacts, or public frontend configuration.
- Keep the current website/API endpoints working until a replacement passes the full release gate.
- No destructive database migration, DNS cutover, or shutdown of PC-1 until backup restore and rollback are proven.

## Current repository/runtime facts verified during preflight (2026-12-02)

- Git source of truth is `main`; planning branch is based on `fa128f8639ea3977f722b0b4c4eb0f303fe8dc74`.
- The public React portal is already built for static hosting (Vite build + public-route prerender) and Cloudflare Pages currently serves the project.
- Render has one `shopnoltd` Free Docker web service, one instance, Oregon, with Auto Deploy disabled. No Render PostgreSQL instance is attached to the account.
- The root Render Dockerfile starts `app_platform.api.main:app`; this is not the same codebase as the full `platform/api-service` unified API.
- The full `platform/api-service` requires PostgreSQL and Redis; Keycloak is a separate stateful service. Production PostgreSQL and Keycloak use persistent volumes in the existing Kubernetes deployment.
- The full functionality gate explicitly requires real runtime verification; code presence or HTTP 200 alone is not proof of a live feature.

## Candidate free-cloud layout

| Layer | Candidate | Role | Constraint |
|---|---|---|---|
| Static website | Existing Cloudflare Pages Free | React portal, assets, public routes | Keep current Pages deployment; do not change custom domains until verified |
| Edge routing | Existing Cloudflare Free DNS/Proxy; Tunnel only if needed | HTTPS, WAF/routing, API host routing | Reuse existing zone; no new DNS records during preflight |
| Persistent compute | Oracle Cloud Infrastructure Always Free Ampere A1, if account/capacity permits | One small ARM64 Linux VM for core stateful/runtime services | Current official allowance: 2 OCPUs + 12 GB RAM total and 200 GB Always Free block volume; capacity is not guaranteed; idle instances can be reclaimed |
| Database | PostgreSQL on the Always Free VM with attached block volume | Existing Shopnoltd PostgreSQL schemas/data | Encrypted backup/restore, WAL/backup checks, no Render Free Postgres |
| Cache/queue | Redis on the same VM, only if measured memory allows | API dependencies and lightweight jobs | No in-memory-only service as durable data store |
| Identity | Existing Keycloak realm migrated only after tested realm+DB backup/restore | Existing OIDC identity and clients | Keep issuer/client IDs and redirect URLs stable; do not switch to a new identity provider during DB migration |
| API | Existing FastAPI unified API image/code, ARM64 compatibility audit first | Main business API | Requires PostgreSQL + Redis; separate from root Render API |
| CI/CD | GitHub Actions hosted runners | Build, tests, ARM64 image publication, smoke tests | Do not depend on self-hosted PC-1 runner for cloud deployment |
| Artifact images | GHCR | Immutable container images | Verify ARM64 manifests before deploying to A1 |

Oracle's Always Free compute allocation is limited and subject to capacity. OCI documentation also describes idle-instance reclamation; therefore this is a best available $0 persistent-compute candidate, not an uptime guarantee. If an Always Free A1 instance cannot be provisioned, do not silently substitute a paid or trial resource.

## Migration phases and gates

### Phase 0 — Read-only inventory (current phase)
- Inventory public endpoints, Render service configuration, Cloudflare Pages project/domain status, K8s Deployments/PVCs, image architectures, PostgreSQL databases/schemas/sizes, Redis usage, Keycloak realm/client/user counts, object storage and scheduled jobs.
- Identify the exact authoritative production PostgreSQL database. Do not infer it from the root Render API or a test/isolated restore.
- Record service-to-service dependencies and required environment-variable *names only*; never export values to reports.
- Verify all existing backup artifacts and perform an isolated restore test.

**Gate:** A signed-off inventory identifies the authoritative data sources, backup restore succeeds, and every required workload has an ARM64 or compatible deployment path.

### Phase 1 — Provision free cloud sandbox
- Provision only resources explicitly marked Always Free in OCI; do not upgrade the account or select paid shapes/volumes/IPs.
- Configure cost controls/usage monitoring where available, but do not treat alerts as a hard billing cap.
- Harden Ubuntu/Oracle Linux, SSH, firewall, non-root runtime, encrypted storage, and a private management path.
- Build a separate sandbox endpoint; production DNS remains unchanged.

**Gate:** Console confirms every resource is Always Free; monthly projected charge is $0; remote access and restore path work.

### Phase 2 — Build core cloud stack
- Publish/test ARM64 images for PostgreSQL, Redis, Keycloak, API, and Cloudflare Tunnel/edge connector as needed.
- Deploy only core services first; keep resource requests/limits conservative and measure peak memory/CPU.
- Restore a verified copy of PostgreSQL and Keycloak into the sandbox; run migrations only against the copy.
- Use separate sandbox credentials and OIDC clients. Production secrets remain untouched.

**Gate:** API readiness, database connectivity, Redis health, Keycloak OIDC discovery/login/refresh/logout, and backup restore all pass.

### Phase 3 — Application compatibility and end-to-end tests
- Point a private/sandbox portal build at the sandbox API and Keycloak issuer.
- Test normal/admin authorization, social/blog, Work, wallet/ledger read paths, payment sandbox callbacks/idempotency, domains, AI provider state, storage, device registry, and scheduled jobs.
- Keep unconfigured integrations visibly unavailable; never simulate payment success, domain registration, device connectivity, or AI provider success.
- Load-test within Always Free limits and test service restart/recovery.

**Gate:** All applicable checks in `docs/FULL-FUNCTIONALITY-GATE.md` pass. Features that require additional compute or external paid provider contracts remain explicitly unavailable.

### Phase 4 — Controlled cutover
- Take a final encrypted, verified backup and record database LSN/restore point.
- Freeze writes only during the approved short cutover window; replicate/restore and verify row counts, ledger totals, users, realm/client IDs, and key relationships.
- Switch one hostname at a time only after DNS TTL and rollback plan are prepared.
- Keep old services and data intact and read-only until the new stack passes post-cutover smoke tests.

**Gate:** Login, authorization, critical API operations, payment webhook verification, database integrity, and public endpoint smoke tests pass. If any gate fails, restore old routing and resume the old runtime.

### Phase 5 — Decommission only after stability
- Observe the new environment through an agreed stability period and verify backups from the new environment.
- Remove old compute only after explicit confirmation that all required workloads and data have been safely migrated.
- Keep encrypted recovery backups according to the existing retention policy.

## Explicit non-goals / limitations under strict $0

- Cloudflare Workers Free is suitable for edge logic/static/API glue, not a drop-in runtime for the Python FastAPI + Keycloak + PostgreSQL + Redis stack. Its Free limits include 100,000 requests/day and 10 ms CPU per invocation.
- Render Free web services sleep after 15 minutes idle and use ephemeral filesystems; Render Free PostgreSQL expires after 30 days. It is not the durable production database target.
- Neon/Supabase Free can be useful for isolated prototypes or low-risk ancillary data, but their storage/compute/inactivity limits and the need to preserve the existing PostgreSQL schema/extension/transaction semantics make them unsuitable as an automatic production replacement without compatibility tests.
- One 2-OCPU/12-GB VM cannot be assumed to host every existing microservice, observability stack, Android Cloud, video/chat/remote desktop, AI inference, and production database simultaneously. Prioritize core website/API/auth/data services; measure and defer heavy optional workloads.
- A $0 platform cannot guarantee SLA, capacity, uninterrupted uptime, or every high-compute feature. “Fully functional” is only claimable for capabilities that pass the live release gate.

## Required next inputs before provisioning

The owner must create/confirm an OCI Free Tier tenancy and provide a safe access path through an approved connector or temporary scoped automation identity. Do not send API private keys, passwords, database URLs, or Cloudflare tokens in chat. If OCI is unavailable or the owner declines its account verification requirements, stop and report that no equivalent always-on free compute has been verified; keep the current production environment intact.
