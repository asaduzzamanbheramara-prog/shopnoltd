# Browser Profile Session Integration

## Current behavior

A device registered with platform `browser` is an authenticated browser-profile record only. It is not a native Shopnoltd executor and must never be shown as an executor that is waiting for a normal OS-agent pairing flow.

The current platform manifest intentionally declares:

- installer status: `presence_connector_candidate_requires_validation`
- browser session capability: `presence_only_candidate_requires_validation`
- native agent: `not_applicable`

A presence-only Chrome extension and authenticated browser-session transport now exist as an unverified candidate. No remote browser-control API exists. The `/api/connect/{device_id}` route is a MeshCentral desktop connection and must not be reused for browser profiles.

## Security boundary

A future browser integration must be separate from the native Windows/Linux/macOS executor and must:

1. Authenticate the Shopnoltd user through the existing gateway and derive ownership from the verified identity.
2. Bind every browser session to one owner and one registered browser-profile device.
3. Use short-lived, single-use pairing grants over HTTPS; never place credentials or grants in URLs, extension source, local storage, logs, or repository files.
4. Request explicit browser permissions and show a clear local consent indicator before any browser interaction.
5. Expose only a narrow, audited browser-session capability set. It must not inherit host shell, filesystem, screen-control, or arbitrary command capabilities from the native executor.
6. Support revocation, expiry, logout cleanup, and negative tests for cross-user access.
7. Keep browser-session connection state distinct from native executor heartbeat and MeshCentral state.

## Release gates

Do not advertise Browser Profile as connected until an implemented extension/session transport has passed:

- user and device ownership isolation tests;
- pairing expiry, single-use, replay, and revocation tests;
- extension permission and explicit-consent tests;
- authenticated session reconnect and logout tests;
- negative tests proving browser profiles cannot call native executor or MeshCentral control routes;
- end-to-end tests on supported Chrome/Edge and Firefox versions.

Until those gates pass, the UI must label the extension connection as a candidate and must not imply that it can control tabs or pair to a Windows executor. Do not offer native Auto Connect for Browser profiles.


## Presence-only connector MVP (candidate)

The repository now contains a Chrome Manifest V3 extension at `browser-extension/` and isolated browser-session API routes. This first phase establishes device-bound presence only; it does **not** read or control tabs, page content, downloads, files, or the host.

### Pairing and lifecycle

1. The signed-in owner creates a Browser Profile and chooses **Pair Browser Extension** in My Devices.
2. The gateway creates a random one-time pairing code valid for 10 minutes. Only its SHA-256 hash is stored in the registry.
3. The user loads the extension unpacked from `platform/remote-device/browser-extension`, then enters the Device ID and pairing code in the extension popup.
4. The extension exchanges the code over HTTPS. The registry consumes it once and returns a random session token; only the token hash is stored server-side.
5. The owner chooses a 12-hour fixed session or **Unlimited (renewable)**. Renewable mode extends a 12-hour rolling lease on each authenticated heartbeat; it remains active while the extension is running and checking in, and expires 12 hours after the last heartbeat.
6. The extension stores its session token in extension-local storage and sends a heartbeat once per minute. The server returns the updated lease expiry; the extension refreshes its local expiry from that response.
7. The owner can revoke the server-side session from My Devices at any time. Revocation invalidates the stored token hash.

### API boundary

- `POST /api/devices/{device_id}/browser-session/pairing`: owner-authenticated one-time code creation.
- `POST /api/browser-session/consume`: one-time code exchange; no account bearer token accepted.
- `POST /api/browser-session/heartbeat`: extension session bearer only; forwarded to the registry only on this route.
- `GET /api/devices/{device_id}/browser-session`: owner-authenticated status.
- `DELETE /api/devices/{device_id}/browser-session`: owner-authenticated server-side revocation.

The extension requests only `storage` and `alarms`, with host access limited to `devices.shopnoltd.dpdns.org`. It does not request `tabs`, `activeTab`, scripting, downloads, or host permissions. This MVP is a connection/presence proof, not a remote browser-control agent. Do not describe it as remote control or grant additional permissions without a separate threat model, explicit consent design, and security review.

### Local development install

On Chromium-based browsers, open the Extensions page, enable Developer mode, choose **Load unpacked**, and select the `platform/remote-device/browser-extension` folder. This source-based development install is not a signed Web Store release. Validate pairing, heartbeat, expiry, and revocation against a non-production test account before enabling the feature in production.
