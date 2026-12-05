# Unified Device Control Plane

Status: implementation blueprint and acceptance contract. This document does not claim that remote control is already implemented or deployed.

## Product outcome

The Devices page is the single launch point for a consent-based remote workspace. Selecting **Open Control** opens a same-origin Shopnoltd workspace for the selected device. The workspace composes only the capabilities actually advertised by that device's authenticated agent:

- live screen / remote input when the platform adapter supports it;
- terminal or structured command runner;
- file browser and transfer;
- process and service inspection/management;
- device diagnostics, network and resource inventory;
- session history, approvals, audit events and disconnect/revoke controls.

A device must never be presented as fully controllable merely because it has a registry record or heartbeat.

## Platform and browser capability matrix

| Profile | Enrollment / presence | Screen and input | Terminal / files | Adapter and constraints |
|---|---|---|---|---|
| Windows desktop | Existing signed outbound executor | MeshCentral remote desktop or a separately reviewed WebRTC adapter | Allowlisted jobs first; interactive PTY only with explicit session approval | Windows service/user agent; least-privilege service identity; UAC remains user-controlled |
| Linux desktop / WSL | Existing executor where supported | MeshCentral or reviewed WebRTC adapter | Allowlisted jobs; PTY only in an explicit session | systemd and non-systemd installers must be separate; WSL host and distro are distinct targets |
| macOS desktop | Existing LaunchAgent | MeshCentral or reviewed WebRTC adapter | Allowlisted jobs; scoped file access | TCC permissions and screen-recording/accessibility consent are mandatory |
| Android phone/tablet | Existing experimental Termux heartbeat only | ADB + scrcpy adapter on a paired trusted host, or a reviewed Android foreground/accessibility companion | ADB shell/file operations only after explicit device-side authorization; Termux remains diagnostics-only until upgraded | Android Wireless Debugging pairing is short-lived and user-confirmed; no hidden accessibility or unattended control |
| Android TV / Google TV | Profile only today | Android TV remote/debug APIs where available and user-authorized | ADB only where developer debugging is enabled | Model/vendor/API support varies; do not imply universal support |
| Samsung Tizen TV | Profile only today | Tizen-supported remote APIs only where available | No general-purpose shell promise | Requires vendor-supported app/API and explicit pairing |
| LG webOS TV | Profile only today | webOS remote APIs where available | No general-purpose shell promise | Requires vendor-supported app/API and explicit pairing |
| Roku | Profile only today | Roku ECP where enabled and reachable | No host terminal or arbitrary file access | ECP is a limited device-control API, not desktop control |
| iPhone / iPad | Browser/profile only today | No general-purpose unattended screen/input control | No arbitrary shell/filesystem access | iOS/iPadOS sandbox and platform policy limits apply; use supported screen-sharing/MDM workflows only |
| Browser profile | Browser-session registration | Browser tab/session control through an explicitly installed extension or user-started browser session | Browser-scoped downloads and tab actions; never host filesystem/shell by default | Extension permissions, origin allowlist, session consent and visible recording/control indicator |
| Render / cloud service | Cloud provider connector | Provider console/log/metrics views, not a fabricated desktop screen | Provider APIs, logs, deploys and scoped shell where explicitly supported | Use cloud connector/API adapter; no generic host agent assumptions |
| Other / unknown | Inventory only | Not available until adapter exists | Inventory only | Capability discovery must return unsupported reasons |

## Architecture

1. **Device Registry** remains the source of ownership, enrollment, heartbeat and sharing.
2. **Capability Manifest** is reported by each agent and validated server-side. It contains adapter ID/version, OS/platform, supported capability IDs, limits, permission state, and last verification time. The server must not trust browser-supplied capabilities.
3. **Control Session API** creates short-lived, owner-authorized sessions. It verifies ownership or an explicit share grant, device online status, adapter readiness, requested scopes, expiry, and concurrency limits.
4. **Session Broker** routes WebRTC/screen traffic and terminal/file channels. It uses short-lived single-use session credentials, outbound agent connections, per-session isolation, backpressure, and disconnect/revocation.
5. **Adapter workers** implement platform-specific screen, input, terminal, file and diagnostic operations. Each adapter declares capabilities independently; there is no universal shell abstraction for phones, TVs, browsers and cloud services.
6. **Web Control Workspace** is same-origin with Shopnoltd. It shows device identity, online/permission status, screen surface, terminal, file manager, processes, diagnostics, session approvals and audit timeline. Panels are hidden/disabled when the capability is absent.
7. **Audit and policy service** records actor, device, session, requested capability, approval, operation metadata, timestamps, outcome and revocation. Never log passwords, tokens, private file contents or raw keystrokes.

## API contract (proposed)

- `GET /api/devices/{device_id}/capabilities`: owner-authorized, server-validated capability manifest.
- `POST /api/devices/{device_id}/control-sessions`: create session with requested scopes and explicit consent mode; return a short-lived session descriptor only.
- `GET /api/control-sessions/{session_id}`: session status and granted scopes.
- `POST /api/control-sessions/{session_id}/approve`: device-side or owner approval where required.
- `POST /api/control-sessions/{session_id}/revoke`: terminate session and invalidate all channel credentials.
- `GET /api/control-sessions/{session_id}/events`: authorized audit/status stream.
- `POST /api/control-sessions/{session_id}/jobs`: submit a named, schema-validated operation; no arbitrary shell string.
- `GET /api/control-sessions/{session_id}/jobs/{job_id}`: retrieve bounded result.
- File transfer endpoints must use scoped opaque handles, size/type limits, malware scanning where appropriate, and explicit upload/download approval.

All routes must use the existing authenticated user identity and server-side ownership/share checks. The device agent must authenticate with its existing HMAC identity plus nonce/replay protection, and bind every job to the device and active session. Do not expose the registry's unauthenticated internal executor routes directly to browsers.

## Security requirements

- No arbitrary shell execution endpoint. Use named operations with JSON schemas and a server-side allowlist.
- Interactive terminal is a distinct elevated capability: explicit user approval, visible indicator, short expiry, command/session audit metadata, and immediate revoke.
- Screen/input requires explicit consent on the controlled device or a pre-established owner policy that is visible and revocable. Never bypass OS permission prompts.
- Browser control must be constrained to opted-in browser profiles/origins and must not grant access to browser passwords, cookies, or unrelated tabs.
- Use WSS/WebRTC with authenticated signaling, DTLS-SRTP, short-lived credentials, origin checks, CSRF protection, rate limits and per-session isolation.
- No inbound listener on consumer devices; agents connect outbound to the broker.
- Filesystem access is scoped to user-approved roots; path traversal, symlink escape and device-root access are blocked.
- Destructive actions (delete files, kill processes, install/uninstall, reboot, deploy) require a second confirmation and policy check.
- Secrets remain in secret stores or OS-protected credential storage, never in Git, browser localStorage, URLs or logs.
- Every session supports visible active-control status, disconnect, revoke and audit review.

## Implementation sequence

### Phase 0 — baseline and contracts
- Keep current heartbeat/enrollment behavior stable.
- Add schema and tests for capability manifests, ownership, session lifecycle and audit records.
- Inventory existing MeshCentral integration and current executor job routes before wiring UI.

### Phase 1 — desktop and web vertical slice
- Windows/Linux/macOS screen adapter through the existing approved MeshCentral integration.
- Same-origin control workspace with screen panel, diagnostics, approved jobs, file capability placeholder until backend is ready.
- Browser adapter based on an opt-in extension/user-started session, initially limited to tabs and browser-scoped actions. Chromium baseline: Chrome and Edge; Brave and Opera are experimental. Firefox and Safari remain inventory-only.
- Do not expose arbitrary PTY or filesystem access in this phase.

### Phase 2 — safe terminal and file operations
- Session-bound named operations and schema validation.
- Scoped file list/read/upload/download with explicit approval and audit.
- Interactive PTY only after isolation, approval, expiry, audit and resource-limit tests pass.

### Phase 3 — Android
- Keep current Termux executor diagnostic-only.
- Add a separately versioned Android companion/ADB bridge for scrcpy screen stream and input; require Android-side Wireless Debugging pairing or visible foreground consent.
- Map each Android capability separately (screen, input, app inventory, scoped files); do not claim general shell or full filesystem access.

### Phase 4 — TV, iOS and cloud adapters
- Implement only vendor/platform-supported APIs.
- For unsupported capabilities, show a clear reason and supported alternatives.
- Cloud services use provider APIs/connectors, not screen-control assumptions.

## Required tests and release gates

- Unit tests: capability validation, platform normalization, schema validation, ownership/share authorization, session expiry/revoke, replay protection, path traversal, rate limits and audit redaction.
- Integration tests: offline device, stale heartbeat, unsupported capability, wrong owner, expired session, replayed credentials, agent disconnect, reconnect, concurrent sessions and broker failure.
- Browser tests: desktop/mobile viewport, popup blockers, same-origin session routing, extension absent/permission denied, origin restrictions, keyboard focus and visible consent state.
- Platform hardware tests: at least one Windows, Linux, macOS, Android phone, Android TV, Tizen, webOS and Roku device before claiming that category verified. iOS must be validated against permitted APIs and cannot be described as unrestricted remote control.
- Rollout: feature flag, canary device group, health/latency metrics, rollback plan. No production deployment or device re-enrollment as part of this blueprint.

## Current verified baseline and known gaps

- The registry currently marks Windows/Linux/macOS remote control as a separate MeshCentral agent.
- Android is currently marked remote_control=false and Termux is heartbeat/diagnostics only.
- TV, iOS, browser and Render profiles are inventory/API-only today.
- The executor's current operations are fixed diagnostics (system, Windows, WSL, k3s, Kubernetes pods/services, Git status, Shopnoltd health, disk, memory, remote-device health). It does not provide arbitrary shell, interactive terminal, file manager, screen streaming or input.
- The Devices page currently launches an external MeshCentral URL for linked desktop devices; it does not open an integrated multi-panel control workspace.

## Acceptance criteria

A release may be called complete only when each listed supported adapter has automated tests and a real hardware/browser validation record; Open Control opens the same-origin workspace; only server-advertised capabilities are exposed; session authorization, consent, audit and revoke work end-to-end; and unsupported platforms are clearly identified without false full-control claims.


## Implementation snapshot (2026-11-30)

The first vertical slice is now present on the feature branch:

- Devices cards expose an **Open Control** workspace for all registered profiles.
- Platform administrators can provision device profiles for a selected Keycloak subject; ordinary users can only register devices under their own verified identity.
- The gateway provides owner/share-checked capability discovery and job submission/result routes.
- The workspace can run the executor's existing named diagnostic allowlist and poll the result.
- An experimental Manifest V3 extension now provides user-opt-in active-tab capture, tab inventory, selector-based click/typing and HTTP(S)-only navigation for Chrome/Edge and experimentally Brave/Opera when installed locally and configured with `VITE_SHOPNOLTD_BROWSER_EXTENSION_ID`.
- The extension now supports an owner-paired outbound WebSocket agent and a Redis-backed cross-device browser session relay. Device tokens are hash-stored; viewer tickets are single-use and expire after 60 seconds; WSS subprotocols keep credentials out of request URLs. Admins and explicitly shared users can discover and view owner-consented sessions, and authorized users can revoke them. Commands are type-allowlisted and remain gated by local extension opt-in and per-origin permissions. Firefox and Safari adapters are not implemented.
- Diagnostic operations are filtered by platform; Windows-specific WSL/Kubernetes operations are not offered to Linux, macOS or Android.
- Gateway source and the mounted Kubernetes ConfigMap source are synchronized in the branch.
- Gateway unit tests cover owner access, unauthorized access, Android capability limits, allowlisted job submission and cross-device job-result isolation.

This is not yet the requested complete remote-control product. The live desktop screen action still launches the existing MeshCentral session separately; it is not embedded in the Shopnoltd page. Interactive terminal, file manager, process control, Android ADB/scrcpy relay, TV vendor adapters, Firefox/Safari adapters and iOS control are not implemented. The Redis-backed browser relay is implemented in code but has not yet been verified against the live Redis service or a real second browser/device. The feature branch has not been deployed to production, and hardware/browser end-to-end verification is pending.


### Browser broker implementation update (2026-11-30)

- Gateway uses a dedicated password-protected Redis broker in shopno-tools with a persistent AOF PVC, no egress and ingress limited to the remote-device gateway. The shared application Redis is not used for browser session payloads.
- The device owner alone may pair the local Chrome/Edge extension as the device agent. Platform admins and users with an explicit device share may list sessions, request a single-use viewer ticket, and view the remote browser.
- Device agent credentials are random, time-limited and hash-stored. Viewer tickets are single-use with a 60-second TTL. Credentials are carried in WebSocket subprotocols rather than URL query parameters.
- Relay messages are limited to explicit browser command/event types and a 5 MiB message cap. A 30-day audit stream stores actor, direction, command/event type, request ID and timestamp only—not screenshots, typed text or page contents. The extension still requires visible opt-in and per-origin host permission before it will act.
- Redis broker failure returns a service-unavailable response; no in-memory fallback is used. A Kubernetes Secret named remote-device-session-broker-secret must be provisioned out of band before deployment. Production broker connectivity, extension installation, real remote session, revoke behavior and hardware/browser E2E remain release gates.


### Android ADB bridge implementation update (2026-11-30)

- Added an experimental Windows/Linux-hosted ADB bridge that reuses the existing outbound executor HMAC enrollment, heartbeat and named-job protocol.
- The bridge requires an explicit owner-authorized ADB serial and confirms the transport is in the authorized device state before consuming a one-time enrollment token.
- Android capability allowlist now includes read-only device details, battery, network-interface and data-partition diagnostics. The Devices workspace labels these operations.
- Automated bridge tests cover fixed command allowlists, parsing, missing/unauthorized transport and explicit serial selection.
- This does not implement Android screen streaming, touch input, interactive shell or file transfer. Those remain disabled until a separate visible consent/session adapter is built and hardware-tested.
- The bridge is not enrolled against a production device yet; the owner must first create an Android device profile and generate its one-time enrollment token in the Devices page.
