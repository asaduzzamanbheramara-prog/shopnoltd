# Shopnoltd Pay — Bangladesh payment adapter

## Branding and architecture

The customer-facing provider is **Shopnoltd Pay**. The Profess0rPay server is an isolated backend dependency and must never be exposed as the Shopnoltd brand, API credential, or customer-facing payment method. The existing Shopnoltd payment-service remains the only wallet and transaction ledger.

Flow:

1. Shopnoltd creates a pending BDT deposit transaction with its normal idempotency key.
2. The shopnoltd_pay adapter creates a hosted checkout on the separately deployed Shopnoltd-branded payment instance.
3. The provider returns to the Shopnoltd checkout completion page. Return navigation never credits a wallet.
4. The provider webhook is checked using its per-brand HMAC-SHA256 secret and a 300-second timestamp tolerance.
5. The adapter independently calls the provider's server-side verify endpoint. Only an exact completed status with a positive amount and BDT currency is passed to the existing transaction webhook processor.
6. The existing ledger performs amount/currency matching, event deduplication, row locking, and the single wallet credit.

No new wallet, payment ledger, transaction table, migration, or FX conversion is introduced.

## Runtime configuration

Configure these environment variables only after a separate, isolated Shopnoltd-branded instance has been provisioned and verified:

- PROFESS0RPAY_API_URL: HTTPS origin of the Shopnoltd-owned payment instance (no path or credentials).
- PROFESS0RPAY_API_KEY: server-side API key with only Create Payment and Verify Payment scopes.
- PROFESS0RPAY_WEBHOOK_SECRET: per-brand webhook signing secret, not the API key.
- PROFESS0RPAY_WEBHOOK_TOLERANCE_SECONDS: optional replay window; defaults to 300.
- PROFESS0RPAY_WEBHOOK_URL: Shopnoltd payment-service webhook URL.

The adapter is fail-closed and stays disabled while any required value is absent. Never commit credentials to Git, frontend bundles, workflow logs, or browser storage.

## Current capability boundary

- Customer deposits: BDT only.
- Checkout: hosted checkout returned by the isolated Shopnoltd-branded instance.
- Verification: signed webhook plus server-to-server verify call.
- Withdrawals, refunds, automated settlement, non-BDT currencies, and automatic SMS companion forwarding are not implemented by this adapter.
- Gateway display name is Shopnoltd Pay; no Profess0rPay brand is shown to Shopnoltd customers.
- No live provider credentials, account activation, DNS, or production deployment is included in this code change.

## Separate deployment and legal requirements

Do not install the PHP/MySQL application into the Shopnoltd web root, reuse the Shopnoltd core database, or deploy it directly onto the Cloudflare Pages/Neon stack. It requires its own compatible PHP runtime and MySQL/MariaDB database, isolated on a dedicated Shopnoltd-controlled subdomain and database.

The upstream project identifies itself as AGPL-3.0. Before operating a modified network-facing build, review and comply with applicable AGPL source-offer and notice obligations. Obtain a supported source/build and maintainer authorization where required.

The official Android Companion currently uses the upstream package identity and signing certificate; its current release source is described as private by its own security policy. Do not rebrand or redistribute that APK. A Shopnoltd-branded companion requires authorized source access or a separately developed app, with a fresh privacy/permission review. SMS permissions must be explicit, narrowly filtered to payment notifications, and must never forward personal messages or OTPs.

## Sandbox acceptance checklist

- [ ] Isolated instance is controlled by Shopnoltd and has its own database/backup.
- [ ] Shopnoltd brand, domain, logo, email templates, legal links, and return URLs are applied.
- [ ] API key and webhook signing secret are stored only in payment-service secrets.
- [ ] Sandbox create/verify flow succeeds for BDT.
- [ ] Forged, stale, duplicate, amount-mismatch, currency-mismatch, pending, failed, and cancelled webhooks do not credit the wallet.
- [ ] A valid completed event credits the correct tenant/user wallet exactly once.
- [ ] Refund and payout paths remain unavailable until independently implemented and tested.
- [ ] Production activation is separately approved.
