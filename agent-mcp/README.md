# Shopno Agent MCP bridge

Status: read-only MCP implementation added to the Agent source; not deployed. Runtime access remains disabled until Keycloak issues the dedicated audience (`shopno-agent-mcp`) and narrow `shopno-agent:read` scope.

This directory defines the safe integration boundary for connecting the existing Shopno Agent to ChatGPT through a remote MCP server. It deliberately does not expose the existing `/ws/ui` WebSocket as an unauthenticated proxy.

## Existing system facts

- The Shopno Agent UI authenticates to `wss://agent.shopnoltd.dpdns.org/ws/ui` with a Keycloak access token in the first WebSocket message.
- The agent validates the token signature, issuer, audience (`api-service`), expiry, and subject.
- The agent's task loop sends approval requests to the UI socket. Browser `open`, `click`, and `type` actions require a matching, one-time UI approval.
- The browser is isolated in the existing agent-browser service. The agent closes its browser session after each task.
- There is no existing MCP endpoint or supported REST API for starting/observing agent tasks.

## Target architecture

ChatGPT custom MCP app -> HTTPS Streamable HTTP MCP endpoint -> Keycloak OAuth 2.1 -> MCP resource server -> internal Shopno Agent adapter -> existing agent task/approval machinery.

The MCP adapter must be a separate, least-privilege boundary. It must not accept browser cookies, a pasted Keycloak token, LiteLLM credentials, or a shared administrator token.

## Required security properties

1. OAuth 2.1 authorization-code flow with PKCE and refresh-token rotation; validate issuer, signature, expiry, audience/resource, and scopes on every request.
2. Bind every MCP session and task to the authenticated Keycloak `sub`; never accept a caller-supplied user ID.
3. Start with read-only tools only. Mark read-only tools with MCP `readOnlyHint`; do not publish browser click/type, shell, file-write, payment, admin, or arbitrary URL navigation tools in phase 1.
4. Treat all page text and screenshots as untrusted content. Enforce public-HTTP destination checks and block loopback, private, link-local, metadata, and cluster-internal destinations after DNS resolution and on redirects.
5. Browser mutations must use an approval record bound to the user, exact action and arguments, task ID, expiry, and a single-use nonce. A missing UI approver or expired approval fails closed.
6. Never forward raw access tokens into logs, task history, tool results, or model prompts. Redact authorization headers and sensitive query parameters.
7. Apply per-user rate limits, bounded task duration/output size, concurrency limits, audit events, and immediate token/session revocation.
8. Keep deployment opt-in until OAuth client registration, Keycloak audience/scope mapping, ingress, NetworkPolicy, and end-to-end approval tests are complete.

## Implementation gates

- [ ] Confirm the Keycloak realm can register/authorize a dedicated public OAuth client using Authorization Code + PKCE and refresh tokens, without weakening existing clients.
- [ ] Add a dedicated audience (`shopno-agent-mcp`) and the narrow `shopno-agent:read` scope for the MCP resource server; do not reuse generic OIDC `profile` or broaden the existing `api-service` audience.
- [x] Implement MCP Streamable HTTP with authenticated resource-server middleware; CI protocol/auth tests are required before merge.
- [x] Implement a per-user read-only status adapter. The authenticated subject selects only its own in-memory Agent state.
- [ ] Add approval hand-off that reuses the existing UI approval mechanism and fails closed when the UI is disconnected.
- [ ] Add SSRF tests including DNS rebinding, IPv4/IPv6 private ranges, redirects, and mixed DNS answers.
- [ ] Complete auth regression tests for wrong issuer/audience, expired/revoked tokens, missing scopes, subject mismatch, and cross-user access.
- [ ] Add a dedicated deployment manifest, NetworkPolicy, health checks, and ingress only after the above tests pass.
- [ ] Verify the MCP endpoint and tools from an eligible ChatGPT workspace before enabling any write capability.

## ChatGPT availability

ChatGPT custom MCP server connections are currently documented for Business and Enterprise/Edu. Pro can connect custom MCP servers with read/fetch permissions; full write support is limited to eligible Business and Enterprise/Edu workspaces. Free does not currently have custom MCP server connection access. This is a ChatGPT product entitlement, not something the Shopnoltd server can override.

## Operational rule

Do not deploy this design by adding an unauthenticated proxy to the existing WebSocket. Do not change the existing Agent UI authentication, production secrets, payment services, or database state as part of this integration.
