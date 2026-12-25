

## Owner-approved constraint: free-tier only (2026-12-26)

The platform owner has explicitly rejected paid Render plans and requested a free-first architecture. This section supersedes any earlier wording that could be read as approval to provision paid compute.

### Approved target layout

| Workload | Free-first target | What it can safely do | What it cannot replace |
|---|---|---|---|
| Main web portal | Existing Cloudflare Pages project `shopnoltd-web-portal` and its GitHub Actions workflow | Static SPA/assets, prerendered public routes, edge middleware/short API handlers | PostgreSQL, persistent Linux services, browser/Chromium sessions |
| Small stateless APIs | Cloudflare Workers / Pages Functions | Bounded request/response logic, routing, validation, caching, public read adapters | Long-running tasks, arbitrary Docker images, persistent processes |
| Small new serverless datasets | Cloudflare D1, only after schema design and export/restore tests | New bounded relational data suited to SQLite semantics | Drop-in PostgreSQL compatibility or a blind migration of existing Shopnoltd tables |
| Cache and ephemeral coordination | Workers KV / Cache API | Non-authoritative cache, rate-limit hints, public configuration | Durable queues, locks, transactional state, or secrets storage |
| User uploads and generated files | R2 only within the then-current free allowance and object-size/operation limits | Object storage with explicit lifecycle and backup policy | A free persistent POSIX filesystem or unlimited storage |
| Existing relational application data | Existing Neon free allowance, with usage monitoring | Existing PostgreSQL workloads while within account limits | Unlimited database compute/storage or automatic schema compatibility |
| Source/build/test | GitHub repository + GitHub-hosted Actions | Version control, CI, static build, bounded scheduled/manual jobs | An always-on application host or a guaranteed persistent self-hosted runner |
| Existing Render services | Keep current Free services as-is where useful; do not add paid plans | Low-traffic test/preview workloads subject to free-tier sleep/limits | Always-on production compute; Free web services can spin down |

### Existing deployment path

- `.github/workflows/cloudflare-pages-deploy.yml` already builds `platform/web-portal` on GitHub-hosted Ubuntu and deploys the `shopnoltd-web-portal` Pages project from `main`.
- It requires a repository Actions secret named `CLOUDFLARE_PAGES_API_TOKEN` or `CLOUDFLARE_API_TOKEN`. The workflow's existence does not prove the secret is present, the Pages project exists, or the latest deployment succeeded.
- Keep the current Render Static Site and existing production origin as rollback until Pages build, routes, auth callbacks, API paths, security headers, and browser tests pass.
- The existing content-site Pages adapter is a separate preview candidate. It still proxies to an API hostname whose current backend path reaches PC-1/K3s; it is not proof of complete backend offload.

### Workload placement rules

1. First move static frontend delivery to Pages through the existing workflow; verify the actual Pages deployment and domain before any DNS/custom-domain cutover.
2. Extract only stateless, bounded API handlers into Workers. Each route must have explicit request limits, timeout behavior, auth/CORS policy, tenant isolation, observability, and tests. Keep database credentials in server-side bindings/secrets, never browser bundles.
3. Keep existing PostgreSQL data on Neon for now. Create service-specific schemas/databases only after checking free compute/storage/connection limits and migration/restore procedures. Do not run `create_all` or migrations against shared production databases as a shortcut.
4. Use D1 only for newly designed services or after a separately reviewed migration with data parity and rollback. Do not copy existing PostgreSQL data into D1 just to label the workload “Cloudflare hosted”.
5. Use KV only for cache/configuration that can be rebuilt. Do not store payment state, sessions, durable jobs, or authoritative user data in KV.
6. Use R2 only after confirming the account's current free allowance, bucket policy, access controls, CORS, lifecycle, and backup/restore behavior. Do not assume R2 is unlimited or automatically free.
7. Keep browser automation, Chromium, long-running agents, WebSockets that require persistent processes, schedulers, and queue consumers on a runtime that actually supports them. Workers/Pages are not a substitute for a persistent browser host. Do not claim these workloads have moved until a working, free, independently reachable runtime has been proven.
8. Never automatically enable paid overages, paid Render instances, paid Redis, paid Neon compute, or paid Cloudflare plans. If a free quota is exhausted, degrade gracefully, queue/retry bounded work, or ask the owner before any paid upgrade.

### Required verification before production changes

- Run the existing Pages workflow and confirm its GitHub Actions result and the resulting Pages deployment URL.
- Verify the Pages project name, build output, SPA fallback/prerendered paths, custom-domain state, security headers, auth callback allowlists, and API connectivity.
- Smoke-test public and authenticated routes separately; confirm no secret is embedded in built JavaScript.
- For every Worker API, test anonymous/authorized access, cross-tenant isolation, method restrictions, malformed payloads, rate limits, timeouts, upstream failure, and free-quota behavior.
- For every data move, verify row counts, schema, indexes, least-privilege credentials, backup restore, and rollback before routing live traffic.
- Record live PC-1 RAM/CPU/disk and request-path measurements before and after each move. A Pages deployment alone does not prove PC-1 resource relief.
- Keep all current live services, databases, backups, DNS, tunnel routes, and production traffic unchanged until the replacement passes these checks.

**Current execution status:** Free-only target approved. The existing GitHub Pages workflow and repository configuration have been inspected. No Cloudflare account/deployment API is available in this ChatGPT session, and no deployment result or Pages custom-domain state has been verified here. No service, secret, database, DNS record, tunnel route, or production workload was changed.