# Shopnoltd cloud resource allocation and PC-1 offload

**Updated:** 2026-12-19  
**Purpose:** Reduce PC-1 RAM, CPU, and local-disk pressure without breaking Shopnoltd. This is a target architecture and read-only account snapshot, not authorization to cut over production traffic or delete local data.

## Required allocation

| Target | Responsibility | Boundaries |
|---|---|---|
| Render server 1 — `shopnoltd` | Existing Payment Platform/API workload | Keep payment/API role isolated. Do not repoint its root directory or replace it with the Agent Service. Verify Neon connectivity, health, authentication, and capacity before moving any API workload. |
| Render server 1 — `shopnoltd-keycloak-cloud` | Cloud identity service | Preserve Keycloak realm/client/issuer/callbacks and its database relationship. Identity migration requires separate parity tests. |
| Render static site — `shopnoltd-web-portal` | Existing portal static hosting during transition | Keep as rollback until Cloudflare Pages has an independently verified build, route, auth callback, CSP, and domain configuration. |
| Render server 2 — `shopnoltd-dashboard` | Existing `agent-service` deployment | Target for agent orchestration and dashboard. Browser/Chromium, model provider, WebSocket, memory, and tenant-isolation tests are required. Do not assume a Free instance can host Chromium reliably. |
| Neon — `shopnoltdapp`, `production` | PostgreSQL application data | Primary managed data target. Use TLS and pooled connections; keep credentials server-side and least-privileged. Verify exact database identity before changing any DSN. |
| Cloudflare Pages | Static frontend delivery | Build/deploy static assets with GitHub integration or Actions. Pages is not a persistent API, database, Chromium, or shell host. Keep Render static portal as rollback until cutover passes. |
| Cloudflare Workers | Lightweight routing and edge handlers | Stateless, bounded request processing only. Do not place long-running jobs, browser sessions, or persistent storage here. |
| GitHub + Actions + GHCR | Source, review, CI/CD, manifests, immutable container images, encrypted backup metadata/artifacts | Prefer GitHub-hosted runners for non-cluster CI. GitHub Actions are bounded jobs, not always-on production compute. Never commit secrets or unencrypted database dumps. |
| PC-1 Windows + WSL/Ubuntu + K3s | Temporary administration, essential connectivity, controlled rollback | Do not treat PC-1 as the production application/database host after cloud parity. Keep only minimum required local services until cutover and rollback gates pass. |

## Read-only Render inventory observed 2026-12-19

Two linked Render workspaces were inspected. The account links expose these services:

**Render workspace 1**
- `shopnoltd-web-portal`: Static Site, repository root build runs `platform/web-portal`, published from `dist`.
- `shopnoltd`: Web Service, root Dockerfile, Free plan, auto-deploy disabled. Existing service is the Payment Platform v5 workload; do not repurpose it.
- `shopnoltd-keycloak-cloud`: Web Service, `platform/keycloak`, Free plan.

**Render workspace 2**
- `shopnoltd-dashboard`: Web Service, repository root `agent-service`, Dockerfile `agent-service/Dockerfile`, Free plan, health check `/health`, branch `ops/render-agentserver-adoption`.

A recent Render metrics query returned approximately 55.9 MB and 78.3 MB memory samples for the `shopnoltd` API and `shopnoltd-dashboard` respectively, with low sampled CPU. These are individual recent points, not capacity guarantees, peak usage, or proof of sustained health. Static Site and Keycloak metric series were empty in that query. Check longer time ranges and deploy events before sizing or moving additional workloads.

## Read-only Neon inventory observed 2026-12-19

- Project: `shopnoltdapp` (`floral-field-00153949`), PostgreSQL 17, region `aws-ap-southeast-1`.
- Primary/default branch: `production` (`br-super-sun-a14qcovg`), state `ready`, reported logical size about 60.2 MB.
- Additional branches `keycloak-migration-staging-20261219` and `shopnoltd-fix-audit-20261206` exist. Do not delete them or treat them as production.
- No database credentials or connection-string values were read.

## Cutover sequence

1. **Measure first:** collect PC-1 process/WSL/K3s RAM, CPU, disk, PVC, and IO data; collect Render CPU/memory/instance/HTTP metrics over a representative time window; check Neon connections, compute, storage, and backup/restore status.
2. **Prove data path:** from the existing Render API, run non-destructive connectivity checks against the verified Neon production database. Confirm expected tables/schema and read/write behavior with the correct application role. Do not guess between database names or expose secret values.
3. **Prove Agent Service:** deploy/test only on the existing second Render service; confirm cloud-reachable Keycloak, LiteLLM/model catalog, MCP, browser endpoint, and authenticated WebSocket. Current Agent Service source has Kubernetes-only dependencies for Browserless, LiteLLM, and AI Platform; those names do not resolve from Render without replacement endpoints.
4. **Prove frontend:** build and preview Cloudflare Pages from the repository. Test login/callback/logout, protected routes, API calls, CSP, static assets, and browser extension/agent flows. Keep the Render Static Site live as rollback.
5. **Move storage deliberately:** PostgreSQL records belong in Neon. Encrypted database backups and small deployment artifacts belong in the private GitHub backup repository within GitHub file/retention limits. Large user uploads, screenshots, generated files, and browser downloads need a verified object-storage service and lifecycle/restore policy; GitHub repository storage is not a general object store.
6. **Shift one dependency at a time:** change only the relevant service endpoint after health, auth, data parity, and rollback tests pass. Keep production DNS and tunnel routes unchanged until the corresponding new origin is proven.
7. **Reduce PC-1:** after cloud parity and a stability window, remove nonessential local workloads one by one only with a dependency/PVC/backup review. Keep Windows PowerShell and Ubuntu/WSL available for administration as requested. Do not unregister WSL, delete K3s volumes, or shut down rollback services as part of an unreviewed cleanup.

## Non-negotiable safety gates

- No production DNS, OAuth, Keycloak realm/client, Render environment variable, Neon schema/data, payment, device pairing, or token changes without a dedicated reviewed change.
- No production service is stopped, scaled down, deleted, or repurposed in this PR.
- No paid plan or new paid resource is assumed.
- No secrets are printed, committed, or copied into GitHub.
- Do not claim that Cloudflare Pages, Workers, or GitHub alone replace persistent compute.
- Do not claim PC-1 RAM/storage pressure is relieved until workload traffic and storage are actually offloaded and live measurements confirm it.

## Current blockers

- Render service metrics sampled here are sparse; peak/capacity history is not established.
- Render API `DATABASE_URL` value was not read, so Neon connectivity is not proven by this inventory.
- The Agent Service now requires explicit cloud LiteLLM and AI Model Catalog URLs rather than silently defaulting to cluster DNS, starts without assuming a Kubernetes Redis hostname, and exposes `/ready` with non-secret dependency flags. Without an explicit Redis URL, secure extension linking returns HTTP 503 rather than failing at process startup. The Render target still lacks verified cloud browser, model gateway/catalog, and Redis endpoints; two-user browser isolation tests are still required.
- Cloudflare Pages project/custom-domain state was not account-verified in this inventory; current Render static hosting remains the known portal deployment.
- Large binary/user-upload storage has no verified destination in this allocation. GitHub is for source, manifests, CI, container images, and encrypted backups—not arbitrary application file storage.

**Status:** Architecture/inventory and Resource Optimizer UI updated. Agent Service cloud-safety changes now make LiteLLM/model-catalog endpoints explicit, avoid a startup dependency on cluster-only Redis, return actionable configuration errors when secure extension grants are unavailable, and add a non-secret `/ready` diagnostic while keeping `/health` as liveness. This is code-only: it does not provision Redis, a browser runtime, or AI endpoints; move data; change production routing; deploy services; alter secrets; or stop PC-1 workloads.
