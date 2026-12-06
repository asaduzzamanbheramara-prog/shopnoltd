# Shopnoltd Browser Session Connector (MVP)

This Chrome Manifest V3 extension is a **presence-only connector** for a Shopnoltd Browser Profile. It does not provide remote browser control.

## Permissions

- `storage`: store the device ID and short-lived session token in extension-local storage.
- `alarms`: send a heartbeat once per minute.
- Host access is limited to `https://devices.shopnoltd.dpdns.org/*`.

It does not request tabs, activeTab, scripting, downloads, webNavigation, cookies, or host filesystem access. It does not read page content, capture screenshots, click controls, or execute scripts in tabs.

## Install for development

1. Sign in to Shopnoltd and open **My Devices**.
2. Register a device with platform **Browser profile**.
3. On that device card, choose **Pair Browser Extension** and keep the one-time code private.
4. In Chromium, open the browser Extensions page and enable Developer mode.
5. Choose **Load unpacked** and select this folder.
6. Open the extension popup, enter the Device ID and one-time pairing code, then choose **Pair browser profile**.
7. Return to My Devices and refresh. The state should become **Browser connected** after the heartbeat is received.

The pairing code expires after 10 minutes and can be consumed once. The resulting session token expires after 12 hours. Use **Revoke Browser Session** in Shopnoltd to invalidate it server-side.

## Scope and limitations

This is source code for development testing, not a signed Web Store package. It establishes authenticated session presence only. It does not connect to the Windows executor, MeshCentral, or any host shell. It does not control browser tabs or automate websites. A future remote-control feature requires a separate permission model, visible user consent, origin restrictions, audit logging, and a dedicated security review.
