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
- `platform/mail-service/app/core/config.py` defaults to a Mailcow API URL and placeholder API key. The Kubernetes mail-service ConfigMap currently configures Brevo SMTP relay only.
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


## Live PC-1 mail infrastructure verification (2026-12-31)

The following is a point-in-time observation of the running Shopnoltd k3s cluster, not a guarantee of external mail delivery:

- The live mail namespace is `shopno-mail`. Deployments `mail-server`, `mail-service`, and `roundcube` were each observed available at 1/1 replicas.
- The live mail host is Docker Mailserver `ghcr.io/docker-mailserver/docker-mailserver:15.1.0`; it is not the legacy Mailu manifest described in older repository text. The live mail API and Roundcube are separate workloads.
- The live DMS account list contained only the static `admin@shopnoltd.dpdns.org` mailbox during this inspection. No per-user mailbox creation or activation was verified.
- The live DMS configuration reported `SSL_TYPE=self-signed`. Treat public SMTP/IMAP TLS as unverified until a publicly trusted certificate is installed and hostname validation succeeds.
- Public HTTP checks returned 200 for `https://webmail.shopnoltd.dpdns.org`, `https://mail-api.shopnoltd.dpdns.org/healthz`, and `https://api.shopnoltd.dpdns.org/healthz`. These checks prove HTTP endpoint reachability only; they do not prove IMAP login, SMTP submission, inbound delivery, or inbox persistence.
- The observed MX records for `shopnoltd.dpdns.org` still point to Cloudflare Email Routing, not the DMS host. Existing SPF includes Cloudflare and Brevo; DMARC is currently `p=none`. No DNS, MX, SPF, DKIM, or DMARC changes were made.
- DMS has persistent mail storage claims, but the existence of storage and a running pod does not establish that user mailboxes are provisioned or externally reachable.
- The current DMS setup CLI supports account management, but do not expose cluster-wide `pods/exec`, write the DMS account database directly, or pass plaintext passwords as command-line arguments to the web API. A narrowly scoped provisioning bridge must be designed and tested against DMS locking/change-detection behavior before it is used.

### Release decision

Keep per-user mailbox activation and mailbox outbox processing disabled. Preserve the current admin mailbox and existing DNS/routing. Before enabling user provisioning, implement a least-privilege DMS-local provisioning helper, secure one-time owner password activation/reset, public TLS, quota enforcement, retry/reconciliation, and audit logging. Then test a disposable mailbox end-to-end: IMAP authentication and persisted inbox, authenticated SMTP submission, inbound delivery through the intended MX, and deletion/rollback. Only after those checks should a reviewed DNS cutover and production rollout be considered.

This verification did not change the cluster, credentials, mail data, DNS, user sessions, or production configuration.


### DMS provisioning helper and concurrency inspection (2026-12-31)

A read-only inspection inside the live DMS 15.1.0 container confirmed:

- The supported setup email add path calls the bundled account-management helper, which validates the address, refuses an existing account, hashes the password with Dovecot's SHA512-CRYPT, and writes through DMS's database helper. The changedetector subsequently regenerates account configuration and reloads Postfix/Dovecot. Continue to use this supported CLI; do not implement a parallel hash format or edit the account file directly.
- The account database helper performs in-place sedfile --strict -i updates. The inspected _create_lock helper is used by the changedetector while it handles/reloads configuration; the account write helper itself does not acquire that changedetector lock. Therefore do not allow concurrent mailbox mutations. A future bridge must serialize all create/update/delete/quota operations with its own durable single-flight lock and reconcile the account list after ambiguous timeouts before retrying.
- The CLI can prompt for a password without placing it in argv. Never pass a mailbox password as a command argument, include it in process output, or log it. The existing static-admin init container currently expands its secret-backed password into the setup email add command argument; treat this as a separate hardening item and replace it with a non-argv secret input mechanism during a reviewed manifest change.
- The live Deployment currently uses the Kubernetes default service account and the DMS main container runs as UID 0 with mail-server capabilities. No dedicated provisioning Role/RoleBinding was present in the namespace listing. Do not grant the mail API pods/exec access. Prefer a narrow in-pod helper boundary with strict address/domain validation, a bounded request protocol, no shell interpolation, and a queue/lock that serializes mutations.
- The inspection was read-only. No account, password, pod, PVC, DNS, or production configuration was changed.

Release gate: test concurrent requests, process crash during account-file update, delayed changedetector reconciliation, and timeout-after-write recovery using a disposable mailbox before enabling any mailbox outbox consumer.
