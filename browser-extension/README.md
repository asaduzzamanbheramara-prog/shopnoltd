# Shopnoltd Agent Browser Extension

This Manifest V3 extension connects the signed-in Shopnoltd Agent Workspace to the user's Chrome or Edge browser.

## Install

1. Download or clone this repository.
2. Open `chrome://extensions` or `edge://extensions`.
3. Enable **Developer mode** and choose **Load unpacked**.
4. Select this repository's `browser-extension/` folder.
5. Open `https://shopnoltd.dpdns.org/automation/browser` (or switch to Agent mode in `/ai`) and click **Connect Chrome / Edge**.
6. Open the extension popup on each website you want the Agent to access. Choose **Grant access to this site**.
7. Choose **Attach current tab** only for a tab you explicitly want the Agent to use.

## User control and security

- The extension authenticates to `wss://agent.shopnoltd.dpdns.org/ws/ext` with the current Shopnoltd access token. The website sends that token only after the user clicks the connect button; the extension keeps it in session storage, not local storage.
- The extension only controls tabs it created or tabs explicitly attached by the user.
- Site access is optional and must be granted by the user for each origin.
- Every Agent browser action (including page reads and screenshots) requires a one-time approval in Shopnoltd AI Workspace.
- Password, one-time-code and payment credential fields are blocked from Agent typing.
- No host shell, local filesystem, downloads or native device executor access is exposed.
- Disconnect from the extension popup to revoke the browser's live Agent socket.

The separate Browser Profile pairing flow on the Devices page is presence-only and is not required for Agent browser control.
