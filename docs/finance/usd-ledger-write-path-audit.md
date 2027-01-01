# USD accounting ledger write-path audit

Audit baseline: payment-service routes on `main` at the time of the PR #1391 schema work.
This is a route and transaction-boundary inventory, not a claim that USD ledger
posting is implemented. No route behavior is changed by this document.

## Confirmed financial write paths

| Flow | Route module / entry point | Existing balance or state mutation | Posting boundary and idempotency |
|---|---|---|---|
| Card/provider deposit | `api/deposits.py:create_deposit` | Creates pending Transaction and may create a zero Wallet; does not credit the wallet at request time | Provider checkout setup commits pending state; credit belongs only after verified success in webhook |
| Provider webhook | `api/webhooks.py:webhook` | Locks Transaction and Wallet; on successful verified event marks completed and credits wallet | Transaction + wallet + webhook event commit in same DB session; provider event/order identity used for duplicate handling |
| Withdrawal | `api/withdrawals.py:create_withdrawal` | Locks wallet, creates withdrawal transaction, reserves/deducts available balance according to provider/approval path | DB commit after provider initiation; approval/settlement path requires separate audit before deciding final ledger event |
| User transfer | `api/transfers.py:internal_transfer` | Locks source/destination wallets and writes paired debit/credit Transactions | Re-checks idempotency after locks; both transaction rows commit together |
| Currency exchange | `api/exchanges.py:do_convert` | Locks both currency wallets, debits source and credits destination, writes paired Transactions | Uses exchange conversion result; idempotency checked before and after locks; both sides commit together |
| Direct MFS feed | `api/direct_mfs_feed.py:_credit_verified_feed` | Locks submission/intent and BDT wallet; credits wallet and creates completed Transaction | Verified feed path flushes then commits; duplicate submission handling is present |
| Manual/direct payment review | `api/direct_payments.py:verify_submission` | Locks submission and intent, creates completed Transaction and credits wallet | Transaction, wallet and review state commit together; duplicate/verified state checks present |
| Ad network wallet operation | `api/internal_ads.py:ad_wallet_operation` | Locks wallet; debits or credits based on operation and available balance | Creates completed Transaction and commits in same session; idempotency key checked |
| Affiliate settlement credit | `api/internal_affiliate.py:affiliate_wallet_credit` | Locks/creates wallet, credits balance, creates completed Transaction | Transaction and wallet credit commit together; idempotency key checked |
| Work escrow reserve | `api/work_escrow.py:reserve_work_budget` | Locks wallet and increases frozen amount; creates reservation Transaction | Reservation + frozen amount commit together; deterministic work-based idempotency key |
| Work escrow payout | `api/work_escrow.py:payout_from_work_escrow` | Locks participant wallets, reduces reserved/frozen amount and creates paired debit/credit Transactions | Idempotency rechecked after locks; paired entries commit together |
| Work escrow release | `api/work_escrow.py:release_unused_work_budget` | Locks creator wallet, releases remaining frozen amount and cancels reservation | Wallet + reservation state commit together |
| Admin approval | `api/admin.py:approve` | Locks transaction and wallet; withdrawal approval debits balance and releases frozen funds; deposit approval credits balance | Transaction status and wallet mutation commit together; must emit one ledger effect for the actual approval transition |
| Admin rejection | `api/admin.py:reject` | For withdrawals, locks wallet and releases frozen funds; marks transaction cancelled | Cancellation and unfreeze commit together; reservation release is not a settled debit or credit |
| Traffic campaign refund | `platform/ad-service/app/delivery.py:cancel_campaign` → internal ad-network wallet operation | Pauses delivery before external payment-service credit; refunds prepaid unspent campaign balance | Stable `traffic-refund:{campaign_id}` idempotency key; cross-service workflow has a deliberate retry/reconciliation boundary, not one DB transaction |
| Domain registration / renewal compensation | `platform/domain-service/app/api/registrars.py` | Payment-service charge occurs before registrar register/renew call | Registrar failure after charge currently requires manual admin refund; no automated compensating transfer is implemented |

## Important integration constraints

1. **Do not post on intent creation.** Deposits and direct payment intents are not settled money. Post only at the verified wallet-credit boundary.
2. **Ledger and balance must be atomic.** Each accounting ledger row must be inserted in the same SQLAlchemy transaction as the wallet/transaction mutation it represents. Never commit a ledger row separately.
3. **Use the existing idempotency identity.** Derive stable ledger idempotency keys from the financial operation and its debit/credit leg. A retry must return the prior result, not create a second ledger entry.
4. **Preserve native currency.** Each leg records the exact native amount/currency. Cross-currency exchange records both legs with one trusted transaction-time FX snapshot and a documented quote direction.
5. **Do not infer FX from display preferences.** Browser display currency and region are not a settlement quote. Cross-currency USD valuation must fail closed without a fresh trusted quote.
6. **Keep historical rows untouched.** Existing BDT and other wallet/transaction balances are not re-denominated. Nullable USD snapshots remain null until a legitimate new posting or a separately approved historical valuation process.
7. **Withdrawal needs a second boundary audit.** Request-time reservation, provider acceptance, admin approval, final settlement, failure and refund must not be conflated into one accounting event. Trace all status transitions before wiring ledger writes.
8. **Tenant scope is mandatory.** Ledger idempotency and lookup keys must include tenant and user/operation scope. Do not assume provider references are globally unique.
9. **Direct MFS feed currently hardcodes BDT.** Preserve that existing settlement currency; do not silently convert or reinterpret it as USD.
10. **Admin/back-office adjustments and refund paths require separate coverage.** Search and audit all remaining balance mutation sites before declaring the inventory complete.

## Next implementation sequence

- Complete a repository-wide search for every Wallet.balance / Wallet.frozen mutation, including admin, refund, backup/restore and provider-specific helpers.
- Define a fresh-FX quote contract with explicit base/quote direction, source, fetched-at, expiry and Decimal precision. Reject stale, missing, invalid or ambiguous quotes.
- Implement a transaction-scoped ledger posting primitive that accepts a trusted FX snapshot, validates freshness/precision, and never commits the caller's session.
- Add unit and database-backed tests for idempotent duplicate posting, tenant isolation, rollback atomicity, debit/credit pairs, same-currency USD valuation, missing/stale FX rejection and precision.
- Integrate one financial path at a time, beginning with a simple internal credit/debit path, then provider settlement, transfers/exchange and escrow. Add route-level tests before enabling any path.

## Status

- Migration 0010 schema CI passed on the prior schema-only PR head. The newly added ledger primitive and its tests are now included in the payment-service CI job; the latest workflow result must be checked before treating them as passed.
- The primitive adds a row and flushes only; it does not commit. Same-payload replays return the existing entry, changed-payload key reuse is rejected, and a concurrent unique-key race propagates so the caller can roll back the complete financial transaction.
- The primitive is not yet called by any wallet write path and therefore does not enable USD billing or ledger writes in production.
- No production migration, deployment, wallet mutation or historical backfill was performed.

## Additional audit findings

- Admin approval and rejection are distinct write boundaries. Approval may settle a withdrawal (balance debit plus frozen release) or approve a deposit (balance credit); rejection of a withdrawal only releases frozen funds. These transitions must be ledgered according to the actual financial effect, not merely because a status changed.
- Provider webhook success/failure handling also mutates both wallet balance and frozen funds. A successful withdrawal is a debit plus reservation release; a failed/cancelled withdrawal is reservation release only. Successful non-withdrawal events credit `amount - fee`. The webhook event, transaction status and wallet mutation share a commit boundary; ledger insertion must join that same transaction and use a stable per-leg idempotency identity.
- Traffic campaign cancellation is a cross-service refund. The ad service first durably pauses delivery, then calls payment-service with `traffic-refund:{campaign_id}`, and finally marks the campaign cancelled. A timeout can occur after payment-service has credited the wallet; retry safety therefore depends on preserving the exact amount and idempotency key. This is a saga/reconciliation boundary, not a single cross-database atomic transaction.
- Domain registration and renewal call the payment-service billing charge before the registrar operation. If the registrar action fails after charge, the domain service explicitly requires a **manual admin refund**; it documents that there is no automated compensating-transfer path. This is a known refund gap, not a completed refund flow.
- `api/admin_tables.py` marks wallets and transactions read-only for generic table CRUD, which is a useful guardrail. Keep it read-only; do not use generic admin table writes to bypass ledger posting.
- The payment-service model defines a refund transaction type, but the audited API route inventory does not expose a dedicated general refund route. Do not infer that a refund path exists just because the enum exists.
- The wallet mutation inventory confirmed direct balance writes in admin approval, exchange, transfer, provider webhook, ad-network internal operation, affiliate settlement, direct MFS feed, direct payment verification and work escrow payout. Frozen-fund writes also occur in withdrawal reservation, admin approval/rejection and escrow reserve/payout/release. Any future helper must cover all of these routes before it is treated as the single posting path.

The route inventory now includes the discovered admin and campaign refund boundaries. Automated compensation for registrar failures and a general refund endpoint remain unresolved and must be designed explicitly before claiming full refund coverage.
