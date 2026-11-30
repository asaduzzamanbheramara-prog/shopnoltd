# Shopnoltd Browser Control (experimental)

This is a Manifest V3 extension for Chromium-based browsers (Google Chrome and Microsoft Edge). It is not a universal browser adapter and does not support Firefox or Safari yet.

## Install for local testing

1. Open `chrome://extensions` or `edge://extensions`.
2. Enable Developer mode.
3. Choose **Load unpacked** and select this directory.
4. Open the Shopnoltd Devices page and open a browser-profile workspace.
5. Click the extension icon and explicitly enable browser access.

The website must be built with `VITE_SHOPNOLTD_BROWSER_EXTENSION_ID` set to the installed extension ID. For a local test build, set it in the portal build environment before running `npm run build`; for deployment, configure it in the portal's existing build pipeline and rebuild the static bundle. Do not guess or hard-code a developer's local extension ID.

## Security model

- The extension accepts external messages only from the two Shopnoltd HTTPS portal origins declared in the manifest.
- The extension is disabled by default; the local browser user must enable it from the extension popup. A persistent `ON` badge is shown while control is enabled.
- Each website origin must be explicitly granted from the popup while that website is the active tab; the extension does not request blanket access to every site.
- It does not receive or store Keycloak tokens, device enrollment secrets, or server credentials.
- It exposes tab metadata and a visible-tab JPEG capture only after opt-in and per-origin permission.
- Click and typing requests use a CSS selector and bounded text value; arbitrary JavaScript is never accepted from the website.
- Navigation is limited to HTTP and HTTPS.
- Browser access can be revoked immediately from the extension popup.

This is a user-consented browser-control adapter, not silent or unattended control. The local user remains responsible for what is open in the active browser. Browser screen/input is not enabled until the extension is installed, the user opts in, and the portal has a valid extension ID configured.
