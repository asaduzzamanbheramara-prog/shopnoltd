# Agent Browser configuration

The authenticated Agent Workspace receives its configuration catalog over the existing Keycloak-authenticated WebSocket.

## Catalog

- Countries and country time zones: Babel/CLDR territory data plus the IANA timezone database.
- Languages/locales: Babel/CLDR locale identifiers.
- Currency: country-aware defaults are provided by the configuration catalog; users may explicitly override the currency.
- Browser engines: Chromium is the only enabled engine in the current worker. Firefox and WebKit are listed as unavailable until installed and health-checked.
- Operating systems and platforms: the catalog distinguishes the Linux worker from emulated/unregistered targets. A label never implies a physical device is connected.
- IP routes: direct worker egress is the only enabled route. Country/dedicated proxies and IP rotation remain disabled until a real provider endpoint is configured and its egress is independently verified.

## Runtime behavior

A user's selected country, locale, currency, and timezone are validated and applied to the next isolated Chromium context. Curated GPS coordinates may be applied for supported country defaults (currently United States/New York and Bangladesh/Dhaka); unsupported countries do not inherit another country's coordinates.

Locale, timezone, currency, and GPS emulation do not change the actual egress IP, provide a USA IP address, enable IP rotation, change the host operating system, or install another browser engine.

The UI stores a user's settings in that browser's local storage, scoped by the authenticated account subject. This is browser-local persistence only: it does not synchronize settings to another browser or device, and clearing site storage removes the local copy. The Agent Service also keeps the active per-user configuration in process memory; that runtime copy resets when the service restarts.

Browser contexts remain temporary and are closed after each task. Durable cross-device profiles are not implemented. They require an authenticated server-side API, strict account ownership checks, a confirmed canonical Neon database/schema, retention limits, encryption/key-management decisions, and account-isolation/concurrency tests. Access tokens, cookies, passwords, and browser session state must not be stored in the settings record.

## Defaults

- Country: United States (US)
- Locale: en_US
- Currency: USD
- Time zone: America/New_York
- GPS: curated New York coordinates for the US default
- IP route: direct worker egress (not a USA proxy)
- Browser engine: Chromium
- Operating system: Linux worker
- Platform: desktop
- Profile: isolated temporary session
- Mode: Auto (country selection selects the catalog default locale, currency, and timezone; unsupported infrastructure remains disabled)

Users may manually override supported country, locale, currency, timezone, and GPS settings. Selecting Bangladesh (BD) in Auto mode selects bn_BD / BDT / Asia/Dhaka and the curated Dhaka GPS coordinates. Curated GPS coordinates are currently available only for the US and Bangladesh; other countries default to geolocation disabled until the user enters coordinates manually.

## Safety

Unsupported IP routes, browser engines, operating systems, platforms, and persistent profiles are rejected by the service. No production database, payment data, or credentials are changed by this feature.
