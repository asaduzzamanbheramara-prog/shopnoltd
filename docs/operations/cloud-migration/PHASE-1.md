# Shopnoltd PC-1 to Cloud Migration — Phase 1

## Objective

Move production workloads off the PC-1 Kubernetes host while preserving the live site, authentication, data, and Shopnoltd's own Agent Browser. The PC-1 host remains available as a rollback target until cloud parity is demonstrated.

## Current known deployment inventory

| Component | Current known target | Migration direction | Cutover gate |
|---|---|---|---|
| Public web portal | Render Static Site `shopnoltd-web-portal` | Keep on Render; verify custom-domain parity | Live-domain smoke tests pass |
| Platform API | Render Web Service `shopnoltd` (root Dockerfile) | Keep/complete Render deployment | Health, auth, and Neon connectivity pass |
| PostgreSQL | Neon project `shopnoltdapp`, production branch | Use Neon as cloud database | Backup restore and app read/write checks pass |
| Agent Service | PC-1 Kubernetes deployment | Deploy as a separate cloud service only after dependency review | Keycloak, LiteLLM, MCP, and browser session tests pass |
| Agent Browser | PC-1 Kubernetes Browserless service, cluster-internal endpoint | Provide a cloud-reachable, authenticated browser endpoint | Browser launch, navigation, session isolation, and WebSocket tests pass |
| AI Platform / LiteLLM | PC-1 Kubernetes internal services | Identify cloud-hosted equivalents or supported external endpoints | Model listing and authenticated inference pass |
| GitOps / cluster workloads | PC-1 K3s/ArgoCD | Retain during migration; do not trigger broad sync as part of this phase | All replacement workloads proven healthy |

## Safety rules

1. Do not power off, disconnect, resize, unregister, or delete PC-1, WSL, K3s, Kubernetes volumes, databases, secrets, or backups during migration.
2. Do not change production DNS or public routing until the replacement endpoint passes its acceptance tests.
3. Do not point the Agent Service at a Browserless endpoint that is not reachable from its cloud runtime.
4. Do not expose Browserless or internal AI services publicly without authentication, network restrictions, and session isolation.
5. Do not run the repository's broad self-hosted K3s GitOps workflow as a migration shortcut; it can reconcile unrelated production resources.
6. Keep the migration within already-configured free tiers. Do not enable paid plans or paid resources without explicit approval.
7. Preserve Keycloak issuer/client settings, RBAC, user data, and existing payment behavior.

## Execution sequence

### Phase 1 — Establish a safe cloud baseline
- Verify the Render static site and API service configuration and latest live deployments.
- Verify the API's required environment-variable names without exposing secret values.
- Verify the Neon production branch is ready and test connectivity from the Render API using a non-destructive health/read-only check.
- Verify Cloudflare Pages/DNS configuration and identify the actual production origin before changing any routing.
- Record current live-domain health checks as the rollback baseline.

### Phase 2 — Move the Agent Browser dependency
- Inventory the Agent Service's exact browser protocol, WebSocket path, authentication expectations, and session lifecycle.
- Choose a cloud runtime compatible with the current browser workload and free-tier limits; do not assume a static site or Neon can run Chromium.
- Deploy a private/authenticated browser endpoint and validate it from the cloud Agent Service.
- Test two-user isolation, browser session cleanup, navigation, downloads policy, and reconnect behavior.

### Phase 3 — Move Agent Service and AI dependencies
- Deploy Agent Service with cloud-reachable Keycloak, browser, LiteLLM, AI Platform, and MCP endpoints.
- Validate health, model catalog, inference, task execution, and RBAC.
- Keep the PC-1 deployment available for rollback.

### Phase 4 — Controlled cutover
- Run live-domain smoke tests for public pages, login/logout and user switching, API reads/writes, Agent Browser, and AI tasks.
- Change routing only after all gates pass.
- Monitor the new cloud path and retain PC-1 rollback until an agreed stability window passes.

### Phase 5 — Decommission PC-1 dependency
- Only after cloud parity, backup/restore validation, and rollback readiness are proven, prepare a separate decommission plan.
- No decommission action is authorized by this document.

## Acceptance checklist

- [ ] `https://shopnoltd.dpdns.org` serves the intended production build.
- [ ] Render API health endpoint is healthy.
- [ ] Render API can read and write the intended Neon production database.
- [ ] Keycloak login, logout, and user A-to-user B isolation pass.
- [ ] Agent Service reaches its browser endpoint from the cloud runtime.
- [ ] Agent Browser WebSocket and browser launch tests pass.
- [ ] Browser sessions are isolated between users and cleaned up.
- [ ] LiteLLM model listing and authenticated inference pass.
- [ ] Existing RBAC and payment safeguards remain intact.
- [ ] Rollback to the unchanged PC-1 deployment is documented and tested.

## Known blockers requiring verification

- The existing Agent Service configuration references Kubernetes-only DNS names for Browserless, LiteLLM, and AI Platform. Those names will not resolve from Render.
- Browserless/Chromium hosting and WebSocket connectivity must be proven on the selected cloud runtime; a Render static site cannot host this workload.
- Neon being ready does not by itself prove the Render API is configured to use it.
- Cloudflare Pages and DNS routing must be inspected before any DNS or origin change.
- Free-tier availability, sleep behavior, resource limits, and outbound connectivity must be checked against the actual account configuration before promising always-on service.

**Status:** Phase 1 migration tracking has been opened. No production routing, secrets, database schema, or PC-1 resources are changed by this document.
