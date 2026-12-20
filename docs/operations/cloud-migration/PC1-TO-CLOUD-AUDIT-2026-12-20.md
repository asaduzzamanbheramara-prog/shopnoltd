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
- `SHOPNOLTD_DOMAIN_SERVICE_URL` — paid-domain API base URL.
- `SHOPNOLTD_FREEDOMAIN_SERVICE_URL` — free-domain API base URL.

Each value must be an HTTPS service origin/base path that is actually deployed,
reachable from the Render API service, and accepts the forwarded Keycloak bearer
token. Do not point these values at the public portal or at the API service itself.
The Kubernetes service DNS defaults are retained only when
`KUBERNETES_SERVICE_HOST` is present. Outside Kubernetes, a missing URL fails
closed with HTTP 503 instead of attempting an unreachable cluster-local hostname.

No Render environment values are populated by this code change: the actual
service origins and their auth compatibility must be verified before setting them.
