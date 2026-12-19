# Shopno Agent Browser — coding-agent instructions

These rules apply to every change under `browser-extension/`. Read the Chrome Extensions documentation before changing extension APIs:
- Manifest V3 concepts: https://developer.chrome.com/docs/extensions/develop/
- API reference: https://developer.chrome.com/docs/extensions/reference/api
- Permission model: https://developer.chrome.com/docs/extensions/develop/concepts/declare-permissions
- Service worker lifecycle: https://developer.chrome.com/docs/extensions/develop/concepts/service-workers/lifecycle
- Chrome Web Store policies: https://developer.chrome.com/docs/webstore/program-policies/

## Required engineering rules

1. Keep Manifest V3. All executable extension logic must ship inside the extension package; do not load remote JavaScript, use `eval()`, or turn remote data into executable code.
2. Request the narrowest permissions possible. Prefer `optional_permissions` and `optional_host_permissions` for capabilities that can be granted when the user enables a feature. Explain each permission in the UI before requesting it.
3. Use `chrome.permissions.request()` only from a clear user gesture. Re-check permission immediately before every page read, script injection, screenshot, or interaction. Never silently broaden site access.
4. Treat extension service workers as restartable. Do not rely on module globals for durable state. Persist only the minimum non-secret state in `chrome.storage.session` or `chrome.storage.local`; restore listeners at top level and handle reconnect, duplicate sockets, worker shutdown, tab closure, logout, and revoked permissions.
5. Never store long-lived access tokens in `localStorage`, `chrome.storage.local`, logs, URLs, analytics, or source control. Do not accept tokens pasted into the popup. Account linking must use a short-lived, single-use, owner-bound grant with server-side validation, expiry, replay protection, explicit user initiation, and revocation.
6. Keep the browser agent separate from the native device executor. No host shell, filesystem, downloads, arbitrary OS commands, or inherited device-control permissions.
7. Restrict actions to tabs opened by the agent or explicitly attached by the user. Enforce per-origin permission checks server-side and extension-side. Never bypass browser origin or site security boundaries.
8. Block password, OTP, payment-card, and other credential fields from agent typing. Require a visible, one-time user approval for each consequential browser action. Do not infer blanket consent from installation or connection.
9. Validate all messages from the agent service: schema, action allowlist, URL protocol, tab ownership, selector/text bounds, and request correlation ID. Fail closed on malformed or unauthorized commands.
10. Avoid capturing or transmitting page content/screenshots unless the user explicitly attaches the tab and approves the action. Do not steal tab focus for screenshots. Redact secrets and sensitive data from diagnostics.
11. Support Chrome and Edge only when verified. Do not advertise Firefox or other Chromium browsers until a compatible build and end-to-end tests exist.
12. Keep the extension ID/public key allowlist contract in sync with the Agent service deployment. Do not change the manifest key or endpoint without coordinated tests and review.

## Required validation before calling the extension functional

- `node --check browser-extension/background.js`
- `node --check browser-extension/popup.js`
- Parse and validate `manifest.json` as Manifest V3.
- Run the repository's browser extension and browser-session contract tests without weakening or deleting assertions.
- Test install, reload, service-worker restart, reconnect, disconnect, expired/revoked grant, cross-user denial, site-permission denial, tab attach/detach, and each supported browser action in Chrome and Edge.
- Verify the website-to-extension account-linking handshake end-to-end, including grant expiry, atomic redemption, replay/cross-user denial, and disconnect. Do not represent a connection as ready until authenticated WebSocket status is confirmed.
- Verify the WebSocket endpoint and server extension allowlist against the deployed Agent service before release.
- Publish a signed/reviewed store package before presenting a native “Add to Chrome” or “Get” store button. A website cannot silently install an unpacked extension.

## Current known state

The separate Browser Session Connector is presence/heartbeat only. The Shopno Agent extension uses a 60-second, single-use, owner-bound grant minted by the signed-in portal and atomically redeemed by the Agent service over WebSocket. The long-lived account token is never sent to the extension. Chrome/Edge live end-to-end validation is still required before describing the whole install-and-control path as production verified.
