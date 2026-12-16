# Universal Connections & Device Hub — implementation contract

Status: design/implementation contract only. This document does not claim that integrations are enabled or deployed.

## Product outcome

Expose one authenticated Shopnoltd Connections Center that lets each tenant/user discover, authorize, connect, test, pause, revoke, and remove supported integrations and devices. The website's existing APIs are the control plane; provider and device credentials remain server-side or in the relevant device's secure store.

## Existing capabilities verified in the repository

- `/api/v1/connections` currently supports per-user GitHub and OpenAI-compatible local-server records in `platform/ai-platform/app/api/connections.py`.
- `/api/devices` and browser-session pairing/heartbeat are served by the separate Devices service.
- `platform/remote-device/browser-extension` is a presence-only extension. It must not be presented as a tab-control or automation extension.
- The Agent Browser extension and its WebSocket transport are a separate capability from browser-profile presence.
- `platform/web-portal/src/pages/OmnichannelConnections.jsx` already provides provider OAuth flows for its explicitly supported channels; it is not a universal OAuth broker.

## Connection categories and capability truth

1. **Browser control** — Shopnoltd Agent extension for supported Chromium browsers; Firefox requires a separately built and tested compatible package. The extension may act only on tabs/origins explicitly attached and authorized by the user.
2. **Browser profile presence** — current Browser Session Connector reports presence only; no tab/page/host access.
3. **Native device executor** — Windows, Linux/Ubuntu/WSL2, macOS and limited Android paths only where the corresponding installer and runtime are verified. iOS is not an unattended native executor target.
4. **External services** — provider-specific OAuth/API adapters. Display only providers for which an adapter, callback, token refresh, scopes, revoke path, and health check are implemented.
5. **Other browser extensions** — do not claim automatic discovery/control. Use a documented provider API, OAuth, native messaging, or explicit supported inter-extension protocol. Never inspect another extension's private storage or extract its credentials.

## Required server-side API contract

All endpoints require authenticated user context and derive tenant/user identity from verified claims, never from a client-supplied owner ID.

- `GET /api/v1/integrations/catalog` — supported providers, capability flags, required scopes, install links, platform compatibility and readiness.
- `GET /api/v1/integrations` — caller's own integration records; never return tokens/secrets.
- `POST /api/v1/integrations/{provider}/authorize` — create short-lived, single-use OAuth state bound to user, tenant, provider, redirect URI and PKCE verifier.
- `GET /api/v1/integrations/{provider}/callback` — validate state/PKCE/issuer/audience, exchange code server-side, encrypt tokens, record granted scopes.
- `POST /api/v1/integrations/{id}/test` — provider-specific least-privilege health check.
- `POST /api/v1/integrations/{id}/refresh` — server-side refresh with rotation/race protection.
- `POST /api/v1/integrations/{id}/revoke` and `DELETE /api/v1/integrations/{id}` — revoke provider grant where supported, then remove encrypted material.
- Device APIs remain a separate resource domain; do not merge device pairing secrets into integration records.

## Browser extension secure connect protocol (must replace raw website-token handoff)

1. User clicks Connect in the authenticated Shopnoltd website.
2. Extension generates a cryptographically random challenge and signs/binds it to its installation key and extension ID.
3. Website requests a short-lived connect intent from Shopnoltd API; API binds intent to authenticated subject, tenant, extension ID, challenge, requested capabilities and expiry.
4. Extension redeems the intent directly with the API. Server validates signature, exact extension ID/origin, subject binding, expiry, one-time nonce, replay cache, device ownership and revocation state.
5. Server issues a short-lived, audience-restricted extension credential. Do not pass the normal Keycloak access token or a reusable bearer secret through page JavaScript or external messaging.
6. WebSocket authentication validates credential audience, expiry, subject, device, scopes and revocation. Reconnect rotates credentials. Logout/revoke invalidates outstanding grants.
7. Every tab attach, page read, screenshot, navigation, click and typing action is origin-scoped and approval-gated according to policy. Password, OTP, payment and other sensitive fields remain blocked.

## Safety and tenant isolation

- Secrets encrypted at rest using managed server-side keys; never return plaintext or masked-but-reversible values.
- No tokens in URLs, browser DOM, analytics, logs, error traces, GitHub, or client localStorage.
- OAuth state is single-use, short-lived, PKCE-bound, and tied to exact callback URI and authenticated tenant.
- Every database query includes tenant/user ownership; test cross-tenant IDOR explicitly.
- Scopes are least privilege and visible before consent. Disconnect/revoke is available to the owning user; admin policy cannot expose user secrets.
- Destructive or external side-effect operations (publish, send, payment, delete, account changes) require explicit approval and immutable audit events.
- SSRF protections for custom API endpoints: HTTPS by default, reject loopback/private/link-local/metadata IPs after DNS resolution and on redirects; restrict ports; apply outbound network policy. Do not accept arbitrary localhost URLs from a browser client.
- Native shell is not enabled in the shared Agent Service. OS commands run only through a separately isolated per-user executor with resource limits, allowlisted operations, cancellation and audit logging.

## Required acceptance tests before production

- OAuth: state tamper, CSRF, PKCE mismatch, wrong issuer/audience/callback, expired/replayed code, refresh-token rotation, provider revoke.
- Tenant security: user A cannot list/read/test/refresh/revoke user B's connection or device; admin cannot retrieve private tokens.
- Browser extension: exact extension ID/origin, challenge signature, expired/replayed grant, stolen grant from another subject/device, logout, revoke, service-worker restart, reconnect, tab/origin permission and action approval.
- Device: one-time enrollment, expiry, wrong owner, revoked device, heartbeat expiry, offline/reconnect, OS-specific installer checks.
- SSRF: private IPv4/IPv6, loopback, link-local, metadata, DNS rebinding, redirects, alternate IP encodings.
- Operational: rate limits, audit logs, secret redaction, migrations/backups, rollback, smoke tests, production health checks.
- UI: clearly distinguish Connected, Presence only, Installed, Available, Needs setup, Unsupported and Error. Never label an unverified integration as connected.

## Delivery sequence

1. Inventory and test current endpoints and deployments; preserve existing user records and smoke tests.
2. Implement signed one-time extension challenge/grant and revoke lifecycle; replace the unsafe raw access-token handoff in PR #1016.
3. Add a normalized tenant-scoped integration registry and provider adapter interface; migrate existing GitHub/local and supported Omnichannel providers without losing records.
4. Build the Connections Center UI against catalog/capability APIs.
5. Complete device enrollment/reconnect and browser extension compatibility matrix.
6. Run CI, security tests and staging E2E. Deploy only after explicit production approval and verified rollback.

## Explicit non-goals

- No universal control of arbitrary installed extensions or every website.
- No credential scraping, cookie extraction, silent browser takeover, or bypassing provider consent.
- No automatic production OAuth, token, user/device, database, Render, Cloudflare, or K3s changes from this design document.
