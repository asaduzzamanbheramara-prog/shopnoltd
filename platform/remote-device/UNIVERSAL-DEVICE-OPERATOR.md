# Shopnoltd Universal Device Operator

## Product contract

Shopnoltd is one owner-authenticated operator across supported devices, operating systems, browser engines, and managed cloud services. It is **not** one universal remote-shell protocol. Every platform is connected through a platform-specific adapter that advertises a narrowly scoped capability set.

The canonical platform inventory is `platform-support.json`. Its `operator_contract` defines the common adapter and security contract; each platform entry remains the source of truth for implementation and capability status.

## Unified control plane

```text
Shopnoltd Dashboard / AI Operator
             |
       OIDC-authenticated API
             |
  Owner-scoped Device & Capability Registry
             |
     Policy / Consent / Audit Layer
             |
   +---------+-----------+-------------+
   |                     |             |
Desktop adapters     Mobile/TV       Browser adapters
Windows/Linux/macOS  Android/iOS/TV   Chromium/Gecko/WebKit
   |                     |             |
   +---------------------+-------------+
                         |
               Cloud service adapters
                 Render / other APIs
```

The shared control plane handles identity, ownership, device inventory, capability discovery, approval, job lifecycle, audit, and revocation. Platform adapters handle installation, OS-specific permissions, heartbeat, inventory, and execution. A browser profile is never treated as a native host executor.

## Supported target families

| Family | Targets | Current truthful boundary |
|---|---|---|
| Desktop | Windows, Linux/Ubuntu/WSL2, macOS | Existing executor paths are candidates pending version-specific end-to-end validation. Interactive desktop access remains a separate, explicitly installed MeshCentral capability. |
| Mobile | Android | Experimental Termux inventory/heartbeat/approved diagnostics; no screen capture or remote input today. |
| Mobile | iOS/iPadOS | Native agent not implemented; OS privacy and background-execution limits apply. |
| TV | Android/Google TV, Samsung Tizen, LG webOS, Roku | Platform adapters/apps not implemented; do not show Connect or remote-control actions. |
| Browser | Chrome, Edge, Brave, Opera, Vivaldi, Firefox, Safari | Browser presence connector is candidate-only. Cross-engine adapters require separate builds, permission review, and E2E validation. No live screen, tab control, or page interaction is implemented. |
| Cloud | Render services | Use owner-authorized provider API integrations, not a host agent or browser extension. Existing connected Render workspaces should be reused. |

A target in this table is a compatibility target, not a support promise. Only a specific version/architecture marked `supported_verified` after release gates may be advertised as supported.

## Common adapter contract

Each adapter implements or explicitly marks as unavailable:

1. `identify` — authoritative OS/runtime, version, architecture, and adapter version.
2. `enroll` — owner-authorized, short-lived, single-use grant bound to one device and platform.
3. `heartbeat` — authenticated outbound status with bounded lease.
4. `inventory` — minimum device metadata needed for management.
5. `capabilities` — machine-readable list of allowed actions and their status.
6. `execute_approved_action` — bounded, typed action only; never arbitrary command text.
7. `revoke` — immediate credential/session invalidation.

The dashboard renders actions from the device's advertised capabilities. It must not infer that a device can be controlled merely because its heartbeat is online.

## Capability levels

- **Inventory:** device identity and basic status.
- **Diagnostics:** fixed, read-only allowlist such as memory, disk, and health.
- **Interactive view:** live screen only where the OS and transport explicitly support it and the owner has consented.
- **Interactive control:** typed input or app/browser actions behind per-session consent, origin/app scope, action allowlists, and audit.
- **Cloud management:** provider API operations with provider-specific scopes and confirmation for destructive or externally visible changes.

Capabilities are independent. A device may be online for inventory but unavailable for screen view or control.

Capability identifiers are explicit: `screen_control` is available only through a separately installed and authorized interactive desktop transport; it is not implied by device registration, heartbeat, browser presence, or approved diagnostics.

## Security invariants

- Derive account ownership from the verified OIDC identity on every request; never trust a client-supplied owner ID.
- Keep credentials per device and per adapter. Never reuse browser session tokens as native executor credentials.
- Use HTTPS, short-lived single-use enrollment grants, replay protection, expiry, and revocation.
- Ask for explicit local consent before screen capture, input, page reading, or app control; show a persistent active-session indicator.
- Record actor, device, capability, action type, approval, result, and timestamp in the audit trail. Do not log secrets, page passwords, cookies, or raw credential fields.
- Browser and mobile adapters must not inherit host shell, filesystem, or native desktop control.
- Never request all-sites browser access by default. Scope extensions to the Shopnoltd origin and explicitly approved target origins.
- No arbitrary shell endpoint, hidden monitoring, covert screen capture, or cross-customer device access.
- Sensitive, destructive, financial, permission-changing, or externally visible actions require a fresh user confirmation.

## Delivery phases and release gates

### Phase A — common inventory contract
Normalize device identity, owner scope, platform/version/architecture, adapter version, heartbeat lease, and machine-readable capabilities. Test that unsupported capabilities remain unavailable.

### Phase B — universal enrollment
Add per-platform signed/pinned installers or native app distribution, secure pairing, reconnect, and revoke. Validate clean install, upgrade, reboot, expiry, replay rejection, and cross-account isolation on real devices.

### Phase C — interactive transports
Reuse the existing separately authorized desktop remote-control path where supported. Implement mobile, TV, and browser interactive transports independently; do not claim parity between platforms. Browser work must support Chromium MV3, Firefox WebExtensions, and Safari Web Extensions as separate adapters, each with its own permission model and E2E suite.

### Phase D — AI action broker
Convert natural-language requests into typed, capability-checked actions. Preview the plan, request approval where required, execute with bounded timeouts, provide cancel, and show the audit result.

### Required release gates for every adapter
- Correct platform/version/architecture identification.
- Owner and device isolation; no cross-tenant access.
- Pairing single-use, expiry, replay rejection, reconnect, logout cleanup, and revocation.
- Least-privilege permissions and explicit consent.
- Capability allowlist enforcement server-side, not only in the UI.
- Bounded execution, cancellation, audit, and safe failure behavior.
- Physical-device/browser end-to-end tests for every claimed supported version.
- No production support label until all applicable gates pass.

## Existing Shopnoltd resources

Reuse the existing Windows and Ubuntu/WSL2 executors, MeshCentral desktop path, Render integrations, Neon identity/device data, Cloudflare routing, and GitHub CI/CD. Do not create duplicate services or introduce a paid dependency just to implement the shared contract. This specification does not change production credentials, database data/schema, OAuth, DNS, payments, or device permissions.
