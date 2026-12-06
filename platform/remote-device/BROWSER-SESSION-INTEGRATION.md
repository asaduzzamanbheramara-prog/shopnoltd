# Browser Profile Session Integration

## Current behavior

A device registered with platform `browser` is an authenticated browser-profile record only. It is not a native Shopnoltd executor and must never be shown as an executor that is waiting for a normal OS-agent pairing flow.

The current platform manifest intentionally declares:

- installer status: `profile_only_extension_not_implemented`
- browser session capability: `profile_only`
- native agent: `not_applicable`

There is no browser extension, authenticated browser-session transport, or browser-session control API in the current implementation. The `/api/connect/{device_id}` route is a MeshCentral desktop connection and must not be reused for browser profiles.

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

Until those gates pass, the UI must say **Profile only** and explain that browser extension/session control is not implemented. Do not offer Auto Connect or imply that the browser profile can be paired to a Windows executor.
