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
