# Cloudflare Pages preview (safe, non-production)

This preview moves the **static React web portal build** to Cloudflare Pages. It does not migrate the Shopnoltd API, PostgreSQL, Redis, Keycloak, object storage, payment ledger, Android emulator, or other stateful services.

## Guardrails

- The workflow is manual-only (`workflow_dispatch`); it does not deploy on every push.
- It deploys to the isolated Pages project `shopnoltd-preview` and branch `shopnoltd-cloudflare-preview`.
- It does not change DNS, Cloudflare routes, Kubernetes replicas, production secrets, database contents, or payment data.
- The frontend continues to call the existing unified API at `https://api.shopnoltd.dpdns.org`.
- Do not scale down the Kubernetes `web-portal` deployment until the Pages preview, login, API CORS, uploads, checkout, and all required user journeys have passed end-to-end checks.

## One-time Cloudflare setup

1. In the Cloudflare dashboard, create a **Pages** project named `shopnoltd-preview`. Do not attach the production domain.
2. Create a Cloudflare API token with only the account-level permissions required to deploy Pages projects (Cloudflare Pages: Edit; account read if the token UI requires it). Do not use a Global API Key.
3. In the GitHub repository settings, add Actions secrets:
   - `CLOUDFLARE_API_TOKEN`
   - `CLOUDFLARE_ACCOUNT_ID`
4. Run **Actions → Cloudflare Pages preview → Run workflow** on this branch.

## Required integration checks before login can be called functional

The React app derives its OIDC callback from the browser origin (`/callback`). The API currently allows the Shopnoltd-owned `shopnoltd.dpdns.org` origin family, while the Keycloak client sync contains an explicit allowlist of redirect URIs and web origins. A new `*.pages.dev` origin therefore needs a reviewed, exact allowlist addition to both API CORS configuration and Keycloak client configuration before authenticated workflows can be considered functional. Do not use wildcard CORS or wildcard OIDC origins to bypass this.

After the preview URL is known, add its exact origin and `/callback` URI in a separate reviewed change, reconcile Keycloak, then test sign-in/sign-out and API calls. Test upload, storage, payments, wallet reads, checkout, admin, and deep links. Keep the production domain on its existing origin until all checks pass.

## RAM impact and cutover gate

Cloudflare Pages static assets are served by Cloudflare rather than the PC-1 Nginx web-portal pod. This can remove the static frontend serving workload from PC-1 **only after** the production hostname is deliberately routed to the verified Pages deployment and the in-cluster web-portal replica is safely reduced. This PR intentionally does neither. It does not move the Android emulator or database-backed backend off PC-1.

Cloudflare Workers Free currently has a 100,000 requests/day limit and 10 ms CPU time per request; static asset delivery is separately documented as free and unlimited. This workflow uses Pages static hosting, not a Worker API runtime.

## Rollback

Because production DNS and Kubernetes replicas are unchanged, rollback is simply to stop using the preview URL or delete the isolated preview project. No production data migration or restore is required.
