# Shopno Agent MCP bridge

Status: the read-only MCP route is mounted by the Agent service and its protected-resource metadata is publicly reachable. The canonical Streamable HTTP endpoint is `https://agent.shopnoltd.dpdns.org/mcp/`. OAuth-protected tool access still requires a dedicated Keycloak client/token with audience `shopno-agent-mcp` and scope `shopno-agent:read`; a public metadata response is not proof that token issuance or authenticated tool calls work.

This is the safe integration boundary for connecting the existing Shopno Agent to a remote MCP client. It deliberately does not expose the existing `/ws/ui` WebSocket as an unauthenticated proxy.

## Existing system facts

- The Shopno Agent UI authenticates to `wss://agent.shopnoltd.dpdns.org/ws/ui` with a Keycloak access token in the first WebSocket message.
- The agent validates the token signature, issuer, audience (`api-service`), expiry, and subject.
- The agent's task loop sends approval requests to the UI socket. Browser `open`, `click`, and `type` actions require a matching, one-time UI approval.
- The browser is isolated in the existing agent-browser service. The agent closes its browser session after each task.
- The MCP bridge currently exposes only the authenticated caller's own session status and service health. It does not start tasks or control browser actions.

## Target architecture

Remote MCP client -> HTTPS Streamable HTTP MCP endpoint -> Keycloak OAuth 2.1 -> MCP resource server -> internal Shopno Agent adapter -> existing agent task/approval machinery.

The MCP adapter must be a separate, least-privilege boundary. It must not accept browser cookies, a pasted Keycloak token, LiteLLM credentials, or a shared administrator token.

## Required security properties

1. OAuth 2.1 authorization-code flow with PKCE and refresh-token rotation; validate issuer, signature, expiry, audience/resource, and scopes on every request.
2. Bind every MCP session and task to the authenticated Keycloak `sub`; never accept a caller-supplied user ID.
3. Start with read-only tools only. Mark read-only tools with MCP `readOnlyHint`; do not publish browser click/type, shell, file-write, payment, admin, or arbitrary URL navigation tools in phase 1.
4. Treat all page text and screenshots as untrusted content. Enforce public-HTTP destination checks and block loopback, private, link-local, metadata, and cluster-internal destinations after DNS resolution and on redirects.
5. Browser mutations must use an approval record bound to the user, exact action and arguments, task ID, expiry, and a single-use nonce. A missing UI approver or expired approval fails closed.
6. Never forward raw access tokens into logs, task history, tool results, or model prompts. Redact authorization headers and sensitive query parameters.
7. Apply per-user rate limits, bounded task duration/output size, concurrency limits, audit events, and immediate token/session revocation.
8. Keep browser-control deployment disabled until OAuth client registration, Keycloak audience/scope mapping, ingress, NetworkPolicy, and end-to-end approval tests are complete.

## Implementation gates

- [ ] Register/authorize a dedicated public OAuth client using Authorization Code + PKCE and refresh tokens, without weakening existing clients.
- [ ] Configure Keycloak audience mapping so tokens for the dedicated client contain `shopno-agent-mcp` and the narrow `shopno-agent:read` scope; do not reuse generic OIDC `profile` or broaden the existing `api-service` audience.
- [x] Implement MCP Streamable HTTP with authenticated resource-server middleware.
- [x] Implement a per-user read-only status adapter. The authenticated subject selects only its own in-memory Agent state.
- [ ] Add approval hand-off that reuses the existing UI approval mechanism and fails closed when the UI is disconnected.
- [ ] Add SSRF tests including DNS rebinding, IPv4/IPv6 private ranges, redirects, and mixed DNS answers.
- [ ] Complete auth regression tests for wrong issuer/audience, expired/revoked tokens, missing scopes, subject mismatch, and cross-user access.
- [x] Mount the read-only MCP route on the existing Agent service and publish protected-resource metadata; retain existing single replica, resource limits, and NetworkPolicy.
- [ ] Verify authenticated MCP tool discovery and calls from an eligible ChatGPT workspace before enabling any write capability.

## Dedicated OAuth client activation

- The Agent deployment reads `MCP_ALLOWED_CLIENT_IDS` as a comma-separated list of exact Keycloak `azp` client IDs. An empty value denies every MCP token.
- Never add `shopnoltd-web` or `web-portal` to this allowlist. Provision a separate public OAuth client for MCP, use Authorization Code + PKCE (S256), and configure its audience `shopno-agent-mcp` plus scope `shopno-agent:read` only for that client.
- The Keycloak reconciliation removes the MCP audience mapper from the two general-purpose browser clients. It does not create or activate a dedicated MCP client automatically.
- Keep `MCP_ALLOWED_CLIENT_IDS` empty until the dedicated client is registered, its redirect URI is confirmed for the intended MCP consumer, and token issuance plus authenticated read-only MCP calls have been tested. Then set only that dedicated client ID in the deployment secret/config and roll out through the normal release process.

## ChatGPT availability

OpenAI's current Help Center lists custom MCP connections with full MCP support for ChatGPT Business and Enterprise/Edu. Pro can connect custom MCP servers with read/fetch permissions; full MCP write support is limited to eligible Business and Enterprise/Edu workspaces. Free is not listed among supported plans in that guide. This is a ChatGPT product entitlement, not something the Shopnoltd server can override. See the current [OpenAI Help Center guide](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt).

## Operational rule

Do not deploy this design by adding an unauthenticated proxy to the existing WebSocket. Do not change the existing Agent UI authentication, production secrets, payment services, or database state as part of this integration.


## User-facing ChatGPT Free workflow

The Agent Workspace button is labelled **Use alongside ChatGPT**. It opens ChatGPT and the Shopno Agent workspace in separate tabs and clearly explains the manual workflow: run the task in Shopno Agent, then copy its result into ChatGPT. This is not a live connection and does not imply that ChatGPT can invoke Shopno Agent tools.

ChatGPT Free cannot register a custom MCP server under OpenAI's currently documented plan eligibility. The Shopno Agent MCP endpoint remains available for compatible external MCP clients, subject to the dedicated Keycloak client, audience/scope mapping, and authenticated-call verification gates above. The UI must not copy an MCP URL into ChatGPT Free or claim that a connection has been established.
