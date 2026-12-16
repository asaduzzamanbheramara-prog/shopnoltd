# Cloudflare Pages offload candidate (preview only)

This directory contains an optional Cloudflare Pages-compatible build of the isolated editorial origin. It is deliberately additive: the existing Nginx/Kubernetes origin, ingress, hostname, and main Shopnoltd blog routes remain unchanged.

## Preview project settings

When creating a separate Cloudflare Pages project for validation, use:

- Git repository: `asaduzzamanbheramara-prog/shopnoltd`
- Production branch: `main` (do not promote this branch)
- Root directory: `platform/content-site`
- Build command: none
- Build output directory: `public`
- Functions directory: `functions` (relative to the project root; Cloudflare Pages detects it automatically)
- Function routes: `public/_routes.json` limits Function invocation to the editorial API collection and its nested paths, leaving static asset requests on the Pages asset path.
- Environment variables: none required by this static editorial shell or proxy function.

The Pages Function at `functions/api/v2/blog/[[path]].js` proxies only the public editorial API paths to `https://api.shopnoltd.dpdns.org`. It accepts GET/HEAD only, forwards only Accept and Accept-Language plus the fixed HTTPS forwarded-proto value, never forwards Authorization or Cookie, and strips Set-Cookie from the upstream response. It preserves the path and query string and does not add caching.

The `public/_headers` file preserves the content origin's security policy, including the intentionally narrow Monetag test script origin and YouTube no-cookie frame origin. The Monetag loader itself remains gated by the existing hostname, article path, and `?monetag-test=1` check.

## Required preview checks

1. Confirm the Pages preview serves `/`, `/blog/{published-slug}`, `/app.js`, and `/monetag-ipp-test.js`.
2. Confirm listing and article reads work through the Pages Function and query strings survive.
3. Confirm POST/PUT/DELETE to `/api/v2/blog` and nested paths return 405 with `Allow: GET, HEAD`.
4. Confirm requests carrying Authorization and Cookie do not forward either header to the API, and upstream Set-Cookie is not returned.
5. Confirm the browser receives the expected CSP and other security headers.
6. Confirm normal pages never load Monetag; the manual query gate is still required and only works on the exact production hostname.
7. Compare canonical URLs, article media, video embeds, error states, and the original Shopnoltd article action links.

## Cutover boundary

Do not attach `content.shopnoltd.dpdns.org`, change DNS, change Cloudflare Tunnel/Ingress, remove the Kubernetes service, or disable the current origin as part of preview validation. A separate, explicitly reviewed cutover must first prove the Pages preview behavior and define a rollback that restores the existing origin. The main Shopnoltd application, authentication, database, secrets, monetization configuration, and service worker are out of scope.

This PR does not deploy a Pages project or change production traffic. It only adds a testable hosting adapter and preview instructions.
