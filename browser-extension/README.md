# Shopnoltd Agent Browser Extension

This Manifest V3 extension contains approved tab-automation code for Chrome and Edge. The separate Browser Session Connector (v0.1.1) is presence-only and is not this extension.

## Install

1. Download or clone this repository.
2. Open `chrome://extensions` or `edge://extensions`.
3. Enable **Developer mode** and choose **Load unpacked**.
4. Select this repository's `browser-extension/` folder.
5. Sign in to Shopnoltd, open Agent Workspace, and click **Connect Chrome / Edge**. Approve the browser's extension message if prompted; the portal sends a 60-second single-use grant, never your account token.
6. Open the extension popup on each website you want the Agent to access. Choose **Grant access to this site**.
7. Choose **Attach current tab** only for a tab you explicitly want the Agent to use. Confirm **Browser extension connected** in Agent Workspace before starting a task.

## User control and security

- The signed-in Shopnoltd Agent Workspace requests a 60-second, single-use, owner-bound grant from the Agent service and sends it directly to the extension through Chrome's externally-connectable messaging API. The extension redeems the grant once over its authenticated WebSocket. Long-lived account access tokens are never sent to or stored by the extension. Reconnect by clicking Connect Chrome / Edge again in the signed-in workspace; a redeemed grant cannot be replayed.
- The extension only controls tabs it created or tabs explicitly attached by the user.
- Site access is optional and must be granted by the user for each origin.
- Every Agent browser action (including page reads and screenshots) requires a one-time approval in Shopnoltd AI Workspace.
- Password, one-time-code and payment credential fields are blocked from Agent typing.
- No host shell, local filesystem, downloads or native device executor access is exposed.
- Disconnect from the extension popup to revoke the browser's live Agent socket.

The separate Browser Profile pairing flow on the Devices page is presence-only and is not required for Agent browser control.
