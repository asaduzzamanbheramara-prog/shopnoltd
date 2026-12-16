# Shopno Agent WebSocket authentication hardening

- Browser extension WebSocket origins are accepted only when the exact Chrome extension ID is present in the explicit `EXTENSION_IDS` allowlist.
- An empty or malformed allowlist denies extension connections.
- Extension origins containing paths, queries, fragments, credentials, ports, or malformed IDs are rejected before accepting the WebSocket.
- Authenticated UI and extension sockets are capped by the earlier of the configured socket lifetime and the verified JWT `exp` claim.
- Missing, malformed, non-finite, or expired JWT expiry values fail closed.
- Keep `EXTENSION_IDS` aligned with the signed extension release manifest. Do not use wildcard origins or a permissive default.
- These checks do not implement the separate browser challenge/credential bridge. Website Auto Connect must remain disabled until that architecture is implemented and tested.
