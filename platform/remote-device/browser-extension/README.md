# Shopnoltd Browser Session Connector

A Microsoft Edge- and Chromium-compatible Manifest V3 extension that pairs one browser profile with a Shopnoltd device record and reports **session presence only**.

It does not read page content, inspect tabs, capture screenshots, click controls, automate websites, or access the host filesystem. It is not a remote-control agent.

## Permissions and data

- `storage`: stores the paired device ID, short-lived session token, and expiry locally in the browser profile.
- `alarms`: schedules a presence heartbeat once per minute.
- Host access: only `https://devices.shopnoltd.dpdns.org/*`.
- Content bridge: injected only into the top-level Shopnoltd Devices origin to hand off a 10-minute single-use pairing grant. It does not inspect page content or interact with tabs.

The extension sends the device ID and one-time pairing code to the Shopnoltd browser-session pairing endpoint. After successful pairing, it stores the returned session token locally and sends it as a bearer token to the heartbeat endpoint. The one-time code is cleared from the popup after the request. The token is not written to logs.

The pairing bridge is limited to the exact Shopnoltd Devices origin and top-level frame. The extension background revalidates sender origin, validates the device/grant/session mode, consumes the code once over HTTPS, and stores the returned session token in extension-local storage. A user can disconnect locally from the popup. To invalidate the server-side session as well, use **Revoke Browser Session** in the Shopnoltd Devices dashboard.

## Install and test in Microsoft Edge

1. Sign in to Shopnoltd and open **My Devices**.
2. Register a device with platform **Browser profile**.
3. In Edge, open `edge://extensions` and enable **Developer mode**.
4. Choose **Load unpacked** and select this directory, then reload the Shopnoltd Devices page.
5. On the intended browser-profile card, choose **Pair Browser Extension** and approve the session duration. The short-lived, single-use grant is handed directly to the extension in this profile.
6. Confirm the card reports **Browser connected**. If the extension is unavailable, use the one-time code fallback in the popup.
7. Test an invalid/expired code, a network interruption, local disconnect, and server-side revocation.

The pairing code expires after 10 minutes and can be consumed once. Session lifetime and renewal behavior are supplied by the server.

## Store package contents

Build the ZIP with only these runtime files at the ZIP root:

- `manifest.json`
- `background.js`
- `popup.html`
- `popup.js`
- `icons/icon16.png`, `icons/icon32.png`, `icons/icon48.png`, and `icons/icon128.png`

Do not include repository metadata, README files, listing drafts, test profiles, or unrelated development files in the store ZIP.

## Store submission status

This repository folder is source code, not a signed or store-submitted package. Before submitting to Microsoft Edge Add-ons, the publisher must:

- Capture genuine store screenshots from the final packaged extension in a clean Edge profile.
- Publish and verify the extension privacy notice at `https://shopnoltd.dpdns.org/browser-session-connector-privacy.html`.
- Complete the Edge Add-ons listing, including a clear description, category, support contact, and required data-use disclosures.
- Test the packaged build in a clean Edge profile, including pairing, heartbeat, expiry, and revocation.
- Complete publisher registration and the applicable developer agreement through an authorized publisher account owner.

**Release verification (7 December 2026):**
- The privacy notice is live on the latest PR Cloudflare Pages preview at `https://chore-edge-addons-store-read.shopnoltd-web-portal.pages.dev/browser-session-connector-privacy.html`; the page title, date, data-handling, retention, and revocation sections were browser-verified.
- The production URL `https://shopnoltd.dpdns.org/browser-session-connector-privacy.html` still returns HTTP 404 because the PR is not merged/deployed to production. Do not submit the listing until the production URL is live and independently verified.
- Edge runtime smoke test passed on Microsoft Edge 157 in a separate temporary profile: unpacked extension loaded, Manifest V3 background service worker started, the one-minute alarm was registered, the popup rendered, and empty-input validation worked. No real pairing code or session token was used.
- Mocked background tests passed for stale-401 protection, single-flight heartbeat behavior, current-session revocation, and server-authoritative expiry refresh. Node syntax checks and the 8-file ZIP validation passed.
- **Still outstanding:** real one-time pairing, authenticated heartbeat against the live service, expiry/revocation end-to-end checks, and genuine store screenshots. Do not describe these as completed.

No publisher registration, agreement acceptance, or store submission is performed by this source change.

## Security scope and future work

This MVP intentionally requests no `tabs`, `activeTab`, `scripting`, `downloads`, `webNavigation`, or `cookies` permission. It has no access to the Windows executor, MeshCentral, or a host shell. A future remote-control feature would require a separate permission model, explicit user consent, origin restrictions, audit logging, and a dedicated security review.
