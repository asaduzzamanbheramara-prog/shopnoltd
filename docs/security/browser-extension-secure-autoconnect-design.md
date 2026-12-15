# Browser Extension Auto Connect — Secure Integration Design

Status: design and implementation contract only. This document does not claim that browser Auto Connect or tab control has been implemented.

## Current architecture (verified)

There are two separate extensions:

- `platform/remote-device/browser-extension/` is a presence connector. It consumes a one-time browser pairing secret, stores a browser-session bearer in extension-local storage, and sends heartbeats to the device registry. Its manifest intentionally has no tab or scripting permissions.
- `browser-extension/` is Shopno Agent. It already owns the tab-control implementation and connects to `wss://agent.shopnoltd.dpdns.org/ws/ext`, but its popup currently requires a user to paste a Keycloak access token. Its background worker keeps that access token in `chrome.storage.session`.

The registry's browser-session routes issue and revoke device-bound sessions. The Agent service currently authenticates both UI and extension WebSockets with Keycloak JWTs. No verified browser-session-to-Agent identity bridge exists today.

## Required target architecture

Keep Shopno Agent as the sole tab-control extension. Do not add tab permissions to the presence-only connector and do not duplicate the tab-control engine.

1. The signed-in Shopnoltd web portal requests an Auto Connect challenge from an authenticated backend endpoint. The backend binds it to the authenticated subject, one registered browser-profile device, a random nonce, a short expiry (maximum 60 seconds), and the exact extension ID.
2. The extension receives the challenge only through a browser-verified origin/channel. It verifies the expected portal origin and extension ID, then signs the challenge with a non-exportable per-installation private key (WebCrypto; private key persisted as a non-exportable CryptoKey in extension storage).
3. The backend verifies the signature, challenge state, subject/device ownership, expiry, nonce and one-time consumption atomically. It returns only a short-lived, narrowly scoped extension credential; never return a Keycloak access token or long-lived device-session bearer to page JavaScript.
4. The Agent WebSocket gateway validates the scoped credential server-side and binds the socket to subject + browser device ID + extension installation ID. It must reject credentials for other users/devices and reject replay.
5. Registry revoke, device removal, owner disablement, and credential expiry must invalidate the extension credential and close the corresponding Agent WebSocket. Heartbeat presence alone must never authorize tab access.
6. The extension popup clearly separates: (a) presence connected, (b) Agent connected, and (c) tab permission granted. Each is independently revocable.
7. Site permissions remain optional and user-granted. Never request blanket all-sites access as part of Auto Connect. Continue to restrict automation to agent-opened tabs or tabs explicitly attached by the user.
8. Keep native Windows/Linux/Android executor and MeshCentral authorization independent from browser tab authorization.

## Backend requirements

- Use a durable store with a uniqueness constraint on challenge ID/nonce and an atomic pending -> consumed transition. Do not use process-local dictionaries or a read-then-write sequence without a transaction/lock shared by all workers.
- Store only challenge metadata and public keys; never persist raw one-time secrets or extension credentials. Hash opaque bearer credentials at rest.
- Credential claims: issuer, audience, subject, device_id, extension_id, installation_id, scope, issued_at, not_before, expiry, unique jti. Restrict scope to browser-agent actions.
- Check device ownership and active browser-session state at issuance and every WebSocket authorization. A browser heartbeat is a liveness signal, not an authorization grant.
- Enforce origin allowlists before WebSocket accept; do not accept a credential in query parameters, URL fragments, DOM, clipboard, or browser page storage.
- Apply rate limits, constant-time hash comparisons, replay protection, bounded payloads, and audit events that exclude secrets and page contents.
- Revoke by device and installation; ensure revocation propagates across all Agent service replicas (shared pub/sub or short credential TTL plus online revocation check).

## Extension requirements

- Use `chrome.runtime.onMessageExternal` with an exact allowlisted portal origin and exact extension ID; reject all other senders.
- The extension itself must fetch/complete the backend challenge exchange. Never let page JavaScript read the private key, signed assertion, or resulting credential.
- Keep credentials in extension-only storage; do not expose them to content scripts. Clear on explicit disconnect, expiry, device revoke, and authentication rejection.
- Require explicit user action in the extension popup before enabling tab automation. Auto Connect must not silently grant site access.
- Preserve action audit logging without recording typed values, tokens, page contents, or sensitive selectors.

## Acceptance tests (must run in CI and disposable staging)

### Challenge and authentication
- wrong portal origin, wrong extension ID, wrong subject, wrong device owner, wrong device platform, wrong installation key, expired challenge, expired credential, wrong audience/scope, and disabled user are rejected.
- two concurrent consume attempts yield exactly one success.
- replayed nonce/jti and repeated challenge consume are rejected.
- raw Keycloak token, device-session bearer, private key, and extension credential never appear in page JS, DOM, URL, clipboard, logs, analytics, or API response visible to the page.
- browser-session revoke, device removal, owner disablement, and extension disconnect close/reject the associated Agent socket.

### Browser permissions and control
- fresh install requests no broad site access.
- tab read/control fails until the user grants that site's optional permission.
- only agent-opened or user-attached tabs can be controlled.
- password fields remain blocked; sensitive actions retain UI approval.
- presence-only mode never exposes tabs, screenshots, page text, downloads, or host-control methods.

### Resilience
- service-worker restart, browser restart, transient network failure, backend restart, and multiple Agent replicas do not create duplicate sessions or bypass expiry/revocation.
- no production device, OAuth, database, Cloudflare, Render, WSL, K3s, or MeshCentral mutation is part of staging validation.

## Rollout gates

1. Implement backend challenge/credential endpoints and durable atomic storage with unit/integration tests.
2. Implement Agent WebSocket scoped-credential verification and cross-replica revocation.
3. Implement extension external-message handshake and popup states.
4. Implement portal Auto Connect UI with no secret exposure.
5. Run CI security tests and disposable staging end-to-end tests.
6. Obtain explicit production rollout approval; deploy backend before extension rollout.
7. Verify presence, Agent connection, site permission, revoke, and audit independently after rollout.

## Explicit non-goals

- No automatic permission to every website.
- No native desktop executor or MeshCentral control from the browser extension.
- No production deployment or live device enrollment from this change.
- No weakening of existing smoke, security, or release gates.
