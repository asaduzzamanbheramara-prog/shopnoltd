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
- Implement a transaction-scoped ledger posting primitive that accepts an already-validated FX snapshot and never commits the caller's session.
- Add database-backed tests for idempotent duplicate posting, tenant isolation, rollback atomicity, debit/credit pairs, same-currency USD valuation, missing/stale FX rejection and precision.
- Integrate one financial path at a time, beginning with a simple internal credit/debit path, then provider settlement, transfers/exchange and escrow. Add route-level tests before enabling any path.

## Status

- Migration 0010 schema CI passed on the current PR head.
- This audit does not enable USD billing or ledger writes.
- No production migration, deployment, wallet mutation or historical backfill was performed.

## Additional audit findings

- `api/admin.py` contains administrative transaction status/approval handling that mutates wallet balance and frozen amounts. This is a separate financial write boundary and must be included in ledger integration and audit logging.
- Domain registration and renewal call the payment-service billing charge before the registrar operation. If the registrar action fails after charge, the domain service explicitly requires a **manual admin refund**; it documents that there is no automated compensating-transfer path. This is a known refund gap, not a completed refund flow.
- `api/admin_tables.py` marks wallets and transactions read-only for generic table CRUD, which is a useful guardrail. Keep it read-only; do not use generic admin table writes to bypass ledger posting.
- The payment-service model defines a refund transaction type, but the audited API route inventory does not expose a dedicated general refund route. Do not infer that a refund path exists just because the enum exists.

These findings mean the initial route inventory is not complete until the admin approval/refund boundary and domain-service compensation are designed and tested.
