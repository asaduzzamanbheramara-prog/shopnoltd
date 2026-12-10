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
