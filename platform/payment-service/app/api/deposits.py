import uuid
from decimal import Decimal
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from app.core.config import settings
from app.core.db import SessionLocal
from app.core.security import verify_token
from app.models.models import PaymentMethod, Transaction, TxStatus, TxType, Wallet
from app.providers.registry import get_provider, supports_deposit
from app.schemas.schemas import DepositIn, TxOut
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter()
bearer = HTTPBearer()


async def db():
    async with SessionLocal() as s:
        yield s


async def current_user(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    return await verify_token(creds.credentials)


async def recover_stripe_client_secret(tx: Transaction, s: AsyncSession) -> None:
    """Backfill a previously dropped Stripe client secret without exposing it in logs."""
    if (
        tx.method != PaymentMethod.stripe
        or tx.status != TxStatus.pending
        or not tx.external_id
        or (tx.meta or {}).get("_client_secret")
    ):
        return
    try:
        provider = get_provider(PaymentMethod.stripe)
        client_secret = await provider.get_client_secret(tx.external_id)
        if client_secret:
            tx.meta = {**(tx.meta or {}), "_client_secret": client_secret}
            await s.commit()
    except Exception:
        # A later owner retry can attempt recovery again; never expose provider errors.
        return



def transaction_return_url(return_url: str | None, transaction_id) -> str | None:
    """Bind the provider return URL to the persisted Shopnoltd transaction UUID."""
    if not return_url:
        return None
    parsed = urlparse(return_url)
    query = [(key, value) for key, value in parse_qsl(parsed.query, keep_blank_values=True) if key != "ref"]
    query.append(("ref", str(transaction_id)))
    return urlunparse(parsed._replace(query=urlencode(query)))


def tx_out(tx: Transaction) -> TxOut:
    meta = tx.meta or {}
    return TxOut(
        id=str(tx.id),
        type=tx.type,
        method=tx.method,
        status=tx.status,
        amount=float(tx.amount),
        fee=float(tx.fee),
        currency=tx.currency,
        reference=tx.external_id,
        created_at=tx.created_at.isoformat(),
        completed_at=tx.completed_at.isoformat() if tx.completed_at else None,
        redirect_url=meta.get("_redirect_url"),
        qr_code=meta.get("_qr_code"),
        address=meta.get("_address"),
        approval_url=meta.get("_approval_url"),
        client_secret=meta.get("_client_secret") if tx.status == TxStatus.pending else None,
    )


@router.post("", response_model=TxOut, status_code=201)
async def create_deposit(body: DepositIn, user=Depends(current_user), s: AsyncSession = Depends(db)):
    currency = body.currency.upper()
    tenant_id = user.get("tenant_id", "default")
    user_id = user["sub"]

    if body.amount < settings.min_deposit or body.amount > settings.max_deposit:
        raise HTTPException(400, "amount out of range")
    if body.return_url:
        parsed_return = urlparse(body.return_url)
        allowed_origin = urlparse(settings.customer_return_url_base)
        if (
            parsed_return.scheme != "https"
            or parsed_return.hostname != allowed_origin.hostname
            or parsed_return.port is not None
        ):
            raise HTTPException(400, "return_url must use the Shopnoltd customer website")
    try:
        provider = get_provider(body.method)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not supports_deposit(body.method, currency):
        raise HTTPException(400, f"Payment method '{body.method.value}' does not support deposits in {currency}")
    if hasattr(provider, "enabled") and not provider.enabled:
        raise HTTPException(503, f"Payment provider '{body.method.value}' is not configured")

    # Idempotency is enforced by a database uniqueness constraint. Return the
    # original transaction for retries instead of creating another provider
    # payment. This is intentionally checked before any external side effect.
    existing = await s.scalar(
        select(Transaction).where(
            Transaction.tenant_id == tenant_id,
            Transaction.user_id == user_id,
            Transaction.type == TxType.deposit,
            Transaction.idempotency_key == body.idempotency_key,
        )
    )
    if existing:
        if (
            existing.method != body.method
            or str(existing.currency).upper() != currency
            or Decimal(str(existing.amount)) != Decimal(str(body.amount))
        ):
            raise HTTPException(409, "deposit idempotency key was reused with a different payment")
        # A Stripe request can be safely retried with the same provider
        # idempotency key if the process stopped after the DB commit but before
        # saving the PaymentIntent ID/client secret. Other providers must not be
        # called again unless they have an explicit idempotency contract.
        if existing.external_id:
            await recover_stripe_client_secret(existing, s)
            return tx_out(existing)
        if existing.status != TxStatus.pending or body.method != PaymentMethod.stripe:
            return tx_out(existing)
        tx = existing
    else:
        res = await s.execute(
            select(Wallet).where(Wallet.user_id == user_id, Wallet.currency == currency)
        )
        w = res.scalar_one_or_none()
        if not w:
            w = Wallet(tenant_id=tenant_id, user_id=user_id, currency=currency, balance=0)
            s.add(w)
            await s.flush()

        tx = Transaction(
            tenant_id=tenant_id,
            user_id=user_id,
            wallet_id=w.id,
            type=TxType.deposit,
            method=body.method,
            status=TxStatus.pending,
            amount=body.amount,
            fee=0,
            currency=currency,
            idempotency_key=body.idempotency_key,
            meta=body.metadata or {},
        )
        s.add(tx)
        await s.flush()

        try:
            # Persist the transaction before crossing the external-provider
            # boundary. Stripe retries use the same idempotency key so a crash
            # cannot create a second PaymentIntent.
            await s.commit()
        except IntegrityError:
            await s.rollback()
            existing = await s.scalar(
                select(Transaction).where(
                    Transaction.tenant_id == tenant_id,
                    Transaction.user_id == user_id,
                    Transaction.type == TxType.deposit,
                    Transaction.idempotency_key == body.idempotency_key,
                )
            )
            if not existing:
                raise HTTPException(409, "deposit idempotency conflict")
            if (
                existing.method != body.method
                or str(existing.currency).upper() != currency
                or Decimal(str(existing.amount)) != Decimal(str(body.amount))
            ):
                raise HTTPException(409, "deposit idempotency key was reused with a different payment")
            if existing.external_id:
                await recover_stripe_client_secret(existing, s)
                return tx_out(existing)
            if existing.status != TxStatus.pending or body.method != PaymentMethod.stripe:
                return tx_out(existing)
            tx = existing

    try:
        metadata = body.metadata or {}
        out = await provider.create_deposit(
            tx,
            return_url=transaction_return_url(body.return_url, tx.id),
            idempotency_key=body.idempotency_key,
            customer_name=metadata.get("customer_name") or user.get("name") or user.get("preferred_username") or "Shopnoltd Customer",
            customer_email=metadata.get("customer_email") or user.get("email"),
            customer_phone=metadata.get("customer_phone") or metadata.get("phone") or user.get("phone"),
            customer_country=metadata.get("customer_country") or "Bangladesh",
            customer_address=metadata.get("customer_address"),
            customer_city=metadata.get("customer_city"),
            customer_postcode=metadata.get("customer_postcode"),
            description=metadata.get("description"),
        )
    except NotImplementedError as exc:
        tx.status = TxStatus.failed
        tx.meta = {**(tx.meta or {}), "_error": str(exc)}
        await s.commit()
        raise HTTPException(400, str(exc)) from exc
    except (ValueError, RuntimeError) as exc:
        tx.status = TxStatus.failed
        tx.meta = {**(tx.meta or {}), "_error": str(exc)}
        await s.commit()
        raise HTTPException(503, str(exc)) from exc
    except Exception as exc:
        if body.method == PaymentMethod.stripe:
            # The provider outcome may be unknown after a network interruption.
            # Keep the transaction retryable; Stripe's idempotency key prevents
            # creating a second PaymentIntent on the next request.
            tx.status = TxStatus.pending
            tx.meta = {
                **(tx.meta or {}),
                "_error": "payment provider outcome unknown; retry with the same idempotency key",
            }
            await s.commit()
            raise HTTPException(
                502,
                "payment provider outcome unknown; retry with the same idempotency key",
            ) from None
        tx.status = TxStatus.failed
        tx.meta = {**(tx.meta or {}), "_error": "payment provider request failed"}
        await s.commit()
        raise HTTPException(502, "payment provider request failed") from None

    if out.get("status") in {"failed", "unavailable"}:
        tx.status = TxStatus.failed
        tx.meta = {
            **(tx.meta or {}),
            "_error": out.get("note") or "Payment provider is unavailable",
        }
        await s.commit()
        raise HTTPException(503, out.get("note") or "Payment provider is unavailable")

    tx.external_id = out.get("external_id")
    tx.meta = {
        **(tx.meta or {}),
        **{key: out[key] for key in ("redirect_url", "qr_code", "address", "approval_url") if out.get(key)},
        **({"_client_secret": out["client_secret"]} if out.get("client_secret") else {}),
    }
    await s.commit()
    return tx_out(tx)


@router.get("/{tx_id}", response_model=TxOut)
async def get_deposit(tx_id: str, user=Depends(current_user), s: AsyncSession = Depends(db)):
    try:
        transaction_id = uuid.UUID(tx_id)
    except ValueError as exc:
        raise HTTPException(400, "invalid transaction id") from exc
    res = await s.execute(
        select(Transaction).where(
            Transaction.id == transaction_id,
            Transaction.tenant_id == user.get("tenant_id", "default"),
            Transaction.user_id == user["sub"],
        )
    )
    tx = res.scalar_one_or_none()
    if not tx:
        raise HTTPException(404, "tx not found")
    await recover_stripe_client_secret(tx, s)
    return tx_out(tx)
