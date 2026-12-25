# Shopnoltd PC-1 to Cloud Migration — Phase 1

## Objective

Move production workloads off the PC-1 Kubernetes host while preserving the live site, authentication, data, and Shopnoltd's own Agent Browser. The PC-1 host remains available as a rollback target until cloud parity is demonstrated.

## Audited deployment inventory (2026-12-07)

| Component | Verified state | Migration direction | Cutover gate |
|---|---|---|---|
| Public web portal | Render Static Site `shopnoltd-web-portal`, latest deploy `e1b3c019` is live; auto-deploy on commit | Keep on Render; verify custom-domain parity | Live-domain smoke tests pass |
| Platform API | Render Web Service `shopnoltd`, latest deploy `a3b1354a` is live; Free plan; auto-deploy is OFF | Keep on Render; preserve controlled deploys | Health, auth, and Neon connectivity pass |
| API environment | Render reports variable names `DATABASE_URL` and `PORT` only (values not read) | Verify `DATABASE_URL` targets intended Neon production branch | Non-destructive DB connectivity and read/write checks pass |
| PostgreSQL | Neon project `shopnoltdapp`, production branch is ready; compute was idle/suspended by autosuspend at last audit | Use Neon as cloud database | App connectivity, backup restore, and read/write checks pass |
| Agent Service | PC-1 Kubernetes deployment; image is built/published by CI | Deploy as a separate cloud service only after dependency review | Keycloak, LiteLLM, MCP, and browser session tests pass |
| Agent Browser | PC-1 Kubernetes Browserless Chromium service; Agent Service uses CDP over cluster-only WebSocket DNS | Provide a cloud-reachable, authenticated browser endpoint | Browser launch, navigation, session isolation, and WebSocket tests pass |
| AI Platform / LiteLLM | Agent Service references Kubernetes-only internal DNS names | Identify cloud-hosted equivalents or supported external endpoints | Model listing and authenticated inference pass |
| GitOps / cluster workloads | PC-1 K3s/ArgoCD; repository workflow uses a self-hosted Linux runner and can reconcile broad cluster state | Retain during migration; do not trigger broad sync as a shortcut | All replacement workloads proven healthy |

## Verified technical dependencies

The Agent Service deployment currently sets:
- `BROWSER_WS_ENDPOINT=ws://agent-browser.shopno-apps.svc.cluster.local:3000`
- `LITELLM_URL=http://litellm-proxy.shopno-ai.svc.cluster.local:4000/v1`
- `AI_MODEL_CATALOG_URL=http://ai-platform.shopno-platform.svc.cluster.local/api/v1/inference/models`

The Agent Service previously required Playwright `chromium.connect_over_cdp()` and a PC-1-only Browserless endpoint. This branch adds an opt-in `BROWSER_MODE=local` path that launches Chromium inside the Agent Service container, while preserving the existing `cdp` default for production compatibility. It still creates a separate browser context per authenticated user task and closes the context at task completion. The Agent Service image now uses the matching Playwright Python 1.56.0 Noble image so Chromium and its OS dependencies are present. The Browserless deployment is Chromium v2.61.0, requests 384Mi RAM, and has a 1Gi memory limit. A cloud replacement must preserve CDP compatibility and per-user context isolation; merely changing the WebSocket URL is not enough.

The existing root `Dockerfile` builds the Platform API, not Agent Service. Agent Service has its own `agent-service/Dockerfile`; a separate Render service would need that directory as its Docker context and Dockerfile path.

## Database ownership and Neon cutover gate

The repository's database-control-plane inventory identifies independent database layers across payment, billing, exchange, domain, auth, OAuth, tenant-router, gateway, API, mail, meeting, event, audit, worker, AI, mobile, and social/blog service families. The cross-service service matrix assigns different ownership and write boundaries to these domains. This is evidence that a single project/branch name must not be treated as proof that every service shares one database.

The Neon project `shopnoltdapp` and its production branch are identified in the audited deployment inventory, but the Render API's `DATABASE_URL` value was intentionally not read. No source mapping or live connection evidence in this audit establishes that Render API, Agent Service, or all service-specific databases point to that Neon branch. Therefore:
- Treat Neon as a candidate cloud PostgreSQL target, not as a verified universal/canonical database for all services.
- Build a service-to-database ownership map from each service's non-secret configuration key names, migration history, schema owner, and deployment wiring. Never print or copy credential values.
- Verify each service independently using a read-only identity/connectivity check, then document its schema, migration head, backup/restore path, tenant boundaries, and retention requirements.
- Do not merge schemas, repoint multiple `DATABASE_URL` values, run migrations, or copy payment/auth/audit data until owners, compatibility, backup/restore, and rollback are proven.
- Keep payment ledgers, wallets, transactions, webhooks, identity credentials, OAuth tokens, audit/event history, and tenant-routing state behind their service-owned APIs and existing safety boundaries.

Relevant repository contracts: `docs/database-control-plane-inventory.md` and `docs/database-control-plane-service-matrix.md`. These are architecture inventories/contracts, not evidence of live database connectivity or a completed migration.

## Safety rules

1. Do not power off, disconnect, resize, unregister, or delete PC-1, WSL, K3s, Kubernetes volumes, databases, secrets, or backups during migration.
2. Do not change production DNS or public routing until the replacement endpoint passes its acceptance tests.
3. Do not point the Agent Service at a Browserless endpoint that is not reachable from its cloud runtime.
4. Do not expose Browserless or internal AI services publicly without authentication, network restrictions, and session isolation.
5. Do not run the repository's broad self-hosted K3s GitOps workflow as a migration shortcut; it can reconcile unrelated production resources.
6. Keep the migration within already-configured free tiers. Do not enable paid plans or paid resources without explicit approval.
7. Preserve Keycloak issuer/client settings, RBAC, user data, and existing payment behavior.
8. Do not rotate, print, or copy production secret values into Git or logs.

## Execution sequence

### Phase 1 — Establish a safe cloud baseline
- Render service and deployment state has been inspected; API environment variable names were checked without reading secret values.
- Verify the API's `DATABASE_URL` targets the intended Neon production branch and test connectivity from the Render API using a non-destructive health/read-only check.
- Verify Cloudflare Pages/DNS configuration and identify the actual production origin before changing any routing.
- Record current live-domain health checks as the rollback baseline.

### Phase 2 — Move the Agent Browser dependency
- Inventory the Agent Service's exact browser protocol, WebSocket path, authentication expectations, and session lifecycle (CDP and per-user contexts confirmed).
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

## Open blockers

- Agent Service currently points to Kubernetes-only DNS names for Browserless, LiteLLM, and AI Platform. Those names will not resolve from Render.
- The new local-Chromium path must pass image build, Render resource, browser launch, WebSocket, and two-user isolation tests before enabling it. The current Chromium pod has a 1Gi memory limit; Render Free resource limits may be insufficient for bundled Chromium, so this is not yet a verified free-tier deployment.
- Render API's `DATABASE_URL` value was intentionally not read, so Neon connectivity is not yet proven.
- Cloudflare Pages and DNS configuration still need an account-level inspection before any routing change.
- Free-tier availability, sleep behavior, resource limits, and outbound connectivity must be checked against the actual account configuration before promising always-on service.

**Status:** A code path and container image for an opt-in cloud-local Chromium runtime have been added to this draft PR. It is not enabled in production and has not been deployed or runtime-tested. No production routing, environment variables, database schema, service state, or PC-1 resources have been changed.

## Live PC-1 and Render resource snapshot (2026-12-15)

This is a point-in-time, read-only measurement from the identified PC-1 Ubuntu/WSL host and the two already-connected Render accounts. It supersedes the earlier statement that no live PC-1 measurement had yet been collected; it does not imply a migration or resource change.

### PC-1 host and WSL

| Measurement | Observed value |
|---|---:|
| Windows physical RAM | 15.83 GiB |
| Windows free physical RAM | 1.89 GiB |
| Windows `VmmemWSL` working set | 4.49 GiB |
| WSL memory total | 7.8 GiB |
| WSL free / available memory | 135 MiB / 877 MiB |
| WSL swap used | 1.8 GiB of 4.0 GiB |
| WSL memory PSI `some avg10` | 14.25 |
| WSL memory PSI `full avg10` | 12.38 |
| K3s node memory | 7,047 MiB (88%) |
| K3s node CPU | 3,003 millicores (37%) |
| K3s server process RSS | approximately 704 MiB; CPU sample approximately 108% |

The active `.wslconfig` is `memory=8GB`, `processors=8`, `swap=4GB`, with `autoMemoryReclaim=dropCache`. No WSL restart or configuration edit was performed.

### Highest measured pod memory consumers

| Pod | Observed memory |
|---|---:|
| LiteLLM proxy | 817–820 MiB |
| Keycloak | 658–661 MiB |
| Argo CD application controller | 320–381 MiB |
| Browserless Chromium | 233–241 MiB |
| PostgreSQL | 247–253 MiB |

The LiteLLM deployment requests 1 GiB and has a 4 GiB limit; the observed resident use is already about 820 MiB. Keycloak's configured JVM heap ceiling is 384 MiB, while its observed pod memory is about 660 MiB, so lowering the heap without JVM/native-memory and login-load tests is not justified. The Argo CD controller's CPU sample varied materially between observations; do not infer sustained CPU demand from one sample.

During the same observation window, Kubernetes emitted multiple probe timeouts across CoreDNS, Redis, API/audit services, LiteLLM, Agent Service, cert-manager webhook and other workloads. Treat these as observed responsiveness symptoms under pressure, not proof that every affected service is continuously unhealthy.

### Existing Render capacity (read-only)

The connected Render accounts currently expose four relevant Free services and no Render Postgres instance:

| Service | Plan / region | Latest observed memory | Notes |
|---|---|---:|---|
| `shopnoltd` API | Free / Oregon | approximately 46–51 MiB | CPU samples approximately 1–5 millicores; auto-deploy is off; no Render health-check path configured. Existing public `/health` and `/readyz` routes were previously verified, but this inspection did not read environment-variable values. |
| `shopnoltd-web-portal` | Static Site | not applicable | Latest observed deployment is live; static-site metrics are not reported as container CPU/RAM. |
| `shopnoltd-dashboard` | Free / Virginia | approximately 63–77 MiB | CPU samples approximately 1.4–2.3 millicores; `/health` health-check path configured. This is the Agent Service web container, not evidence of a separately registered Chromium worker. |
| `PgHero` | Free / Virginia | no metrics returned | Image service; do not assume it is a general-purpose workload host. |

Render Free services are not an always-on production substitute: they may spin down when idle and have constrained memory, ephemeral filesystems and no persistent disk. The measured API/dashboard headroom does not prove either service can safely host LiteLLM, Keycloak, Chromium, or stateful services. In particular, LiteLLM already uses more memory than a typical Free service can provide, and Chromium's tested runtime requires substantially more than a lightweight API.

### Decision and next safe actions

1. Do not move LiteLLM, Keycloak, Browserless, PostgreSQL, or other stateful/critical workloads onto the existing Free Render services based on these measurements.
2. Keep the public API, static portal and Agent Dashboard where they are; their observed memory is low, but confirm route/auth/health behavior before any service configuration change.
3. Investigate Argo CD reconciliation/watch activity and K3s server CPU before changing controller resources. Use read-only logs/metrics first.
4. Build a dependency-aware offload plan for stateless low-memory services only; require a cloud endpoint, authentication, secrets handling, health checks, and rollback before cutover.
5. Measure actual PVC filesystem usage and validate application-consistent backup/restore before any storage cleanup or volume operation.
6. Keep the current WSL memory cap and swap configuration unchanged until a measured workload reduction is demonstrated.

**No production change was made:** no pod was scaled, stopped, patched or restarted; no Render service, environment variable, health-check setting, plan, deploy, database, DNS, Cloudflare route, PVC/PV or WSL configuration was changed. The snapshot is evidence for planning, not a claim that PC-1 RAM/storage usage has already decreased.

### Control-plane and metrics-server follow-up (2026-12-15)

A second read-only log inspection found a concrete control-plane observability problem during the same pressure window:

- The K3s-managed `metrics-server` is configured with `--metric-resolution=15s`, CPU limit 100m, memory limit 100Mi, and 30m/40Mi requests.
- Its events show repeated liveness/readiness timeouts and HTTP 500 readiness failures. Its logs repeatedly report a 10-second timeout scraping the node kubelet at `https://172.23.143.248:10250/metrics/resource`, followed by `metric-storage-ready: no metrics to serve`.
- The Metrics APIService condition was `Available=True` at the final APIService read, but that does not negate the repeated scrape/probe failures in its recent logs.
- Argo CD application-controller logs show stale `metrics.k8s.io/v1beta1` API discovery errors and an application update timeout. Full `shopnoltd` application reconciliations took approximately 25–52 seconds in several samples; patch/status-persistence phases alone reached approximately 21–38 seconds in some samples. The configured comparison expiry was 2 minutes. These are observed samples, not a proven steady-state rate or sole cause of K3s CPU use.
- This points to kubelet/API responsiveness and repeated metrics API discovery/reconciliation as contributors to the operational symptoms. It does not prove that metrics-server itself is the primary RAM consumer.

**Do not patch the K3s-managed metrics-server, alter its scrape interval, change Argo CD reconciliation settings, or disable metrics collection as an ad-hoc optimization.** First determine the supported K3s addon customization path, compare current manifest ownership, and test a narrowly scoped change with rollback. No such change was made in this audit.


### Live PC-1 follow-up: PV safety, current node state, and restart history (2026-12-15)

A follow-up read-only inspection was completed from the Ubuntu/WSL Desktop Commander session using the existing readable K3s kubeconfig. It did not use cluster write operations or change the host.

| Check | Latest observation | Interpretation |
|---|---|---|
| WSL memory | 7.8 GiB total; approximately 6.8 GiB used; approximately 1.0 GiB available | Memory pressure remains material |
| WSL swap | approximately 1.9 GiB of 4 GiB used | Confirms sustained memory reclaim/swap activity; not a reason to increase swap blindly |
| K3s node | `shopnoltd`, `v1.37.3+k3s1`, Ready | Node is currently schedulable/healthy by Kubernetes conditions |
| Node pressure conditions | MemoryPressure=False, DiskPressure=False, PIDPressure=False | No current kubelet pressure condition at the instant of inspection; this does not negate host/WSL PSI pressure |
| Argo CD application | `shopnoltd` Synced / Healthy | GitOps application health was good at inspection time |
| PV inventory | 49 PVs; all 49 Bound; none unclaimed | No orphan PV cleanup candidate was identified |
| PV reclaim policy | all 49 use `Delete` | PVC deletion can delete backing data; do not delete PVCs as a cleanup shortcut |

PVC requested capacities are not actual filesystem usage. A Bound claim is not evidence that its volume is backed up or safe to move. No PVC filesystem was deleted, resized, detached, or migrated. The current evidence still does not identify a storage-exhaustion problem; prioritize memory pressure and service topology instead.

#### Current top pod memory sample

| Pod | Observed memory |
|---|---:|
| LiteLLM proxy | 817 MiB |
| Keycloak | 658 MiB |
| Argo CD application controller | 298 MiB |
| PostgreSQL | 252 MiB |
| Browserless Chromium | 238 MiB |
| Ingress NGINX | 144 MiB |
| MinIO | 130 MiB |
| Payment Service | 130 MiB |
| Mail server | 122 MiB |

This is a point-in-time sample, not a stable capacity baseline. Do not lower requests/limits from one sample.

#### High restart counter investigation

The `shopno-tools/node-inotify-sysctl` DaemonSet pod was `Running 1/1` with 716 restarts recorded for its long-running `hold` container and 336 for its init container. The last main-container restart was approximately 6h41m before inspection. The last recorded container termination was `Unknown`, exit code 255; there were no current pod events, and the current init logs showed successful writes of the two intended inotify sysctl values. This pattern is consistent with historical container/runtime lifecycle interruptions, but the available pod-level evidence does not establish the root cause. It is not currently CrashLooping and is not a safe blind restart/removal target. Correlate with containerd, kubelet, and WSL lifecycle logs before changing the DaemonSet.

#### Conditional stateless offload candidates — not approved for cutover

Manifest review shows some small services do not mount a PVC, but they still depend on internal services and secrets:

- `messaging-service`: no PVC in its Deployment; requires database and Redis URLs plus its ConfigMap. It cannot move to Render until those dependencies are reachable through a secured supported network path, external Redis/database capacity is validated, and authentication/health/rollback are tested.
- `live-service`: no PVC in its Deployment; requires database, Redis, and Owncast API credentials. Same dependency/network gates apply; streaming/Owncast integration makes a blind move unsafe.
- `agent-service`: no PVC is shown in the inspected Deployment, but it depends on in-cluster LiteLLM, Browserless, AI Platform and Keycloak. It is not independently portable as-is.
- `agent-browser`: Chromium has a 1 GiB memory limit and uses an in-memory shared-memory volume. It is not suitable for the existing Free Render services.

By contrast, report/worker/notification/payment and other services mount PVCs in their Deployments. Their persistent data and service contracts must be mapped and backed up before any relocation.

**Migration decision:** no existing Render Free service is a verified destination for these candidates. Do not create or deploy a new service, expose an internal endpoint, change DNS/Cloudflare routing, or cut traffic over as part of this audit. The next implementation task is a dependency map plus a tested portable deployment package for one low-risk stateless service, with a separate explicit approval before production destination creation/cutover.

**No runtime change was made:** no pod restart/scale/patch, no PVC/PV or database write, no Render service creation/configuration/deploy, no WSL configuration change, and no Cloudflare/DNS/OAuth/payment change.


#### Additional live pressure and restart-correlation evidence (2026-12-15 22:10 +0600)

A later host sample showed WSL memory pressure had increased rather than improved: 7.8 GiB total, 7.0 GiB used, 825 MiB available, 2.0 GiB swap used, PSI `some avg10=31.44` and `full avg10=18.92`. K3s journal entries during this sample reported kubelet housekeeping taking longer than its 1-second target, including one 19.218-second interval. This supports current kubelet scheduling/housekeeping delay under host pressure; it does not identify a single offending pod or prove OOM.

The kernel journal showed WSL ext4 filesystem mounts/recovery around 15:25, while the `node-inotify-sysctl` pod's latest main-container start/restart timestamps were around 15:26. That close timing is consistent with a WSL/K3s/container-runtime lifecycle restart and is a more plausible explanation for its synchronized restart counters than a current application crash loop. It remains a temporal correlation because the available K3s journal query did not return a detailed startup sequence. The kernel log sample contained no OOM-killer or killed-process entries in the queried window; absence in this filtered sample is not proof that no memory reclaim or transient pressure occurred.

**Operational response:** do not restart WSL/K3s to “clear” the counters, because that would interrupt the currently healthy GitOps application and all self-hosted workloads. The next safe diagnostic is a low-frequency, time-bounded collection of kubelet housekeeping, PSI, pod RSS, and container runtime state while the host remains online. Any actual workload stop/offload requires an explicit service-dependency, destination-capacity, and rollback plan.


### Latest host-level follow-up: intermittent WSL service timeout (2026-12-15 23:09–23:11 +0600)

A bounded follow-up was attempted through the already-connected Windows Desktop Commander, invoking the existing Ubuntu distribution as root via `wsl.exe -d Ubuntu -u root`. This avoided interactive sudo and did not alter credentials or privilege configuration.

- One root-level sample reported WSL memory 7.8 GiB total, 6.4 GiB used, 82 MiB free, approximately 1.4 GiB available, and 1.9 GiB of 4 GiB swap used. Memory PSI was still elevated (`some avg10=32.11`, `full avg10=16.67`; five-minute averages 38.15 and 24.64 respectively).
- K3s systemd was active in that sample, and the local `/livez` endpoint returned `ok` once. This establishes intermittent API responsiveness, not sustained API health.
- Privileged `k3s crictl ps -a` returned a container inventory with multiple historical/recent container attempts across workloads. These attempt counts alone do not establish a current restart rate or root cause.
- A subsequent bounded request for node readiness and runtime stats did not complete: the Windows-to-WSL invocation returned `Wsl/Service/WSAETIMEDOUT`. A later poll confirmed the command exited with the same timeout. No node condition, pod health, or current restart-rate conclusion is inferred from that incomplete request.
- A separate Windows sample showed approximately 0.95 GiB free physical RAM and a `vmmemWSL` working set near 5.0 GiB. These are separate point-in-time host samples and should not be combined as if simultaneous.

**Current operational status:** WSL service responsiveness is intermittent and host memory headroom is low. The previous Ready-node / Synced-Argo observation is historical evidence from an earlier inspection window, not a verified current state. Do not dispatch self-hosted audits, repeatedly probe the API, restart WSL/K3s, change `.wslconfig`, terminate processes, or restart/scale workloads while the host bridge is timing out. First restore stable host-side WSL responsiveness without disrupting the running distribution; then use one low-frequency, time-bounded read-only collection to establish node/pod state and correlate kubelet/containerd events. Do not treat a single successful `/livez` response as clearance for remediation.

No runtime remediation was applied in this follow-up: no process or pod was stopped, restarted, scaled or patched; no WSL settings, databases, PVC/PVs, Render services, DNS, Cloudflare routes, OAuth or payment configuration were changed.


### Live PC-1 host and K3s follow-up (2026-12-17 04:50 +0600)

A new read-only observation was collected from the connected Windows PC-1 and its running Ubuntu WSL2 distribution. This is a point-in-time sample and supersedes the older host-level WSL timeout snapshot only for the measurements listed below. No runtime settings or workloads were changed.

#### Windows and WSL storage/RAM

| Measurement | Observed value | Interpretation |
|---|---:|---|
| Windows physical RAM | 15.83 GiB | Host capacity |
| Windows free physical RAM | 0.70 GiB | Critically low host headroom |
| Windows `vmmemWSL` working set | 4.70 GiB | WSL2 VM resident working set |
| Ubuntu WSL memory | 7.8 GiB total; 6.9 GiB used; 77 MiB free; 898 MiB available | WSL remains under material memory pressure |
| Ubuntu WSL swap | 1.9 GiB used of 4.0 GiB | Sustained swap activity |
| WSL memory PSI | `some avg10=48.87`; `full avg10=37.20` | Severe short-window memory stall pressure |
| Windows C: free space | 4.7 GB (232.3 GB used) | Host system volume is nearly full |
| Ubuntu `/` filesystem | 1,007 GB total; 66 GB used; 891 GB available | Guest filesystem reports substantial free capacity; this does not relieve C: host-volume pressure by itself |
| Ubuntu WSL `ext4.vhdx` file length | 129.29 GB | Windows-reported file length, not a verified reclaimable-byte count; do not compact, truncate, move, or unregister it based on this measurement |
| Docker WSL `ext4.vhdx` file length | 0.10 GB | Separate Docker WSL data file |

Windows reports Ubuntu registered at `C:\\Users\\asadu\\AppData\\Local\\wsl\\{30ff65a2-49a5-4463-901a-404db6b6b97c}` and Docker Desktop WSL data at `C:\\Users\\asadu\\AppData\\Local\\Docker\\wsl\\main`. These paths are inventory evidence only; no files were moved or modified. The Ubuntu WSL root filesystem's reported 891 GB free is not evidence that Windows C: has that capacity available.

#### Current process and Kubernetes sample

The largest Linux process RSS values in the sample were:

| Process | RSS |
|---|---:|
| LiteLLM proxy | approximately 762 MiB |
| Keycloak JVM | approximately 691 MiB |
| K3s server | approximately 632 MiB |
| Argo CD application controller | approximately 264 MiB |
| Node.js process | approximately 225 MiB |

The live deployment specs show LiteLLM requests 1 GiB and permits a 4 GiB memory limit; Keycloak requests 256 MiB and has a 1 GiB limit, with a configured JVM heap ceiling of 384 MiB; the Argo CD application controller has no explicit container requests/limits in its Deployment. These are configuration and process-RSS observations, not proof that lowering limits is safe. Do not reduce LiteLLM/Keycloak limits or alter Argo CD resources without load, native-memory, authentication, model-inference, reconciliation, and rollback tests.

K3s reports node `shopnoltd` Ready on `v1.37.3+k3s1`. The read-only pod inventory showed 60+ listed workloads; all listed application pods were Ready except `kube-system/metrics-server`, which was Running but 0/1 Ready. `kubectl top pods -A` returned `Metrics API not available`, so live Kubernetes pod metrics are currently unavailable. The K3s embedded containerd process was present and running even though the separate host `containerd.service` unit reports inactive; do not interpret that systemd unit status as proof that the K3s runtime is stopped. The `cloudflared` Kubernetes pod was Ready even though a separate host systemd unit reports inactive.

The memory PSI, swap use, low Windows free RAM, and 4.7 GB C: free space together confirm a live resource constraint. The high RSS processes are investigation priorities, not authorization to stop them. No pod, service, process, WSL distribution, container, database, PVC/PV, or host setting was changed.

#### Storage and migration decision

- GitHub remains the source/config/manifests/schema/CI/CD/metadata and encrypted-backup history location, subject to repository-size and per-file limits. It is not a live block-storage replacement for Ubuntu's `ext4.vhdx`, Kubernetes runtime files, databases, or container layers.
- Do not upload the WSL VHDX, container images, or live database files to a Git repository; this would be unsafe, oversized, and operationally unusable. Keep encrypted, integrity-checked backup artifacts separate from source history and prove restore before retention changes.
- Keep the existing Render static portal/API and Neon candidate roles as documented; do not repoint databases or routes until each service's database owner, schema head, connectivity, backup/restore, tenant boundary, and rollback are proven.
- Do not compact/move the WSL VHDX, change `.wslconfig`, restart WSL/K3s, prune container images, delete volumes, scale workloads, or patch resource limits as an emergency cleanup step. Those operations can disrupt the live Shopnoltd stack and have not been backed by a verified restore/cutover plan.
- Immediate implementation priority is to prepare a dependency-aware offload package for one stateless, low-memory service and run its tests in CI without deploying it. In parallel, restore Metrics API observability and collect PVC filesystem usage with read-only, bounded commands; no PVC capacity metadata should be treated as actual used bytes.

**Result:** this follow-up establishes that current PC-1 RAM and Windows C: headroom are materially constrained, while the Ubuntu guest filesystem still reports free capacity. It does not establish a safe VHDX compaction target, a safe workload to stop, or a cloud destination ready for cutover. No production change or migration was performed.


### Live PC-1 host and K3s follow-up (2026-12-17 04:50 +0600)

A new read-only observation was collected from the connected Windows PC-1 and its running Ubuntu WSL2 distribution. This is a point-in-time sample and supersedes the older host-level WSL timeout snapshot only for the measurements listed below. No runtime settings or workloads were changed.

#### Windows and WSL storage/RAM

| Measurement | Observed value | Interpretation |
|---|---:|---|
| Windows physical RAM | 15.83 GiB | Host capacity |
| Windows free physical RAM | 0.70 GiB | Critically low host headroom |
| Windows `vmmemWSL` working set | 4.70 GiB | WSL2 VM resident working set |
| Ubuntu WSL memory | 7.8 GiB total; 6.9 GiB used; 77 MiB free; 898 MiB available | WSL remains under material memory pressure |
| Ubuntu WSL swap | 1.9 GiB used of 4.0 GiB | Sustained swap activity |
| WSL memory PSI | `some avg10=48.87`; `full avg10=37.20` | Severe short-window memory stall pressure |
| Windows C: free space | 4.7 GB (232.3 GB used) | Host system volume is nearly full |
| Ubuntu `/` filesystem | 1,007 GB total; 66 GB used; 891 GB available | Guest filesystem reports substantial free capacity; this does not relieve C: host-volume pressure by itself |
| Ubuntu WSL `ext4.vhdx` file length | 129.29 GB | Windows-reported file length, not a verified reclaimable-byte count; do not compact, truncate, move, or unregister it based on this measurement |
| Docker WSL `ext4.vhdx` file length | 0.10 GB | Separate Docker WSL data file |

Windows reports Ubuntu registered at `C:\\Users\\asadu\\AppData\\Local\\wsl\\{30ff65a2-49a5-4463-901a-404db6b6b97c}` and Docker Desktop WSL data at `C:\\Users\\asadu\\AppData\\Local\\Docker\\wsl\\main`. These paths are inventory evidence only; no files were moved or modified. The Ubuntu WSL root filesystem's reported 891 GB free is not evidence that Windows C: has that capacity available.

#### Current process and Kubernetes sample

The largest Linux process RSS values in the sample were:

| Process | RSS |
|---|---:|
| LiteLLM proxy | approximately 762 MiB |
| Keycloak JVM | approximately 691 MiB |
| K3s server | approximately 632 MiB |
| Argo CD application controller | approximately 264 MiB |
| Node.js process | approximately 225 MiB |

The live deployment specs show LiteLLM requests 1 GiB and permits a 4 GiB memory limit; Keycloak requests 256 MiB and has a 1 GiB limit, with a configured JVM heap ceiling of 384 MiB; the Argo CD application controller has no explicit container requests/limits in its Deployment. These are configuration and process-RSS observations, not proof that lowering limits is safe. Do not reduce LiteLLM/Keycloak limits or alter Argo CD resources without load, native-memory, authentication, model-inference, reconciliation, and rollback tests.

K3s reports node `shopnoltd` Ready on `v1.37.3+k3s1`. The read-only pod inventory showed 60+ listed workloads; all listed application pods were Ready except `kube-system/metrics-server`, which was Running but 0/1 Ready. `kubectl top pods -A` returned `Metrics API not available`, so live Kubernetes pod metrics are currently unavailable. The K3s embedded containerd process was present and running even though the separate host `containerd.service` unit reports inactive; do not interpret that systemd unit status as proof that the K3s runtime is stopped. The `cloudflared` Kubernetes pod was Ready even though a separate host systemd unit reports inactive.

The memory PSI, swap use, low Windows free RAM, and 4.7 GB C: free space together confirm a live resource constraint. The high RSS processes are investigation priorities, not authorization to stop them. No pod, service, process, WSL distribution, container, database, PVC/PV, or host setting was changed.

#### Storage and migration decision

- GitHub remains the source/config/manifests/schema/CI/CD/metadata and encrypted-backup history location, subject to repository-size and per-file limits. It is not a live block-storage replacement for Ubuntu's `ext4.vhdx`, Kubernetes runtime files, databases, or container layers.
- Do not upload the WSL VHDX, container images, or live database files to a Git repository; this would be unsafe, oversized, and operationally unusable. Keep encrypted, integrity-checked backup artifacts separate from source history and prove restore before retention changes.
- Keep the existing Render static portal/API and Neon candidate roles as documented; do not repoint databases or routes until each service's database owner, schema head, connectivity, backup/restore, tenant boundary, and rollback are proven.
- Do not compact/move the WSL VHDX, change `.wslconfig`, restart WSL/K3s, prune container images, delete volumes, scale workloads, or patch resource limits as an emergency cleanup step. Those operations can disrupt the live Shopnoltd stack and have not been backed by a verified restore/cutover plan.
- Immediate implementation priority is to prepare a dependency-aware offload package for one stateless, low-memory service and run its tests in CI without deploying it. In parallel, restore Metrics API observability and collect PVC filesystem usage with read-only, bounded commands; no PVC capacity metadata should be treated as actual used bytes.

**Result:** this follow-up establishes that current PC-1 RAM and Windows C: headroom are materially constrained, while the Ubuntu guest filesystem still reports free capacity. It does not establish a safe VHDX compaction target, a safe workload to stop, or a cloud destination ready for cutover. No production change or migration was performed.
