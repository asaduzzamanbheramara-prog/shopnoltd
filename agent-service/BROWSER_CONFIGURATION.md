# Agent Browser configuration

The authenticated Agent Workspace receives its configuration catalog over the existing Keycloak-authenticated WebSocket.

## Catalog

- Countries and country time zones: Babel/CLDR territory data plus the IANA timezone database.
- Languages/locales: Babel/CLDR locale identifiers.
- Browser engines: Chromium is the only enabled engine in the current worker. Firefox and WebKit are listed as unavailable until installed and health-checked.
- Operating systems and platforms: the catalog distinguishes the Linux worker from emulated/unregistered targets. A label never implies a physical device is connected.
- IP routes: direct worker egress is the only enabled route. Country/dedicated proxies remain disabled until a real endpoint is configured and its egress is verified.

## Runtime behavior

A user's selected country, locale, and timezone are validated and applied to the next isolated Chromium context. Locale and timezone emulation do not change the actual egress IP, GPS location, host operating system, or browser engine.

Current settings are held in Agent Service memory and reset when the service restarts. Browser contexts remain temporary and are closed after each task. Persistent encrypted profiles require a separate Neon-backed storage/key-management implementation and are intentionally not represented as available.

## Defaults

- Country: Bangladesh (BD)
- Locale: bn_BD
- Time zone: Asia/Dhaka
- IP route: direct worker egress
- Browser engine: Chromium
- Operating system: Linux worker
- Platform: desktop
- Profile: isolated temporary session
- Mode: Auto (country selection picks a default locale/time zone; unavailable infrastructure remains disabled)

## Safety

Unsupported IP routes, browser engines, operating systems, platforms, and persistent profiles are rejected by the service. No production database, payment data, or credentials are changed by this feature.


## Browser extension origin allowlist

The Agent Service extension WebSocket accepts only explicitly configured extension IDs.
Set `EXTENSION_IDS` to a comma-separated list of the exact published Chrome/Edge extension IDs
(the current website integration expects `ljgfebpfnjjogghaglblhdkihblpcgja`; verify it against the signed release manifest before configuration). An unset or empty value intentionally denies all extension WebSocket connections.
Do not use a wildcard, optional allowlist, or a default that silently trusts every extension.
