# Shopnoltd Browser Control (experimental)

This is a Manifest V3 extension for Chromium-based browsers (Google Chrome, Microsoft Edge, Brave and Opera (Chromium-based; Brave/Opera compatibility is experimental)). It is not a universal browser adapter and does not support Firefox or Safari yet.

## Install for local testing

1. Open `chrome://extensions` or `edge://extensions`.
2. Enable Developer mode.
3. Choose **Load unpacked** and select this directory.
4. Open the Shopnoltd Devices page and open a browser-profile workspace.
5. Click the extension icon and explicitly enable browser access.
6. In the browser-profile workspace, paste the extension ID shown on the extensions page.
7. The device owner chooses **Pair this browser as the device agent**. Admins and invited users can then discover and view active owner-consented sessions from their own Shopnoltd account.

The portal may also preconfigure `VITE_SHOPNOLTD_BROWSER_EXTENSION_ID` at build time. The workspace field overrides that default for local testing; do not guess or hard-code a developer's local extension ID.

## Broker prerequisite

The gateway uses a dedicated password-protected Redis instance, not the shared application Redis. Before syncing the remote-device Kustomization in a cluster, create the broker password Secret out of band:

```bash
kubectl -n shopno-tools create secret generic remote-device-session-broker-secret \
  --from-literal=password="$(openssl rand -hex 32)"
```

Run this once only, then store the generated password in the approved secret vault. Do not rerun it casually because rotating the password requires a coordinated broker and gateway restart. Do not commit the generated password or a rendered Secret manifest. The broker is internal-only, has persistent AOF storage, accepts ingress only from the remote-device gateway, and has no network egress. The gateway fails closed if the Secret or broker is unavailable. This prerequisite has not been applied to the production cluster.

## Security model

- The extension accepts external messages only from the two Shopnoltd HTTPS portal origins declared in the manifest.
- The extension is disabled by default; the local browser user must enable it from the extension popup. A persistent `ON` badge is shown while control is enabled.
- Each website origin must be explicitly granted from the popup while that website is the active tab; the extension does not request blanket access to every site.
- It does not receive or store Keycloak tokens or device enrollment secrets. The owner-issued, short-lived browser-agent token is held in extension memory and sent in the WebSocket subprotocol, not a URL.
- It exposes tab metadata and a visible-tab JPEG capture only after opt-in and per-origin permission.
- Click and typing requests use a CSS selector and bounded text value; arbitrary JavaScript is never accepted from the website.
- Navigation is limited to HTTP and HTTPS.
- The owner creates an eight-hour Redis-backed browser session. Session command metadata (not screenshot pixels, typed text or page contents) is retained in an audit stream for up to 30 days. The gateway stores only a SHA-256 hash of the device token and a SHA-256-keyed single-use 60-second viewer ticket. The dedicated broker is password-protected and network-isolated.
- Agent and viewer traffic is relayed over WSS through the shared Redis Pub/Sub broker. Viewer commands and agent events are type-allowlisted; arbitrary JavaScript is never relayed.
- Only the device owner can pair a local browser as the agent. Platform admins and explicitly shared users can discover and view an active owner-consented session; they cannot silently bind their own browser to someone else's device record.
- Session revoke closes both broker channels. The owner can also disable the extension at any time.

This is a user-consented browser-control adapter, not silent or unattended control. The local user remains responsible for what is open in the active browser. Browser screen/input is not enabled until the extension is installed, the user opts in, the site origin is granted, and the owner pairs the browser. The session broker requires the in-cluster Redis service; if it is unavailable, session creation fails closed.
