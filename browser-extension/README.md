# Shopnoltd Universal Agent Browser Extension

This is the single browser-extension package for Shopnoltd browser automation and browser-profile presence. Version 0.2.0 combines the previous **Shopno Agent** automation extension with the separate **Browser Session Connector** presence workflow.

## Current scope

- **Browser automation:** approved tab automation through the Shopnoltd Agent service for supported Chromium Manifest V3 browsers (Chrome and Edge are the current targets).
- **Browser profile presence:** optional device-bound pairing and heartbeat through the Devices service, exposed in this same extension popup.
- **Not the same capability:** pairing a browser profile reports presence only. It does not grant tab/page control. Tab automation requires the separate signed-in Agent Workspace grant, local site permission and explicit tab attachment.
- **Not yet verified:** Firefox, Safari, Android browsers and other mobile/desktop browser builds. Do not install this Chromium package on unsupported browsers or claim universal compatibility until dedicated builds and E2E tests pass.

## Install for development

1. Download or clone this repository.
2. Open `chrome://extensions` or `edge://extensions`.
3. Enable **Developer mode** and choose **Load unpacked**.
4. Select the repository's `browser-extension/` folder.
5. Sign in to Shopnoltd and open Agent Workspace. Choose **Connect Chrome / Edge**; the portal sends a 60-second, single-use grant, never an account access token.
6. For each website the Agent should use, open the extension popup and choose **Grant access to this site**, then **Attach current tab**.
7. For browser-profile presence, create a Browser Profile in Shopnoltd Devices and enter its Device ID and one-time pairing code in the same extension popup.

## Security and lifecycle

- Agent grants are short-lived, single-use, owner-bound and held in memory only. Reconnect from the signed-in workspace; a redeemed grant cannot be replayed.
- The Agent only controls tabs it created or tabs explicitly attached by the user.
- Site access is optional and requested per origin.
- Every Agent browser action requires one-time approval in Shopnoltd AI Workspace.
- Password, one-time-code and payment credential fields are blocked from Agent typing.
- Browser-profile pairing consumes a one-time code over HTTPS. Its session token is stored in extension-local storage and used only for the presence heartbeat endpoint. It is never shared with the Agent WebSocket.
- Presence heartbeat renews the lease only according to the server-returned fixed/renewable mode. Disconnecting locally clears this extension's token; server-side revocation remains available from Shopnoltd Devices.
- No host shell, local filesystem, downloads or native device executor access is exposed.

## Legacy presence package

`platform/remote-device/browser-extension/` is the former standalone presence-only package. The unified package in this directory now contains that workflow. Keep the legacy package available for rollback until the unified extension passes CI and browser E2E validation; do not install both packages for the same browser profile.
