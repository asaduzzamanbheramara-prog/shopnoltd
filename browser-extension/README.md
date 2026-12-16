# Shopno Agent Browser Extension

This Manifest V3 extension connects the signed-in Shopnoltd Agent Workspace to the Agent Service WebSocket. It can operate only tabs it opened or tabs the user explicitly attaches. Every page origin requires a separate browser permission grant.

## Automatic connection

The Shopnoltd portal can connect this extension after sign-in. The access token is sent only from the exact `https://shopnoltd.dpdns.org` origin to the extension background worker and is held in extension session storage. It is not written to local storage, URLs, or action logs. The extension rejects external messages from every other origin.

## Launch in a dedicated Chrome or Edge profile on PC-1

From the checked-out Shopnoltd repository, run:

```powershell
powershell -ExecutionPolicy Bypass -File .\platform\remote-device\launch-agent-browser.ps1 -Browser Chrome
```

For Edge, use `-Browser Edge`. The launcher uses the Shopnoltd-owned profile under `%LOCALAPPDATA%\Shopnoltd\BrowserProfiles\`, not the normal personal browser profile. It loads only this extension into that dedicated profile and opens the Agent Workspace. Sign in normally; the portal connects the extension automatically.

Before the agent reads or changes a website, open that site in the dedicated profile, open the extension popup, and choose **Allow this website**. Chrome/Edge will ask for permission for that site. The agent can then operate only tabs it opened itself or a tab you explicitly attach. The Agent Workspace's **Allow once / Deny** approval remains required for opening pages, clicking, and typing. Password fields are blocked.

The popup's **Disconnect** control pauses automatic reconnection until you choose **Reconnect / Open Agent Workspace**. Removing the extension or revoking the portal account/session also stops access.

## Scope and limits

- Supported here: Chrome and Microsoft Edge (Chromium-based), using the dedicated Shopnoltd profile.
- Firefox and Safari are not wired to this extension; they need separate browser-specific implementations and validation.
- This extension does not expose the host shell, local files, personal browser profile, saved passwords, or cookies.
- It requests `tabs`, `scripting`, `activeTab`, and `storage`; the only mandatory host permission is the Shopnoltd Agent Service WebSocket. Website host access is optional and requested one origin at a time through the popup.
- Opening pages, clicking, and typing still require approval in the Agent Workspace. Password input fields are blocked.
