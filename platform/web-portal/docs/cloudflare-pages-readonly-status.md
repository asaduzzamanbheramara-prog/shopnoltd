# Cloudflare Pages read-only status endpoint

The Function lives in the Pages project root at `functions/**`, alongside the static build output `dist/`. Cloudflare requires the Functions directory at the project root, not inside the static asset directory. Cloudflare Pages deploys the output directory with its Functions bundle, exposing:

- `GET /api/cloudflare/status`

The endpoint is deliberately not linked from public UI. It requires a dedicated bearer token and only makes Cloudflare API GET requests. It returns summarized DNS, Tunnel, connector, ingress and Pages project metadata; it never returns raw DNS record content, Tunnel credentials, API tokens, or full ingress service URLs.

## Required Pages environment secrets

Configure these as **encrypted production secrets** in the `shopnoltd-web-portal` Pages project:

- `SHOPNOLTD_CF_STATUS_TOKEN`: a new high-entropy random token used only to authorize this status endpoint.
- `CLOUDFLARE_API_TOKEN`: a Cloudflare API token with read-only access only:
  - Zone / DNS / Read for the Shopnoltd zone.
  - Account / Cloudflare Tunnel / Read for the Shopnoltd account.
  - Account / Cloudflare Pages / Read for the Shopnoltd account.

## Required Pages environment variables

- `CLOUDFLARE_ZONE_ID`: the Shopnoltd zone ID.
- `CLOUDFLARE_ACCOUNT_ID`: the Shopnoltd account ID.
- `CLOUDFLARE_TUNNEL_ID`: optional; defaults to the existing Shopnoltd tunnel ID in the function.

Do not put either token in Vite variables, source code, GitHub files, browser storage, or client-side JavaScript. Do not reuse a token with DNS edit, Tunnel edit, Workers edit, or account administration permissions.

## Smoke test

After the Pages deployment and secret configuration are completed, call the endpoint with:

```sh
curl -fsS -H "Authorization: Bearer $SHOPNOLTD_CF_STATUS_TOKEN" \
  https://shopnoltd.dpdns.org/api/cloudflare/status
```

Expected behavior:
- Missing/incorrect bearer token: HTTP 401.
- Non-GET request: HTTP 405.
- Missing `SHOPNOLTD_CF_STATUS_TOKEN`: HTTP 503 with a generic configuration error (no configuration details exposed).
- Missing Cloudflare API token/IDs after successful endpoint authentication: HTTP 503 with missing variable names only.
- Configured endpoint: HTTP 200 with `read_only: true` and per-service check status.

The endpoint is observational only. It does not create, update, or delete DNS records, Tunnels, routes, Pages projects, or domains.
