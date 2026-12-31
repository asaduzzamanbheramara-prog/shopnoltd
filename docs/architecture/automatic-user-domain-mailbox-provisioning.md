# Automatic user subdomain and full mailbox provisioning

## Requirement

Every newly created Shopnoltd account must receive, without visiting a separate settings page:

1. One unique personal subdomain under the configured Shopnoltd parent zone.
2. One full email mailbox with a working login and inbox.
3. A visible provisioning status and safe retry behavior if either downstream service is temporarily unavailable.

This document records the source audit and implementation safety gates. It does not claim that provisioning is implemented or that live infrastructure is ready.

## Source audit findings

- `platform/freedomain-service/app/api/domains.py` contains `provision_for_user`, which can idempotently provision a free subdomain, and `GET /me` calls it lazily. `platform/oauth-service/app/core/provisioning_worker.py` now invokes the internal FreeDomain endpoint for subdomain jobs, but the worker is disabled by default and requires a shared high-entropy internal key configured through Kubernetes secret management.
- `platform/freedomain-service/app/backfill_existing_users.py` exists for existing Keycloak users, but it is an operational backfill and must not run automatically during Argo sync. It now requires `BACKFILL_CONFIRM=true` before any schema or data operation; disabled users are excluded unless explicitly opted in. Run it only after a reviewed dry-run, verified backup, and explicit operator approval.
- `platform/oauth-service/app/api/users.py` enqueues unique `subdomain` and `mailbox` outbox jobs for user mirrors and administrator-created accounts. The database model constrains resource/status values and non-negative attempt counts. The background worker processes only subdomain jobs; mailbox jobs remain pending until a safe activation/reset flow and verified mail provider are available. Enqueueing never proves that a provider resource exists.
- `platform/mail-service/app/api/mailboxes.py` now generates a cryptographically random provider password, never returns it, checks Mailcow's application-level JSON result, rolls back the local session on provider errors, and only marks the local mailbox active after provider success. Focused mocked tests cover these paths. The endpoint still requires administrator authorization and is not a complete self-service activation flow.
- `platform/mail-service/app/core/config.py` defaults the Mailcow API URL to an empty string and retains a non-usable placeholder API key. The Kubernetes mail-service ConfigMap configures `MAIL_PROVIDER=smtp` with the Brevo SMTP relay and explicitly disables mailbox activation; this does not provide hosted mailbox provisioning.
- The checked-in mail-server manifest uses `mailu/postfix:2.0`, while Roundcube expects an IMAP server on 993 and SMTP submission on 587. The source manifest does not demonstrate a complete, correctly wired IMAP mailbox backend. The mail-server manifest is also in a separate legacy path/namespace from `k8s/services/mail`.
- The current `k8s/services/mail/kustomization.yaml` includes the mail API and Roundcube resources, but no Mailu/Postfix/Dovecot mail-server workload or service. `roundcube-deployment.yaml` points to `mail-server.shopno-mail.svc.cluster.local:993` for IMAP and port 587 for SMTP, while `configmap.yaml` only declares Brevo SMTP relay settings for the mail API. Therefore the checked-in current mail stack does not prove that the Roundcube IMAP/SMTP endpoints exist or that messages can be received and persisted. This is a repository-manifest finding, not a claim about live cluster state.

## Required architecture

1. **Canonical identity:** use the internal canonical user ID for ownership and persist the Keycloak subject separately. Do not assume JWT `sub`, internal user ID, and email local-part are interchangeable.
2. **Idempotent provisioning record/outbox:** create durable provisioning jobs keyed by canonical user ID and resource type (subdomain/mailbox). Unique constraints prevent duplicates. Retry transient errors with bounded backoff and expose `pending/active/failed` status.
3. **Subdomain:** derive a normalized label from the verified account username, enforce reserved-name rules and uniqueness, and provision through the existing FreeDomain service. Do not mark active until the DNS/wildcard-routing policy has been verified.
4. **Mailbox provider:** choose and configure a supported full mail stack (or verified Mailcow deployment) with SMTP submission, IMAP, mailbox storage, TLS, quota enforcement, and per-user mailbox administration. Do not treat an SMTP relay as a mailbox server.
5. **Credentials:** never use a shared/default password. Generate a one-time activation/reset flow or random credential delivered through a verified channel; store only provider-required secrets and never log passwords or tokens.
6. **Provider consistency:** use idempotency/provider lookup and reconciliation so a retry after a timeout does not create duplicate mailboxes. Do not swallow provider errors or report a mailbox as active before provider confirmation.
7. **Authorization:** user-facing endpoints may only read the authenticated user's own subdomain/mailbox; administrative provisioning credentials stay server-side.
8. **Existing users:** provide a dry-run report and controlled backfill with per-user outcomes; do not automatically run a backfill from application startup.
9. **Observability:** log correlation IDs, canonical user ID, resource type, attempt count, and sanitized provider status; never log message contents, passwords, or access tokens.

## Acceptance tests

- New account produces exactly one subdomain and exactly one mailbox.
- Repeated login, duplicate events, concurrent requests, and retries do not create duplicates.
- Username collisions/reserved labels produce a unique safe label.
- DNS or mail-provider outage leaves the account intact and provisioning visibly pending/failed with retry capability.
- Provider rejection/timeout is not reported as success.
- Mailbox password/activation credentials are never hard-coded, returned in ordinary API responses, or written to logs.
- A user cannot inspect or manage another user's mailbox or domain.
- Existing users can be backfilled in dry-run mode first; conflicts are reported and not overwritten.
- Integration test proves actual IMAP login and inbox persistence against the selected mail provider, plus outbound SMTP and inbound delivery where the hosting/network provider supports them.

## Release blockers

- Confirm the actual live mail stack, namespace/service endpoints, TLS, storage, DNS MX/SPF/DKIM/DMARC, and inbound port 25 reachability.
- Confirm the mail provider API and provision a proper secret using the cluster's secret-management process; do not commit API keys.
- Verify and test the existing subdomain worker's retry/backoff behavior, safe job claiming, provider idempotency, and sanitized status/error reporting; configure its internal secret through the approved secret-management process before enabling it.
- Design a verified mailbox activation/password-reset path; the random provider password is intentionally not returned to the caller.
- Verify the configured Mailcow response contract and configure real provider credentials through secret management. The checked-in API key remains a placeholder.
- Add end-to-end account-to-domain/mailbox tests, including actual IMAP persistence and SMTP/inbound delivery, before claiming full provisioning.
- No migrations, backfills, merge, or deployment are authorized by this change.


## Current implementation status (Oct 23, 2026)

- Implemented and unit-tested: idempotent outbox enqueue for normal mirrored users and administrator-created accounts; unique resource constraint; constrained outbox state values; secure provider password generation; Mailcow JSON success validation; rollback/sanitized failures; focused CI regression tests.
- Implemented: authenticated `GET /api/v1/users/me/provisioning` returns the caller's own queued job states and sanitized failure messaging; it does not trigger provider operations or expose raw provider errors.
- Implemented after the initial outbox foundation: a bounded-attempt subdomain reconciliation loop, internal provisioning endpoint, and per-user provisioning status endpoint. The worker is disabled by default and only processes subdomain jobs. Still not implemented/verified: retry backoff, user-triggered retry endpoint, mailbox job processing, verified credential activation/reset flow, live provider configuration, verified full mailbox server, and DNS/mail delivery integration tests.
- The available provisioning tests are mock/unit-level; they do not establish live provider connectivity. Do not run backfills or enable the worker until secret wiring, provider reachability, retry behavior, and release checks have been verified.

## Mail-domain provider result hardening (Oct 15, 2026)

- `platform/mail-service/app/api/domains.py` no longer ignores Mailcow failures when adding a domain. The local domain row starts inactive and becomes active only after Mailcow returns a non-empty list where every result has `type: success`.
- Provider exceptions, malformed/empty responses, and application-level failures roll back the local database session and return a generic HTTP 502; provider response details are not returned to callers.
- Added mocked regression tests in `platform/mail-service/tests/test_mail_domains_provisioning.py` and included them in the Provisioning Regression Tests workflow.
- This fixes a false-success path in the admin domain API. It does not implement the outbox worker, create a self-service mailbox activation flow, or establish that the configured Mailcow provider is live and working.


## Follow-up worker implementation (Oct 15, 2026; status rechecked Oct 23, 2026)

- Added an OAuth background reconciler for **subdomain jobs only**. It claims work using PostgreSQL row locks with `SKIP LOCKED`, reclaims stale processing leases, increments attempts, caps attempts at eight, and only marks a job active after an explicit successful response from the FreeDomain service. Provider/network details and response bodies are not stored in job errors.
- Added `POST /api/v1/domains/internal/provision` as an internal-only endpoint guarded by a dedicated `X-Account-Provisioning-Key` secret with constant-time comparison. It fails closed if the key is unset and delegates to the existing idempotent domain provisioner.
- The OAuth worker is **disabled by default** (`ACCOUNT_PROVISIONING_WORKER_ENABLED=false`). To enable domain jobs, operators must provision the same high-entropy `ACCOUNT_PROVISIONING_INTERNAL_KEY` into the OAuth service and FreeDomain service secrets in their respective namespaces, verify internal service DNS/network policy, then explicitly enable the worker. Do not commit the secret or reuse the DNS provider key.
- Mailbox jobs are deliberately not consumed by this worker. The mailbox activation/reset and verified full mail-server gaps remain; leaving them pending is safer than creating a mailbox with an inaccessible random password or falsely marking it active.
- Added focused tests for the worker's explicit provider-confirmation contract. This change has not been deployed, and live DNS/mail delivery has not been verified. Keep release status blocked until the secret configuration, service tests, CI, and mailbox activation path are complete.



## Shopnoltd account email UI and current provider boundary (Dec 31, 2026)

- The authenticated web portal route `/mail-management` now reads the caller's mailbox list from `GET /api/v1/mailboxes/mine` on the Mail Service and independently reads the caller's provisioning jobs from `GET /api/v1/users/me/provisioning` through the unified API.
- The UI distinguishes an active mailbox from pending/failed provisioning and does not claim that an empty mailbox list means provisioning succeeded. It never displays mailbox passwords or provider credentials.
- The Mail Service ingress hostname in the checked-in Kubernetes manifest is `mail-api.shopnoltd.dpdns.org`; the portal allows a build-time `VITE_MAIL_API_URL` override. The corresponding DNS/tunnel route must be verified before production rollout.
- The Mailcow API URL now defaults to empty and the client fails closed unless both a valid explicit provider URL and a non-placeholder API key are configured. Brevo SMTP relay settings alone do not provide mailbox creation, IMAP, or inbox storage.
- The checked-in mail-server workload is Docker Mailserver (not Mailu) and the current admin mailbox bootstrap is static. It does not expose a verified, authenticated per-user provisioning API. Do not enable mailbox jobs against it by guessing a CLI/HTTP contract. The previously preferred Mailu direction also requires a complete, tested deployment (Postfix, Dovecot, persistent storage, TLS, quotas, and administration) before it can be treated as a production mailbox provider.
- Per-user email-domain DNS is a separate acceptance gate from subdomain allocation: a CNAME cannot coexist with MX/TXT records at the same owner name. Use a distinct mail namespace or explicit per-user DNS records with verified MX/SPF/DKIM/DMARC. Do not repurpose the existing free website CNAME or alter current email DNS as part of this UI change.
- This PR remains code-only. No mailbox worker was enabled, no credentials or DNS were changed, no existing mailboxes were reassigned, no backfill was run, and no production deployment was performed.


### Email-domain ownership work in PR #1346

- The Mail Service domain model now has nullable `owner_user_id` and an `is_free` entitlement flag. An additive startup migration adds these fields to existing installations without assigning, renaming, or deleting existing domain rows.
- A partial unique PostgreSQL index enforces at most one free email domain per user while allowing multiple paid domains.
- Authenticated users can list only domains explicitly assigned to their Keycloak subject through `GET /api/v1/domains/mine`. Administrators can assign ownership and mark a domain free/paid through `PATCH /api/v1/domains/{domain_id}/owner`; the API rejects a second free domain for the same user.
- The portal now displays assigned free/paid email domains alongside mailbox inventory and account provisioning status.
- This implements ownership, entitlement representation, admin assignment, and visibility—not automatic domain purchase/registration, DNS/MX/TXT provisioning, mailbox activation, or a provider integration. Existing rows remain unassigned until a reviewed admin mapping is performed. The new free-domain index does not grant free entitlements automatically.


### Admin allocation and mailbox entitlement UI (Dec 31, 2026)

- The portal adds a platform-admin-only `/admin/mail` console to map already-existing mail domains and mailboxes to Keycloak user subjects. It uses the unified API for the user directory and the Mail Service for domain/mailbox inventory and assignment.
- Domain and mailbox records each have a nullable owner and a free-entitlement flag. Partial unique indexes enforce at most one explicitly assigned free email domain and one explicitly assigned free mailbox per user. Paid entitlements can be assigned separately.
- The admin console is intentionally an assignment tool, not a mailbox creation or DNS console. It does not register domains, alter MX/SPF/DKIM/DMARC, create provider accounts, or enable user credentials.
- Mailbox creation now has an additional fail-closed gate: `MAILBOX_ACTIVATION_ENABLED` defaults to `false`, and Mailcow provisioning returns HTTP 503 before database/provider mutation until a verified owner password activation/reset workflow has actually been implemented and tested. Do not enable this flag merely because Mailcow API credentials exist. Newly created provider mailboxes are held inactive with `pending_activation` status. Provider creation is not equivalent to verified owner activation; the random initial credential is not exposed. A verified password activation/reset flow remains a release blocker.
- Mailbox owner IDs are included in the admin inventory response so the console can show existing assignments. The admin role check recognizes the platform `platform_admin` realm role while rejecting an unrelated client's `admin` role.
- Web UI API fallback now targets the existing unified Render API hostname rather than the unrelated legacy `shopnoltd.onrender.com` hostname. The mail API itself still uses the configured `VITE_MAIL_API_URL` or the existing tunnel hostname; moving this service off PC-1 requires a reachable cloud-hosted mail API and mail provider.


## Provider capability safety gate (2026-12-31)

The deployed mail-service ConfigMap currently declares `MAIL_PROVIDER=smtp` and
uses the Brevo SMTP relay. SMTP relay is an outbound delivery transport; it
does not provision IMAP mailboxes. The Mail Service therefore defaults
`MAIL_PROVIDER` to `smtp` and rejects mailbox creation with HTTP 503 unless
the operator explicitly configures `MAIL_PROVIDER=mailcow` and supplies a
verified Mailcow HTTPS API endpoint and API key. The rejection occurs before
a local mailbox row is added or a provider request is made. This prevents
false-positive mailbox provisioning while the production mail host and API
provider are being reconciled. The same capability gate applies to email-domain creation: SMTP-only configuration cannot register or activate a hosted mail domain. Both domain and mailbox creation return HTTP 503 before database writes or provider calls when the configured provider is SMTP-only. It does not change MX, DNS, existing mailbox
records, or user sessions. Do not switch the provider mode until the target
Mailcow service, API credentials, domain ownership, and mailbox activation
workflow have been verified.
