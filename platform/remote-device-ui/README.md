# Shopnoltd Remote Devices UI

The UI is served from the `remote-device-ui-v2` Kubernetes ConfigMap and exposes an authenticated, account-scoped device console.

## Auto Connect flow

1. A signed-in user adds or selects an account-owned device.
2. The UI starts a short-lived pairing session for supported platforms: Windows, Linux, macOS, and Android.
3. The wizard shows the current state without rendering pairing secrets or treating session creation as connectivity.
4. The device owner opens the platform installer and approves installation and operating-system permissions locally.
5. The UI polls the authenticated pairing endpoint and device list every five seconds while setup is pending.
6. A fresh executor heartbeat is required before the device is shown as connected.
7. A desktop screen is enabled only after an independently verified remote agent is marked `screen_ready`.

## User-visible states

- `pending_pairing` — a pairing session exists and is waiting for local action.
- `agent_install_required` — the device record exists but the executor is not enrolled.
- `executor_connected` — the executor is enrolled and its heartbeat is fresh.
- `remote_agent_required` — the executor is online but remote-screen capability is not ready.
- `screen_ready` — the linked remote agent is independently verified and reachable.
- `offline` — no fresh heartbeat is available.
- `revoked` — the pairing session was stopped or expired.

The browser cannot silently install privileged software, bypass UAC, grant Android permissions, or approve macOS screen-access prompts. Unsupported platforms remain visible with honest capability labels.
