# Shopnoltd Agent Browser Extension

This Manifest V3 extension contains approved tab-automation code for Chrome and Edge. The separate Browser Session Connector (v0.1.1) is presence-only and is not this extension.

## Install

1. Download or clone this repository.
2. Open `chrome://extensions` or `edge://extensions`.
3. Enable **Developer mode** and choose **Load unpacked**.
4. Select this repository's `browser-extension/` folder.
5. Open `https://shopnoltd.dpdns.org/automation/browser` and review the browser connection status.
6. Open the extension popup on each website you want the Agent to access. Choose **Grant access to this site**.
7. Choose **Attach current tab** only for a tab you explicitly want the Agent to use.

## User control and security

- The extension's website-to-extension account-token handoff is currently disabled. Do not paste a long-lived Shopnoltd access token into the popup. The WebSocket endpoint exists in the extension source, but end-to-end account linking is not complete until a short-lived, single-use, owner-bound grant protocol is implemented and tested.
- The extension only controls tabs it created or tabs explicitly attached by the user.
- Site access is optional and must be granted by the user for each origin.
- Every Agent browser action (including page reads and screenshots) requires a one-time approval in Shopnoltd AI Workspace.
- Password, one-time-code and payment credential fields are blocked from Agent typing.
- No host shell, local filesystem, downloads or native device executor access is exposed.
- Disconnect from the extension popup to revoke the browser's live Agent socket.

The separate Browser Profile pairing flow on the Devices page is presence-only and is not required for Agent browser control.
