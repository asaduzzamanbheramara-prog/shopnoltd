# PC-1 Resource Offload Audit (2026-12-10)

## Status

Read-only architecture audit. This document does not change deployments, production data, secrets, persistent volumes, DNS, or PC-1/WSL state.

## Findings

### Agent Browser and API

- The Agent Browser Kubernetes workload is still represented in the repository's Kubernetes deployment configuration; its WebSocket service is cluster-internal.
- The Agent Browser configuration PR (#951) changes country/locale/currency/GPS defaults and per-browser settings only. It does not migrate the browser runtime away from PC-1.
- Render's Agent Dashboard Free service is a separate web service. A running dashboard/API is not proof that a Chromium worker is registered or that browser sessions execute remotely.
- The browser deployment currently uses a single replica/concurrency setting. Do not increase concurrency on the existing PC-1 node.

### Kubernetes resource declarations

The following are declared requests/limits in repository manifests, not measured live usage:

| Workload | Memory request | Memory limit |
| --- | ---: | ---: |
| Agent Browser | 384 MiB | 1 GiB |
| Agent Service | 128 MiB | 512 MiB |
| PostgreSQL | 256 MiB | 1 GiB |
| AI Platform | 128 MiB | 512 MiB |
| MinIO | 128 MiB | 512 MiB |
| Redis | 64 MiB | 512 MiB |
| Remote Device Gateway | 64 MiB | 256 MiB |

### Persistent-volume declarations

These are PVC requested capacities from repository manifests, not current used bytes or proof that all volumes are bound:

| Claim | Requested capacity |
| --- | ---: |
| Code Server | 50 GiB |
| Ollama models | 20 GiB |
| PostgreSQL | 10 GiB |
| Redis | 10 GiB |
| MinIO | 10 GiB |
| MongoDB | 10 GiB |

Code Server and Ollama deployments are declared with zero replicas in the inspected manifests. Their PVCs must not be deleted based only on replica count: data may be retained for later use or referenced elsewhere.

## Cloud target suitability

- **Cloudflare Pages/Workers:** suitable for static frontend delivery, routing, lightweight stateless endpoints, and edge caching; not a Chromium host or a replacement for PostgreSQL.
- **Neon:** suitable for managed PostgreSQL workloads after identifying the canonical database, checking schema/data parity, validating all connection consumers, and taking a restorable backup. The inspected production branch currently contains both `shopnoltd_db` and `neondb`, with overlapping application tables and Neon Auth objects; do not merge, drop, or select one without an application-level ownership map.
- **Render Free:** can host light API/control-plane workloads within its current resource and sleep/ephemeral-filesystem constraints. Do not assume its Free instance is adequate for Chromium or persistent file storage. Confirm actual memory, disk, worker registration, and uptime behavior before moving any workload.
- **GitHub:** source control, manifests, and CI only; not live transactional or session storage.

## Safe migration sequence

1. Obtain a read-only live inventory of PC-1 Kubernetes pods, node allocatable/used memory, PVC/PV binding and actual filesystem usage, without restarting WSL or printing secrets.
2. Map each pod to ingress route, DNS/tunnel route, database, object store, auth, and downstream service dependencies.
3. Confirm cloud target free-tier capacity and whether it can run the required workload continuously. No paid resources, billing, or proxy services without explicit approval.
4. For database moves, establish the canonical database and table ownership, take a restorable backup, compare schema and row counts without exposing payment or personal records, and rehearse rollback.
5. Move one stateless service at a time behind a reversible route; verify health, auth, WebSocket behavior, logs, and resource usage before changing traffic.
6. Move browser execution only after a cloud worker heartbeat and end-to-end browser session test prove that execution no longer depends on the PC-1 cluster.
7. Retire a local workload only after its cloud replacement passes validation and rollback window; never delete PVCs as part of the first migration step.

## Explicitly not done

- No live PC-1/WSL commands, restarts, or cluster changes.
- No production deployment, DNS change, secret/environment-variable read or edit.
- No Neon schema/data mutation, backup deletion, database selection, or migration.
- No PVC deletion or storage cleanup.
- No paid cloud, paid proxy, or USA rotating-IP provider configured.
- No claim that PC-1 RAM or disk usage has already decreased.

## Exit criteria

The migration is complete only when the replacement worker/database/storage is proven healthy in the cloud, user-facing routes and auth work, data parity and rollback are verified, and the corresponding local workload is safely retired. Record before/after PC-1 RAM and disk measurements to quantify actual relief.


## Verified runtime dependency chain (repository source audit)

The following additional dependencies were confirmed from the current default-branch Kubernetes manifests and the existing cloud-migration Phase 1 document. These are source declarations, not live-cluster observations:

- **Agent Browser:** one Browserless Chromium replica; memory request 384 MiB and limit 1 GiB. Its `/dev/shm` is a memory-backed emptyDir with a declared 256 MiB size limit, so its memory pressure is not represented by the container memory limit alone. Its temporary `/tmp` volume has a 512 MiB size limit.
- **Agent Service:** one replica because UI sockets and run locks are in-memory. It connects to Browserless at the cluster-only `agent-browser.shopno-apps.svc.cluster.local:3000`, LiteLLM at `litellm-proxy.shopno-ai.svc.cluster.local:4000/v1`, and AI model catalog at `ai-platform.shopno-platform.svc.cluster.local`. It also depends on Keycloak and an MCP public resource URL. Its workspace is an ephemeral volume with a 1 GiB size limit.
- **Cloudflare Tunnel:** the repository config sends the public API, auth and many application hostnames through the local ingress at `127.0.0.1:30849`. The main web portal has a Render static-site origin, but selected dynamic paths still route to local ingress. Moving only the dashboard or static site therefore does not remove the PC-1 tunnel/ingress dependency.
- **Cloudflare Tunnel resources:** the declared request is 32 MiB and limit 128 MiB. Although small, it is a critical network dependency for the hostnames routed through it; do not scale it down or remove it as a RAM optimization without a replacement route and rollback.
- **Agent Browser / Agent Service cutover:** a cloud browser endpoint alone is insufficient. The cloud Agent Service must resolve and authenticate to browser, model catalog, LiteLLM, Keycloak and MCP endpoints; CDP compatibility, WebSocket connectivity, per-user context isolation, and session cleanup must pass before route changes.

### Migration order refinement

1. Inventory and prove cloud equivalents for LiteLLM, AI model catalog, Keycloak and MCP before moving Agent Service.
2. Prove a private cloud Browserless/CDP endpoint and cloud-to-browser WebSocket connectivity; do not expose unauthenticated Chromium publicly.
3. Validate two simultaneous users, separate browser contexts, cleanup, reconnects, and browser memory under the actual free-tier limit.
4. Move Agent Service only after every dependency is cloud-reachable and its in-memory single-replica behavior is preserved.
5. Migrate Cloudflare hostname/path routing in small reversible groups only after the replacement origin passes health, auth, API, and WebSocket tests.
6. Retain the PC-1 tunnel, ingress and workloads as rollback until traffic parity and stability are proven.

No live routing, service, replica, secret, DNS or deployment change was made during this source audit.


## Existing live-audit workflow availability and execution boundary

A source review found existing read-only GitHub Actions workflows:

- `.github/workflows/read-only-k3s-inventory.yml` is manually dispatched and runs on `[self-hosted, linux]`. It collects node and workload state, PVC metadata/status, and (when metrics-server is available) node/pod metrics. It also runs a read-only PostgreSQL database-size query and uploads a short-retention inventory artifact. It does not measure PVC filesystem bytes used.
- `.github/workflows/production-cluster-readonly-audit.yml` also runs on `[self-hosted, linux]`; it collects node/pod metrics, allocated requests/limits, PVC metadata/capacity, and selected service readiness metadata. It does not collect PVC filesystem bytes used.
- `.github/workflows/pc1-readonly-resource-audit.yml` runs on `[self-hosted, linux]` and includes WSL memory/process snapshots, local ingress probes, Kubernetes pod/node metrics, and PVC status/capacity metadata.

The repository's runner documentation identifies this self-hosted runner as the bridge to the private PC-1 K3s cluster. These workflows are therefore not GitHub-hosted cloud measurements: dispatching them would execute commands on the local runner/PC-1 environment. Given the previously reported WSL hangs and low available host memory, none was dispatched in this task. No PC/WSL command was run.

**Measurement gap:** PVC metadata/capacity is not actual volume usage. A future dedicated read-only storage audit should report filesystem used/available bytes from the mounted volume or storage backend without reading application file contents, printing secrets, or altering mounts. It should be separately reviewed and run only when PC-1/WSL is stable and the user explicitly approves that local read-only execution.


## Free-tier cloud runtime suitability (official provider limits checked 2026-12-10)

The following current official limits rule out treating the free services as a continuously available production Chromium replacement:

- **Render Free web services:** spin down after 15 minutes without inbound traffic; spin-up takes about one minute; local filesystem changes are lost on spin-down/restart/redeploy; no persistent disks, no scaling beyond one instance, and no background-worker service on the Free compute plan. Render explicitly says Free instances should not be used for production applications. Source: https://render.com/docs/free
- **Cloudflare Browser Run / Browser Sessions on Workers Free:** 10 browser minutes per day, up to 3 concurrent browser sessions, one new browser instance every 20 seconds, and a 60-second browser timeout. Source: https://developers.cloudflare.com/browser-run/limits/ and https://developers.cloudflare.com/browser-run/pricing/
- **Cloudflare Workers Free:** 100,000 requests/day, 10 ms CPU per invocation and 128 MB memory. This is appropriate for lightweight stateless request handling, not for hosting a full Chromium process. Source: https://developers.cloudflare.com/workers/platform/limits/

**Decision:** Cloudflare Workers/Pages remain suitable for static assets, lightweight API adapters and routing logic. Cloudflare Browser Run Free may be used for tightly bounded short browser tasks or a proof-of-concept, but its daily minutes and timeout are not a drop-in replacement for the persistent Shopnoltd Agent Browser service. Render Free is also not suitable as a production persistent browser worker. Do not deploy a continuous browser worker to either free tier or change production routes on this evidence alone.

A viable fully free long-term, continuously available cloud Chromium host has not been verified in the current approved provider set. Until one is proven, retain the existing runtime and optimize only after live resource measurement; do not claim a free cloud migration is available.


### Critical storage safety evidence from disaster-recovery documentation

- A read-only live inventory dated 2026-11-25 recorded 49 PVCs, all Bound, across PostgreSQL, MongoDB, Redis, MinIO, Keycloak, Gitea, mail, code-server, monitoring and application data. This is a dated historical inventory, not a current live measurement.
- The matching PVs reported reclaim policy `Delete`. Never delete/recreate a PVC or PV as a cleanup or capacity experiment; doing so can destroy its backing data.
- The `local-path` and `standard` StorageClasses were documented with `allowVolumeExpansion=false`. Do not attempt a PVC size increase without a separately designed and tested storage migration procedure.
- The verified backup workflow does not include PVC/PV file data or volume snapshots. A Bound claim is not evidence that its contents are backed up or restorable.
- The selected PVC capacity examples above are not a complete inventory of the 49 claims and must not be summed or treated as current actual usage.

**Storage decision:** no PVC deletion, resize, reclaim-policy change, or storage-class mutation is permitted as part of this offload audit. First obtain a safe current read-only filesystem-usage inventory and a tested application-consistent backup/restore plan for each stateful workload.


### Agent Browser configuration PR #951 review (source and CI only)

The latest reviewed PR #951 revision passed its eight observed workflow runs: browser configuration unit tests, Kubernetes validation, CI, security scan, secret guard, auth/session tests, cross-platform app builds, and image build. Image promotion and desktop release publishing were skipped, so these checks do not mean a production image was promoted or deployed.

The patch stores browser configuration in browser localStorage, namespaced by the signed-in JWT subject. This preserves settings within that browser profile, but is not server-side persistence and does not synchronize settings across devices or browsers. The browser UI restores the saved config to the Agent Service over its WebSocket connection; cross-device consistency would require an authenticated server-side profile/config store and explicit ownership/authorization tests.

The IP route remains direct unless a separately configured route is selected; the patch does not provide a USA rotating-IP provider or prove USA network egress. Country, timezone, locale, currency and browser GPS simulation are independent browser settings; they do not change the actual public IP or physical device location. The device selector intentionally shows no verified cloud worker as registered. Do not represent the feature as cloud browser migration or rotating-USA-IP capability.

No production deploy or image promotion was observed in the PR #951 checks. Keep it Draft until the desired persistence scope, real egress capability, and target worker registration are separately resolved and tested.


## Follow-up source audit: backup and cloud-routing workflow boundaries

A second source-only review of the current `main` branch clarified which existing workflows are safe cloud-side checks and which ones touch PC-1 or mutate routing:

- `.github/workflows/postgres-backup.yml` runs on `[self-hosted, linux]`. It exports PostgreSQL databases and global roles, encrypts the dumps, creates SHA-256 and keyed HMAC sidecars, verifies decryption/archive contents, and publishes encrypted artifacts to a separate private GitHub repository. This is database backup coverage, not a PVC/PV filesystem backup or volume snapshot. Dispatching it would execute on the PC-1 self-hosted runner; it was not dispatched.
- `.github/workflows/cloudflare-tunnel-readonly-audit.yml` runs on `ubuntu-latest` and is read-only by its checked steps: DNS targets, tunnel metadata/connections/configuration, and Pages domain bindings. It is a candidate for a cloud-hosted read-only check when its required Cloudflare credentials are available. It was not dispatched in this review.
- `.github/workflows/route-agent-browser-to-render.yml` is **not** a health-only workflow. Its dispatch path can attach a Render custom domain and create/update the `agent.shopnoltd.dpdns.org` DNS record to point at the existing Render Agent Dashboard service. This does not prove a Chromium worker is registered, nor does it migrate browser execution. Do not dispatch it as a browser migration or health check; any route change requires a separate approved cutover plan and verified worker endpoint.
- `ops/backup/publish_github_backup.py` deliberately requires a separate private destination repository, publishes encrypted backup artifacts, and uses a normal fast-forward push rather than rewriting backup history. Keep the encryption key outside the repository and never print it in workflow logs.

**Operational decision:** use GitHub-hosted read-only audits for Cloudflare metadata where available; keep self-hosted PC-1 workflows idle until PC-1/WSL stability and explicit local read-only approval; do not run DNS/Render routing workflows as a proxy for worker registration. No workflow was dispatched and no backup, DNS, Render domain, or production state was changed during this follow-up.
