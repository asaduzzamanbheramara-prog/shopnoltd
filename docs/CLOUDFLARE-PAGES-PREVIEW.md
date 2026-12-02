# Cloudflare Pages preview (safe, non-production)

This change prepares a static React web portal preview on Cloudflare Pages. It does not migrate the Shopnoltd API, PostgreSQL, Redis, Keycloak, object storage, payment ledger, Android emulator, or other stateful services.

## Preview paths

- The repository already has a Cloudflare Pages Git integration for the existing `shopnoltd-web-portal` project. Pull-request preview builds are initiated by that integration; check the Cloudflare bot status on the PR for the preview deployment URL.
- The added GitHub Actions workflow separately builds and prerenders the site on pull requests. A manual `workflow_dispatch` run can deploy the built artifact to an isolated Pages project named `shopnoltd-preview`.
- The isolated manual deployment requires GitHub Actions secrets `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`. Use a scoped API token with Pages deployment permissions, never a Global API Key.

## Guardrails

- No production DNS or Cloudflare routes are changed.
- No Kubernetes replicas, PVCs, databases, production secrets, payment records, or user data are changed.
- The frontend continues to call the existing unified API at `https://api.shopnoltd.dpdns.org`.
- Do not scale down the Kubernetes `web-portal` deployment until a preview URL is live and login, API CORS, uploads, checkout, and required user journeys pass end-to-end checks.

## Required integration checks before login can be called functional

The React app derives its OIDC callback from the browser origin (`/callback`). The API currently allows the Shopnoltd-owned `shopnoltd.dpdns.org` origin family, while the Keycloak client sync contains an explicit allowlist of redirect URIs and web origins. A new `*.pages.dev` origin therefore needs a reviewed, exact allowlist addition to both API CORS configuration and Keycloak client configuration before authenticated workflows can be considered functional. Do not use wildcard CORS or wildcard OIDC origins to bypass this.

After the preview URL is known, add its exact origin and `/callback` URI in a separate reviewed change, reconcile Keycloak, then test sign-in/sign-out and API calls. Test upload, storage, payments, wallet reads, checkout, admin, and deep links. Keep the production domain on its existing origin until all checks pass.

## RAM impact and cutover gate

Cloudflare Pages static assets are served by Cloudflare rather than the PC-1 web-portal pod. This can remove the static frontend serving workload from PC-1 only after the production hostname is deliberately routed to the verified Pages deployment and the in-cluster web-portal replica is safely reduced. This PR intentionally does neither. It does not move the Android emulator or database-backed backend off PC-1.

Cloudflare Workers Free currently has a 100,000 requests/day limit and 10 ms CPU time per request; static asset delivery is separately documented as free and unlimited. This workflow uses Pages static hosting, not a Worker API runtime.

## Rollback

Because production DNS and Kubernetes replicas are unchanged, rollback is simply to stop using the preview URL or delete the isolated preview project. No production data migration or restore is required.
