# Cloudflare Pages preview (safe, non-production)

This change prepares a static React web portal preview on Cloudflare Pages. It does not migrate the Shopnoltd API, PostgreSQL, Redis, Keycloak, object storage, payment ledger, Android emulator, or other stateful services.

## Preview paths

- The repository already has a Cloudflare Pages project named `shopnoltd-web-portal`. Pull-request preview builds are initiated by its Git integration; use the Cloudflare bot status on the PR for the generated commit preview URL.
- The GitHub Actions workflow also builds and prerenders the site on pull requests. A manual `workflow_dispatch` run deploys to the isolated `shopnoltd-cloudflare-preview` branch of the existing `shopnoltd-web-portal` Pages project. It does not deploy to the production branch.
- The manual deployment requires GitHub Actions secrets `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`. Use a scoped API token with Pages deployment permissions, never a Global API Key.

## Guardrails

- No production DNS or Cloudflare routes are changed.
- No Kubernetes replicas, PVCs, databases, production secrets, payment records, or user data are changed.
- The frontend continues to call the existing unified API at `https://api.shopnoltd.dpdns.org`.
- Do not scale down the Kubernetes `web-portal` deployment until a preview URL is live and login, API CORS, uploads, checkout, and required user journeys pass end-to-end checks.

## Required integration checks before login can be called functional

The React app derives its OIDC callback from the browser origin (`/callback`). A new `*.pages.dev` preview origin needs an exact allowlist entry in both API CORS configuration and Keycloak client configuration before authenticated workflows can be considered functional. Do not use wildcard CORS or wildcard OIDC origins to bypass this.

After the preview URL is known, add its exact origin and `/callback` URI in a separate reviewed change, reconcile Keycloak, then test sign-in/sign-out and API calls. Test upload, storage, payments, wallet reads, checkout, admin, and deep links. Keep the production domain on its existing origin until all checks pass.

## RAM impact and cutover gate

Cloudflare Pages static assets are served by Cloudflare rather than the PC-1 web-portal pod. This can remove the static frontend serving workload from PC-1 only after the production hostname is deliberately routed to the verified Pages deployment and the in-cluster web-portal replica is safely reduced. This PR intentionally does neither. It does not move the Android emulator or database-backed services off PC-1.

This workflow uses Pages static hosting, not a Worker API runtime.

## Rollback

Because production DNS and Kubernetes replicas are unchanged, rollback is simply to stop using the preview branch URL or redeploy the prior Pages branch. No production data migration or restore is required.
