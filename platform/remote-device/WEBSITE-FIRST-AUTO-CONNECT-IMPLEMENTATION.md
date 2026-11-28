# Website-first Auto Connect implementation

This work is intentionally isolated from production deployment and existing device data.

## User experience contract

- A signed-in user selects **Auto Connect** on an existing account-owned device.
- The website creates a short-lived pairing session bound to the authenticated user, existing device ID, platform, nonce, expiry, and one-time use.
- The browser receives only a short-lived, single-use pairing secret in authenticated API memory and packages it into a per-session local setup file; it is not displayed in the page, placed in a URL, or passed as a process command-line argument. The file self-deletes after execution where Windows permits.
- The native installer consumes the pairing grant directly over HTTPS; the browser never contacts localhost or requests Local Network Access.
- The target device completes one OS-authorized first-time bootstrap. A normal website cannot silently install privileged software or bypass UAC, Android package installation, MediaProjection, Accessibility, or other OS consent prompts.
- After bootstrap, the local service reconnects automatically; users do not repeat terminal commands for ordinary reconnects.

## Implementation progress

- [x] Registry pairing-session create/status/revoke/consume endpoints added on this branch.
- [x] Gateway exposes owner-authorized create/status/revoke endpoints and a local-bootstrapper consume endpoint.
- [x] Registry security tests cover hashed secret storage, single use, expiry, platform binding, and revocation.
- [x] Replace the Windows command/token UI with a website-first setup-file flow.
- [x] Remove the Windows browser loopback listener and use direct outbound HTTPS pairing.
- [ ] Deliver a signed native bootstrapper for each supported OS and implement automatic reconnect.
- [ ] Verify real-device heartbeat and independent MeshCentral screen readiness.

The Windows website-first implementation is committed on the feature branch only. It is not deployed, and no production device has been enrolled by this change.

## Required implementation stages

### 1. Pairing control plane
- Add authenticated gateway create/status/cancel endpoints.
- Add registry create/consume/status/revoke endpoints.
- Store only a hash of the one-time pairing secret.
- Bind pairing to owner subject, existing device ID, platform, nonce, and a short expiry.
- Consume atomically under the registry lock; reject replay, expiry, wrong owner, wrong platform, and revoked sessions.
- Return the long-lived executor credential only from registry directly to the local agent over TLS.

### 2. Website UI
- Replace token display/copy and shell-command-first controls with an Auto Connect wizard.
- Show pending, installer-required, online, offline, and screen-ready as distinct states.
- Poll authenticated pairing status; do not infer connectivity from session creation.
- Keep all existing device IDs and ownership unchanged.

### 3. Platform bootstrap
- Windows: signed versioned bootstrapper with explicit UAC approval.
- Linux/WSL: signed/package-managed bootstrap helper with explicit local approval.
- Android: reviewed app or Termux flow; clearly request Android installation and runtime permissions.
- Render: determine the actual runtime and use a service-side installation/integration path, not a desktop installer.
- macOS/iOS: show only capabilities that are implemented and supported.

### 4. Remote screen capability
- Keep executor heartbeat separate from MeshCentral enrollment.
- Show Screen Ready only after independently verifying MeshCentral node ownership and reachability.
- Require user consent for screen capture and input capabilities.

## Acceptance tests

- Existing device IDs and owner IDs remain unchanged.
- Cross-user, wrong-device, wrong-platform, expired, revoked, and replayed pairing attempts fail.
- Pairing secrets are stored hashed in the registry; the short-lived secret is not rendered in the UI, placed in a URL, passed on a process command line, or logged. It is embedded in a local one-time setup file and consumed once.
- A fresh signed heartbeat is required for Online.
- MeshCentral ownership and reachability are required for Screen Ready.
- Reconnect after first-time setup requires no repeated manual command.
- CI tests pass before any deployment is considered.

## Rollout boundary

This branch is not deployed. No production database, Kubernetes Secret, PVC, Render service setting, or existing device record is changed by this implementation. Production rollout requires successful CI, interactive Windows setup validation, and a disposable-device enrollment before merge/deployment.
