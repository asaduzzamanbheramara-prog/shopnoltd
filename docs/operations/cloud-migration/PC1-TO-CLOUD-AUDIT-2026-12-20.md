# PC-1 to Cloud Migration — Verified Audit (2026-12-20)

## Executive result

The PC-1 host is still under material pressure. The current cloud inventory is not yet a complete replacement for its Kubernetes services. Do not cut production traffic over or remove local state until the missing API and agent dependencies have been deployed and tested.

## PC-1 measurements (read-only, Windows)

| Measurement | Observed |
|---|---:|
| Physical RAM | 15.83 GB |
| Free physical RAM at sample time | 1.26 GB |
| `vmmemWSL` working set | about 6.10 GB |
| C: free space | 13.23 GB of 237.08 GB |
| Ubuntu WSL `ext4.vhdx` logical file length | 129.29 GB |
| Ubuntu WSL `ext4.vhdx` allocated sparse ranges | about 94.46 GB |
| Docker WSL `docker_data.vhdx` file length | about 8.50 GB |

The Ubuntu VHDX is a sparse file. The allocated-range measurement is from Windows `fsutil sparse queryrange`; it is a host-file allocation measurement, not a Linux filesystem `df` result. WSL service is running, but a live `wsl --list --verbose` diagnostic did not complete during the sample. No WSL distro, K3s service, container, process, or volume was stopped or deleted.

## Render inventory and observations

**Workspace 1**
- `shopnoltd`: existing Free web service, root Dockerfile, auto-deploy disabled. Its deployed OpenAPI identifies it as **Shopnoltd Complete Platform v5.0.0** and exposes 28 paths. It is not the Unified Customer API.
- `shopnoltd-keycloak-cloud`: existing Free Keycloak web service.
- `shopnoltd-web-portal`: existing static site; its latest observed deploy was live.

**Workspace 2**
- `shopnoltd-dashboard`: existing Free web service rooted at `agent-service`, branch `ops/render-agentserver-adoption`; its `/health` endpoint returned `{"status":"ok"}`. The tested `/ready` path returned 404, so readiness/dependency parity is not proven.

Recent Render metrics samples were sparse. The API showed memory points around 50–153 MB and the Agent service around 65–82 MB. CPU samples were low. These samples are not capacity guarantees and do not prove browser/AI workload readiness on the Free plan.

## Confirmed Dashboard/API mismatch

- The deployed Render API and `api.shopnoltd.dpdns.org` both expose the same v5.0.0 OpenAPI document (28 paths).
- That document does not list the Dashboard's required Unified API routes, including `/api/v1/users/me`, `/api/v1/wallets/{currency}`, `/api/v1/transactions`, `/api/v1/domains`, and `/api/v1/free-domains/me`.
- The deployed v5 API applies administrator-role verification to private `/api/*` requests. It is not a normal customer bearer-token API.
- The Render API `/health` and `/readyz` endpoints returned healthy/ready, but those probes only prove process liveness and that its configured PostgreSQL state table is present. They do not prove Unified API route coverage.
- The Render API's `shopnoltd_api_state` table has six state keys, each with an empty five-byte JSON value. The separate Neon `public.users` table has 581 rows. Do not assume these two data models are already reconciled.

## Neon production inventory (read-only)

- Project `shopnoltdapp`, ID `floral-field-00153949`, PostgreSQL 17, region `aws-ap-southeast-1`.
- Production branch `br-super-sun-a14qcovg` is ready.
- Databases and approximate sizes: `keycloak_auth` 13 MB; `neondb` 11 MB; `shopnoltd_db` 11 MB; `ads` 7.5 MB.
- `shopnoltd_db` contains 581 rows in `public.users`, 6 in `public.transactions`, 1 in `public.posts`, 3 in `public.messages`, and 0 in `public.wallet_transactions`.
- Neon object storage is enabled. The private bucket `shopnoltd-assets` exists.

The production schema includes user profile, authentication-related, device, contact, and credential-like fields. Do not export raw database rows or unencrypted dumps into GitHub. Use Neon for relational data and private object storage for user files; use the private GitHub backup repository only for encrypted backups and small metadata/manifests.

## Cloud delivery capabilities already present

- `.github/workflows/cloudflare-pages-deploy.yml` builds the portal on GitHub-hosted `ubuntu-latest` and deploys the static assets to the `shopnoltd-web-portal` Pages project.
- This removes the frontend build from PC-1, but does not remove PC-1 API, identity, storage, or K3s dependencies.
- Cloudflare Pages is static delivery; Workers are suitable for small stateless routing/edge logic, not persistent application compute or browser sessions.
- GitHub Actions are bounded CI/CD jobs, not always-on API, database, or browser compute.

## Target allocation

| Resource | Target responsibility |
|---|---|
| Render server 1 (`shopnoltd`) | Consolidated customer/API facade while preserving existing Payment Platform v5 routes and behavior. This requires a reviewed combined API build or equivalent; do not replace the payment API blindly. |
| Render server 2 (`shopnoltd-dashboard`) | Agent orchestration and bounded dashboard/backend tasks. Browser runtime, model gateway/catalog, WebSocket, tenant isolation, and Free-plan memory must pass tests first. |
| Neon PostgreSQL | Users, profiles, devices, activity, work, transactions, wallet and configuration records after schema ownership and migration parity are verified. |
| Neon private object storage | User uploads, screenshots, generated files and other binary objects, with access control and lifecycle/restore policy. |
| Cloudflare Pages | Static portal delivery from GitHub-hosted builds; keep Render static hosting as rollback until domain/auth/API parity is proven. |
| Cloudflare Workers | Lightweight stateless API routing and edge handlers only. |
| GitHub + Actions + GHCR | Source, manifests, schema migrations, CI/CD, container images, encrypted backups and small metadata. No secrets, raw user exports, or large binary uploads in Git. |
| PC-1 | Temporary administration and rollback only after cloud parity. Keep Windows, PowerShell, WSL/Ubuntu and essential device connectivity available during migration. |

## Required gates before PC-1 workload reduction

1. Deploy a Unified Customer API without removing the current payment endpoints. It must expose and authenticate the real customer routes; the current v5 API is insufficient.
2. Verify the API's Neon database identity and least-privileged role without printing credentials. Reconcile the 581-row user data model and payment/wallet data with explicit schema ownership. Do not infer that empty payment-state snapshots represent the production wallet ledger.
3. Move each upstream dependency off cluster-local DNS or replace it with a verified cloud service endpoint. Missing cloud URLs must fail closed with actionable diagnostics.
4. Verify Keycloak login/callback/logout and customer-vs-admin authorization; preserve realm, client, issuer, tokens, and user records.
5. Verify Agent model listing, authenticated inference, browser launch, WebSocket transport, per-user session isolation, downloads policy and cleanup from the Render runtime.
6. Verify Pages custom domain, SPA routes, CSP, auth callback, API routing and browser/device flows while retaining rollback.
7. Verify encrypted backup creation and restore from Neon; verify private object-storage access and restore.
8. Observe a stability window and compare PC-1 RAM/CPU/disk/IO before reducing local workloads. Decommission K3s/PVCs only in a separately reviewed operation.

## Actions deliberately not taken

No Render service was repurposed or scaled; no new paid service was created; no Render environment values or secrets were read or changed; no DNS/Cloudflare tunnel route, Keycloak setting, Neon data/schema, GitHub secret, payment, profile, device pairing, or production workload was changed; no local files, WSL distributions, VHDX files, K3s volumes, or containers were deleted.


## Additional code-level blockers found during Render portability review

The repository's existing `platform/api-service` is a useful Unified API candidate, but it is **not currently Render-ready** and must not be deployed by simply changing the existing Render service's Dockerfile:

- Its startup imports a shared Redis client whose default host is `redis.shopno-data.svc.cluster.local:6379`. The startup dependency gate requires both PostgreSQL and Redis to answer; the default Redis hostname is Kubernetes-only.
- The API's `Settings.redis_url` default is also Kubernetes-only. The shared Redis client currently reads `REDIS_HOST` and `REDIS_PORT`, not `REDIS_URL`; setting only `REDIS_URL` would not redirect that client.
- API facades contain hard-coded Kubernetes service URLs, including social, messaging, meet, live, exchange, payment, OAuth, AI, paid-domain, free-domain and storage services under `*.svc.cluster.local`. These are not reachable from Render without an explicit cloud endpoint strategy.
- The API startup calls SQLAlchemy `Base.metadata.create_all` and then executes compatibility DDL/updates on the configured database. Do not point this startup at the existing Neon production database until schema ownership, migration ordering, least-privileged permissions, and a tested backup/restore plan are established.
- The API now skips startup schema mutation by default outside Kubernetes; external DDL requires the explicit `SHOPNOLTD_ALLOW_STARTUP_SCHEMA_SYNC=true` opt-in. Kubernetes retains its legacy behavior. This is a safety guard, not a replacement for versioned migrations; Neon cutover remains blocked until migrations and schema parity are verified.
- The API service's route definitions do include customer-facing facade paths such as `/api/v1/users/me`, `/api/v1/wallets/{currency}`, `/api/v1/transactions`, `/api/v1/domains`, and `/api/v1/free-domains/me`; however, several handlers proxy to the Kubernetes-only upstreams above. Route presence alone is not proof that a route works in the cloud.
- The existing Render `shopnoltd` service is still configured to build the repository-root `./Dockerfile`, branch `main`, with auto-deploy disabled. The existing second Render service is rooted at `agent-service`. No Render service configuration was changed.

### Safe next implementation sequence

1. Add explicit, validated cloud endpoint settings for every required upstream and fail startup/readiness with a clear missing-dependency report; do not silently fall back to cluster DNS in Render.
2. Make Redis a deliberate deployment dependency: either provision/use an already-authorized compatible cloud endpoint, or refactor only the routes that truly require Redis and prove their behavior without it. Do not create a new paid resource.
3. Move startup DDL into reviewed, versioned migrations and make application startup read-only with respect to schema.
4. Preserve the existing Payment Platform v5 API as a separately tested compatibility surface; do not route customer payment operations to a new backend until authenticated read-only parity and payment regression tests pass.
5. Add contract tests that exercise the real upstreams and customer authorization, not only OpenAPI route declarations.
6. Only after those gates pass, prepare a Render deployment plan for the existing first Render service. Keep its current deployment and the second Render Agent service intact until the replacement is validated and rollback is documented.


## Follow-up implementation on this PR branch

- Updated the shared async Redis client to accept an explicit `REDIS_URL` (including authenticated/TLS URL forms supported by redis-py), while retaining `REDIS_HOST`/`REDIS_PORT` only for Kubernetes deployments.
- The client now refuses to silently use the Kubernetes-only default outside Kubernetes. This makes a missing cloud Redis configuration fail clearly rather than appearing as a mysterious connection timeout.
- Removed the Kubernetes Redis URL default from the Unified API Pydantic settings model.
- These are source changes on this draft PR only. No Redis endpoint has been provisioned or configured, and no Render environment variable has been changed. Render deployment is therefore still blocked until an approved, reachable Redis endpoint is supplied or Redis-dependent behavior is deliberately refactored and tested.
- The remaining hard-coded Kubernetes upstream URLs, startup schema DDL, data-model reconciliation, auth/payment parity and browser workload verification remain blockers. The Redis change alone does not make the API cloud-ready.

## Cloud upstream configuration required before Render cutover

The unified API no longer assumes Kubernetes service DNS is reachable from a Render
runtime for the customer identity, payment, paid-domain, or free-domain facades.
Configure these service base URLs on the Render API service before promoting the
cloud API:

- `SHOPNOLTD_OAUTH_SERVICE_URL` — authenticated identity/user API base URL.
- `SHOPNOLTD_PAYMENT_SERVICE_URL` — payment/wallet/transaction API base URL.
- `SHOPNOLTD_BILLING_SERVICE_URL` — billing-engine API base URL for service health and billing integrations.
- `SHOPNOLTD_DOMAIN_SERVICE_URL` — paid-domain API base URL.
- `SHOPNOLTD_FREEDOMAIN_SERVICE_URL` — free-domain API base URL.
- `SHOPNOLTD_SOCIAL_SERVICE_URL` — social/profile/connection API base URL.
- `SHOPNOLTD_MESSAGING_SERVICE_URL` — messaging API base URL.
- `SHOPNOLTD_MEET_SERVICE_URL` — meeting/call API base URL.
- `SHOPNOLTD_LIVE_SERVICE_URL` — live-stream API base URL.
- `SHOPNOLTD_EXCHANGE_SERVICE_URL` — currency-exchange API base URL.
- `SHOPNOLTD_NOTIFICATION_SERVICE_URL` — notification API base URL.
- `SHOPNOLTD_STORAGE_SERVICE_URL` — private object-storage API base URL.
- `SHOPNOLTD_AI_SERVICE_URL` — AI inference, provider and model API base URL.
- `SHOPNOLTD_ANALYTICS_SERVICE_URL` — analytics collection and reporting API base URL.
- `SHOPNOLTD_AD_SERVICE_URL` — advertising API base URL.

Each value must be an HTTPS service origin/base path that is actually deployed,
reachable from the Render API service, and accepts the forwarded Keycloak bearer
token. Do not point these values at the public portal or at the API service itself.
The Kubernetes service DNS defaults are retained only when
`KUBERNETES_SERVICE_HOST` is present. Outside Kubernetes, a missing URL fails
closed with HTTP 503 instead of attempting an unreachable cluster-local hostname.

The social, messaging, meeting, live-stream, exchange, and notification facades also require the explicit cloud origins listed above. Their cluster-local defaults are used only when the process is running inside Kubernetes; an unconfigured external deployment fails closed with HTTP 503.

Cloud upstream URL settings are accepted only as HTTPS origins outside Kubernetes because the facade forwards user bearer tokens. Kubernetes service DNS defaults remain HTTP only inside Kubernetes. An external `http://` value is treated as unconfigured and returns HTTP 503.

No Render environment values are populated by this code change: the actual
service origins and their auth compatibility must be verified before setting them.


## Live cloud inventory refresh (2026-12-20)

This section records a fresh read-only check of both connected Render accounts and the Neon production branch. It supersedes assumptions that the account labels alone prove two dedicated, fully migrated application servers.

### Actual Render service inventory

| Render account | Service | Type / configuration | Current role |
|---|---|---|---|
| Primary | `shopnoltd` | Free Docker web service, Oregon, 1 instance, root `./Dockerfile`, branch `main`, auto-deploy off | Existing Platform v5 API/payment compatibility service |
| Primary | `shopnoltd-keycloak-cloud` | Web service | Identity |
| Primary | `shopnoltd-web-portal` | Static site | Existing portal delivery |
| Render 2nd account | `shopnoltd-dashboard` | Free Docker web service, Virginia, 1 instance, root `agent-service`, branch `ops/render-agentserver-adoption`, auto-deploy on | Agent/dashboard |
| Render 2nd account | `PgHero-dpg-d5mal114tr6s73cgm0g0-a` | Web service | Database monitoring utility |

**Important:** the two Render accounts do not currently contain two general-purpose API servers. The second account has the Agent/dashboard service plus PgHero; the first has the existing API, Keycloak and static site. Do not repurpose PgHero or Keycloak as the second application server.

### Render resource samples

A fresh short-window metrics sample reported the following limits and observed memory:

| Service | Reported memory limit | Latest observed memory sample | Reported CPU limit |
|---|---:|---:|---:|
| `shopnoltd` API | 512 MiB | about 57 MiB (one instance); earlier sample about 92 MiB | 0.15 CPU |
| `shopnoltd-dashboard` | 512 MiB | about 78 MiB | 0.15 CPU |

These are brief monitoring samples, not sustained load tests or a capacity guarantee. They do not establish that browser sessions, concurrent AI inference, WebSockets or customer traffic can safely run on these Free instances. Keep browser concurrency conservative until load and isolation tests pass.

### API environment configuration audit (names only; no secret values read)

The existing Render API currently lists only these service-level environment variable names: `ADS_DATABASE_URL`, `DATABASE_URL`, and `PORT`.

The following required cloud configuration names are **not present** in that service-level list:

- `REDIS_URL` / `REDIS_HOST` — required by the current shared Redis client path unless Redis-dependent behavior is safely removed or redesigned.
- `SHOPNOLTD_OAUTH_SERVICE_URL`
- `SHOPNOLTD_PAYMENT_SERVICE_URL`
- `SHOPNOLTD_DOMAIN_SERVICE_URL`
- `SHOPNOLTD_FREEDOMAIN_SERVICE_URL`

Render's environment-variable listing does not include values and may omit variables inherited from linked environment groups. Therefore, this check confirms only that the names are not in the service-level variable list; linked groups must be reviewed separately in the Render dashboard before any configuration change.

The Agent service's service-level variable names include `DATABASE_URL`, `BROWSER_MODE`, `BROWSER_CONCURRENCY`, `AI_MODEL_CATALOG_URL`, `LITELLM_URL`, `LITELLM_KEY`, and Neon private-storage settings. Names only were inspected; values were not read. This does not prove that the configured endpoints are reachable or that browser execution is production-ready.

### Neon production branch and storage

- Production branch `br-super-sun-a14qcovg` is Ready and is the default/protected-state review target; current metadata reports it is not protected.
- The branch contains the existing `neondb`, `shopnoltd_db`, `keycloak_auth`, and `ads` databases.
- Private object-storage bucket `shopnoltd-assets` exists.
- The `shopnoltd_db` catalog summary reports approximately 67.8 MB logical size at this check.
- No database rows, schema, bucket objects, credentials, or connection strings were changed or exported.

### Current GitHub validation status

The latest observed PR-head workflows for commit `de6ea5c584ea1b5796efd94bbb8fe12babcbdae6` were still queued/pending at the time of this refresh, including CI, Platform CI, Security Scan, Cloud-first production smoke gate and Production Release Gate. No passing result is claimed. Keep PR #1086 Draft and do not merge or deploy until the tests complete and the live customer-route contract genuinely passes.

### Safe next steps

1. Continue the cloud-portability work in the PR branch; add real tests for cloud upstream selection and fail-closed behavior.
2. Review linked Render environment groups in the dashboard; do not copy or print secret values into GitHub or chat.
3. Map each customer facade to an actually deployed cloud implementation. Do not invent upstream URLs or route payment/wallet traffic to the wrong service.
4. Resolve Redis deliberately without adding paid resources: confirm an already-authorized endpoint or refactor and test the dependent features before deployment.
5. Build a genuine second Render application workload only after reviewing a no-new-paid-resource deployment plan; do not change PgHero or Keycloak.
6. Keep Neon as the durable relational/object-storage layer, Pages as static frontend delivery, and GitHub Actions as bounded build/deploy automation. None of these replaces a continuously running browser/API process.
7. Reduce PC-1 workloads only after route, data, auth, backup/restore, browser and load parity are demonstrated.

The cloud-portability review also updated the Direct Payments, Payment Accounts,
Admin, storage, advertising, analytics, AI, blog, social/work, affiliate, referral,
and work-escrow facades to use validated cloud upstream URLs. Shared URL resolution
accepts only HTTPS external origins and preserves Kubernetes DNS only when
`KUBERNETES_SERVICE_HOST` is present. Payment and referral settlement paths fail
closed with HTTP 503 if their external payment origin is missing; they do not send
funds to an implicit cluster-local destination. These are draft-PR source changes,
not deployed production configuration. The corresponding cloud URL variables must
point to real, separately deployed service origins before the Render API can be
promoted.


## External database startup safety change on this PR

The Unified API now performs a read-only `SELECT 1` on its configured database at startup when running outside Kubernetes, instead of automatically running `create_all`, compatibility `ALTER TABLE`, index creation, or data updates. External startup schema synchronization requires the explicit `SHOPNOLTD_ALLOW_STARTUP_SCHEMA_SYNC=true` setting. Kubernetes keeps its current compatibility path. This prevents an accidental Render-to-Neon deployment from silently changing production schema, but it does not certify Neon schema compatibility or replace a reviewed migration sequence.


## Render dependency inventory follow-up (2026-12-20)

A second read-only inventory was completed across both connected Render workspaces. Environment-variable values were not read.

### Existing Key Value resources

| Workspace | Resource | Plan/region | Persistence | Observed purpose/limitation |
|---|---|---|---|---|
| Primary workspace | `shopnoltd-cloud-redis` | Free / Oregon | Off | Available Redis 8.1.13 instance. Candidate for a bounded cache/session dependency only after connectivity, ACL/TLS, eviction behavior, and data-loss implications are tested. |
| Second workspace | `shopnoltd-agent-grants` | Free / Virginia | Off | Existing Redis 8.1.13 resource. It is in a separate Render workspace and must not be assumed reachable from the Agent service without verifying cross-workspace networking and credentials. |

Neither resource is configured as durable storage: both report persistence mode `off`. Do not use either as the sole durable store for wallet/transaction records, long-lived task history, or other authoritative data. Neon remains the intended relational source of truth. A Redis cache loss must not corrupt authoritative records.

### Current service environment-key inventory

- Primary Render API service `shopnoltd`: `DATABASE_URL`, `ADS_DATABASE_URL`, `PORT` only. No Redis endpoint key is currently present.
- Second-workspace Agent service `shopnoltd-dashboard`: AI/model, browser, Keycloak, MCP, mail and Neon object-storage keys are present by name; no `AGENT_REDIS_URL` or `REDIS_URL` key is present. Secret values were not accessed.
- The Agent Kubernetes manifest on the reviewed branch still describes Kubernetes Redis at `redis.shopno-data.svc.cluster.local:6379/5`, and sets task persistence true there. Its Render environment is a separate configuration; do not assume the Kubernetes setting exists in Render.
- The Agent source's `/health` endpoint returns a static process-level OK response. It does not validate Redis, model gateway, model catalog, Chromium launch, or WebSocket readiness.

### Container/deployment distinction confirmed

- The repository-root `Dockerfile` builds the legacy `app_platform.api.main:app` service on port 8000.
- `platform/api-service/Dockerfile` builds the Unified API `app.main:app` on port 8080.
- `agent-service/Dockerfile` builds the Playwright-based Agent service on port 8080.
- Therefore, changing the current Render API service's Dockerfile/root directory is a backend replacement, not a harmless redeploy. Preserve the current payment API until a separately validated compatibility deployment and rollback path exist.

### Next safe implementation gate

1. Determine whether the existing Primary-workspace Redis can serve the API service through Render private networking and supported credentials/TLS. Its Free plan and persistence-off setting make it a cache/session candidate only, not durable task storage.
2. Determine whether the second-workspace Redis can be reached by the Agent service. If not, keep task persistence disabled in the cloud until an approved compatible endpoint is available; do not point it at a guessed hostname.
3. Add an explicit dependency-readiness endpoint to the Agent service that reports boolean readiness for Redis (when required), model catalog, inference gateway, and browser launch without exposing secret values or internal credentials.
4. Exercise the Agent browser and WebSocket flows from the deployed Render runtime, including two-user isolation and cleanup. A static `/health` response is not acceptance evidence.
5. Keep the current payment API, both Agent deployments, Neon data, and PC-1 workloads intact until all cutover gates pass.

**No configuration or production resources were changed during this follow-up audit.** No new services were created, no deployments were triggered, and no DNS, secrets, database data/schema, or PC-1 resources were modified.


## 2026-12-20 follow-up: runtime readiness and Redis configuration

A source-level inspection after the Render inventory found additional cutover blockers:

- The Agent service exposes `/health` as an unconditional process response. It does not expose a readiness endpoint, and its startup hook only enters the MCP session manager. A Render `/health` 200 therefore does not establish that Redis task persistence, the LiteLLM gateway/model catalog, or a remote Chromium/CDP endpoint is usable.
- Agent browser execution in CDP mode requires `BROWSER_WS_ENDPOINT`; without it the implementation can fall back to the authenticated browser extension. This is a valid fallback path, but it is not equivalent to a cloud-hosted isolated Chromium session.
- Agent defaults for `LITELLM_URL`, `AI_MODEL_CATALOG_URL`, `AGENT_REDIS_URL`, and the affiliate API URL still reference Kubernetes-only service DNS names. Render deployments must explicitly provide reachable cloud endpoints before these features can be considered ready.
- Agent task persistence is disabled unless `AGENT_PERSIST_TASK_DATA=true`. If enabled, its Redis client defaults to Kubernetes-only Redis DNS unless `AGENT_REDIS_URL` is supplied. The existing Render Redis resources have persistence disabled; Redis must not be treated as durable task history.
- Unified API imports a shared Redis client from `shopno_core.database.redis` and blocks startup on PostgreSQL plus Redis dependency checks. The service-local `app.core.redis_client` file is not the imported client, so its optional setting alone does not prove the runtime Redis configuration. The actual shared-core client and its packaging/configuration must be traced before setting production environment variables.
- Unified API `/readyz` checks PostgreSQL and Redis, while `/health` only returns process status. The current Render legacy Payment v5 service is still not the Unified API and must not be repointed by changing its Dockerfile.

### Safe next gate

1. Trace the exact `shopno_core.database.redis` implementation and the dependency package version included in the Unified API image.
2. Verify network reachability and authentication for the existing Redis resources from the intended Render service locations; do not assume cross-workspace private networking.
3. Add an Agent readiness contract that distinguishes process health from configured persistence, model gateway/catalog, and browser transport readiness; test the extension-only fallback separately.
4. Keep the existing Payment v5 API untouched. Run the Unified API as an independently validated service only after all upstreams, database migrations, auth, route contracts, and rollback are ready.
5. Do not disable PC-1 services or claim RAM/storage relief until the cloud service path passes end-to-end tests and a verified restore/stability window.


## 2026-12-20 implementation: Agent readiness contract

- Added `GET /readyz` to the Agent service. It distinguishes process liveness (`/health`) from cloud dependency readiness.
- Readiness now identifies Kubernetes-only model gateway/catalog defaults, reports whether task persistence is disabled or Redis-backed, and reports the configured browser transport mode without falsely claiming that an extension is already paired.
- When task persistence is enabled, readiness performs a bounded Redis ping and returns HTTP 503 if that dependency is unavailable. With persistence disabled, the endpoint explicitly reports memory-only task state rather than claiming durable history.
- Added tests for Kubernetes-only model endpoint rejection and the extension-fallback / persistence-disabled state.
- This change is code-only on the migration PR branch. It has not been deployed to Render. CI runs were queued at the time of this audit; passing tests are not yet claimed.

## Unified API shared Redis client confirmation

The exact shared implementation is `shared/libraries/python/shopno_core/database/redis.py`, copied into the API image by `platform/api-service/Dockerfile`. Outside Kubernetes it raises at import time unless `REDIS_URL` or explicit `REDIS_HOST` is set. Therefore, any independent Render deployment of the Unified API must receive an approved, reachable Redis endpoint before it can start. Do not add that endpoint to the legacy Payment v5 service or repoint that service's Dockerfile.
