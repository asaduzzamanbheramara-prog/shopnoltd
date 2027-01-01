import json
import logging

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import fx
from app.fx import FXRateUnavailableError
from app.admin_control import router as admin_control_router
from app.database import Base, engine, get_db
from app.gateway_admin import is_effectively_live, list_gateway_status, set_gateway_enabled
from app.gateways import REGISTRY, get_gateway, payoneer_payouts
from app.ledger import InsufficientBalanceError, apply_ledger_entry
from app.models import AuditLog, Transaction, User, Wallet, WalletLedgerEntry
from app.security import require_internal_key

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("billing-engine")

app = FastAPI(
    title="Shopnoltd Billing Engine",
    description="Persistent multi-gateway payment platform (Stripe, PayPal, Razorpay, SSLCommerz, bKash, Nagad)",
    version="6.0.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://shopnoltd.dpdns.org",
        "https://www.shopnoltd.dpdns.org",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(admin_control_router)

@app.on_event("startup")
def startup():
    import time
    from sqlalchemy.exc import OperationalError

    max_attempts = 60
    delay_seconds = 2

    for attempt in range(1, max_attempts + 1):
        try:
            Base.metadata.create_all(bind=engine)
            logger.info(
                "Database initialized successfully on attempt %d/%d.",
                attempt,
                max_attempts,
            )
            return
        except OperationalError as exc:
            if attempt == max_attempts:
                logger.exception(
                    "Database initialization failed after %d attempts.",
                    max_attempts,
                )
                raise

            logger.warning(
                "Database unavailable during startup "
                "(attempt %d/%d); retrying in %ds: %s",
                attempt,
                max_attempts,
                delay_seconds,
                exc,
            )
            time.sleep(delay_seconds)

def log_action(db: Session, action: str, user_id: str | None, details: dict):
    db.add(AuditLog(action=action, user_id=user_id, details=json.dumps(details)))
    db.commit()

def get_or_create_user(db: Session, email: str) -> User:
    user = db.query(User).filter(User.email == email).first()
    if not user:
        user = User(email=email, keycloak_id=None, active=True)
        db.add(user)
        db.commit()
        db.refresh(user)
    # New/migrated identities always begin with a zero BDT wallet.
    # Existing non-zero wallets are never silently reset.
    get_or_create_wallet(db, user.id, "BDT")
    return user

def get_or_create_wallet(db: Session, user_id: str, currency: str) -> Wallet:
    wallet = db.query(Wallet).filter(Wallet.user_id == user_id, Wallet.currency == currency).first()
    if not wallet:
        wallet = Wallet(user_id=user_id, currency=currency, balance=0.0)
        db.add(wallet)
        db.commit()
        db.refresh(wallet)
    return wallet

@app.get("/health")
def health():
    return {"status": "ok", "service": "billing-engine", "version": "6.0.0"}

@app.get("/gateways")
def list_gateways(db: Session = Depends(get_db)):
    status = {s["name"]: s for s in list_gateway_status(db)}
    out = []
    for name, _gw in REGISTRY.items():
        s = status[name]
        out.append({
            "name": name,
            "live": s["effectively_live"],
            "credentials_configured": s["credentials_configured"],
            "admin_disabled": s["admin_disabled"],
            "currencies": {
                "stripe": ["USD", "EUR", "GBP", "AUD", "CAD", "SGD", "and more"],
                "paypal": ["USD", "EUR", "GBP", "AUD", "CAD"],
                "razorpay": ["INR", "USD"],
                "sslcommerz": ["BDT"],
                "bkash": ["BDT"],
                "nagad": ["BDT"],
                "crypto": ["BTC", "ETH", "USDT", "and ~200 more via NOWPayments"],
            }.get(name, []),
        })
    return {"gateways": out}

@app.get("/exchange-rates")
def exchange_rates():
    data = fx.get_rates()
    return {"base": "USD", "live": data["live"], "fetched_at": data.get("fetched_at"), "rates": data["rates"], "note": data.get("note")}

@app.get("/exchange-rates/convert")
def exchange_convert(amount: float, from_currency: str, to_currency: str):
    try:
        converted, rate = fx.convert_currency(amount, from_currency.upper(), to_currency.upper())
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except FXRateUnavailableError as e:
        raise HTTPException(503, str(e)) from e
    return {"amount": amount, "from": from_currency.upper(), "to": to_currency.upper(), "converted": converted, "rate": rate, "live": fx.get_rates()["live"], "fetched_at": fx.get_rates().get("fetched_at")}

class PayoneerPayoutRequest(BaseModel):
    payee_id: str
    amount: float
    currency: str
    description: str = "Shopnoltd payout"

@app.post("/payouts/payoneer", dependencies=[Depends(require_internal_key)])
def send_payoneer_payout(req: PayoneerPayoutRequest):
    return payoneer_payouts.send_payout(req.payee_id, req.amount, req.currency, req.description)

class CheckoutRequest(BaseModel):
    gateway: str
    amount: float = Field(gt=0, allow_inf_nan=False)
    currency: str
    customer_email: str
    reference: str | None = None
    customer_name: str | None = None
    customer_phone: str | None = None

@app.post("/checkout")
def create_checkout(req: CheckoutRequest, db: Session = Depends(get_db)):
    try:
        gw = get_gateway(req.gateway)
    except KeyError as e:
        raise HTTPException(400, str(e)) from e
    if gw.enabled and not is_effectively_live(db, req.gateway):
        raise HTTPException(503, f"Gateway '{req.gateway}' is currently disabled by an administrator.")
    user = get_or_create_user(db, req.customer_email)
    reference = req.reference or f"ord_{user.id}_{int(__import__('time').time())}"
    try:
        result = gw.create_payment(amount=req.amount, currency=req.currency, reference=reference, customer_email=req.customer_email, customer_name=req.customer_name, customer_phone=req.customer_phone)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except Exception as e:
        logger.exception("Gateway %s create_payment failed", req.gateway)
        raise HTTPException(502, f"{req.gateway} error: {e}") from e
    txn = Transaction(user_id=user.id, gateway=req.gateway, gateway_reference=result.get("gateway_reference"), amount=req.amount, currency=req.currency.upper(), status=result.get("status", "pending"), is_demo=result.get("is_demo", False), raw_response=json.dumps(result))
    db.add(txn)
    db.commit()
    db.refresh(txn)
    log_action(db, "checkout_created", user.id, {"gateway": req.gateway, "txn_id": txn.id})
    return {"transaction_id": txn.id, "gateway": req.gateway, "is_demo": result.get("is_demo", False), "status": txn.status, "redirect_url": result.get("redirect_url"), "gateway_reference": result.get("gateway_reference"), "note": result.get("note")}

def _complete_transaction(db: Session, gateway_reference: str, gateway: str, status: str, amount: float | None = None):
    txn = db.query(Transaction).filter(Transaction.gateway_reference == gateway_reference, Transaction.gateway == gateway).with_for_update().first()
    if not txn:
        logger.warning("Webhook for unknown transaction: %s/%s", gateway, gateway_reference)
        return None
    if txn.status == "completed":
        db.rollback()
        return txn
    if status == "completed" and (txn.is_demo or (amount is not None and abs(float(amount) - float(txn.amount)) > 0.01)):
        logger.error("Refused to credit %s/%s: demo payment or amount mismatch", gateway, gateway_reference)
        db.rollback()
        return None
    txn.status = status
    if status == "completed":
        apply_ledger_entry(db, txn.user_id, txn.currency, delta=txn.amount, entry_type="deposit", reason=f"Payment completed via {gateway}", reference=txn.id, allow_negative=True)
    db.commit()
    log_action(db, "webhook_processed", txn.user_id, {"gateway": gateway, "status": status})
    return txn

@app.post("/webhook/stripe")
async def stripe_webhook(request: Request, db: Session = Depends(get_db)):
    gw = get_gateway("stripe")
    payload = await request.body()
    try:
        event = gw.verify_webhook(payload, dict(request.headers))
    except Exception as e:
        raise HTTPException(400, f"Webhook verification failed: {e}") from e
    _complete_transaction(db, event["gateway_reference"], "stripe", event["status"], event.get("amount"))
    return {"received": True}

@app.post("/webhook/razorpay")
async def razorpay_webhook(request: Request, db: Session = Depends(get_db)):
    gw = get_gateway("razorpay")
    payload = await request.body()
    try:
        event = gw.verify_webhook(payload, dict(request.headers))
    except Exception as e:
        raise HTTPException(400, f"Webhook verification failed: {e}") from e
    _complete_transaction(db, event["gateway_reference"], "razorpay", event["status"], event.get("amount"))
    return {"received": True}

@app.get("/webhook/sslcommerz/success")
def sslcommerz_success(val_id: str, tran_id: str, db: Session = Depends(get_db)):
    gw = get_gateway("sslcommerz")
    data = gw.validate_transaction(val_id)
    if data.get("tran_id") != tran_id:
        raise HTTPException(400, "Validation does not match this transaction")
    status = "completed" if data.get("status") in ("VALID", "VALIDATED") else "failed"
    _complete_transaction(db, tran_id, "sslcommerz", status, float(data.get("amount", 0)) or None)
    return {"received": True, "status": status}

@app.get("/webhook/sslcommerz/fail")
@app.get("/webhook/sslcommerz/cancel")
def sslcommerz_fail_cancel(tran_id: str, db: Session = Depends(get_db)):
    _complete_transaction(db, tran_id, "sslcommerz", "failed")
    return {"received": True, "status": "failed"}

@app.get("/webhook/bkash/callback")
def bkash_callback(paymentID: str, status: str, db: Session = Depends(get_db)):
    if status != "success":
        _complete_transaction(db, paymentID, "bkash", "failed")
        return {"received": True, "status": "failed"}
    gw = get_gateway("bkash")
    data = gw.execute_payment(paymentID)
    ok = data.get("transactionStatus") == "Completed"
    _complete_transaction(db, paymentID, "bkash", "completed" if ok else "failed", float(data.get("amount", 0)) or None)
    return {"received": True, "status": "completed" if ok else "failed"}

@app.get("/webhook/nagad/callback")
def nagad_callback(payment_ref_id: str, status: str):
    # The redirect can be forged by anyone. Do not credit from it.
    logger.warning("Nagad callback awaiting verification: %s (%s)", payment_ref_id, status)
    return {"received": True, "status": "pending_verification"}

@app.post("/webhook/crypto")
async def crypto_webhook(request: Request, db: Session = Depends(get_db)):
    gw = get_gateway("crypto")
    payload = await request.body()
    try:
        event = gw.verify_webhook(payload, dict(request.headers))
    except Exception as e:
        raise HTTPException(400, f"Webhook verification failed: {e}") from e
    _complete_transaction(db, event["gateway_reference"], "crypto", event["status"], event.get("amount"))
    return {"received": True}

@app.get("/wallet/{email}")
def get_wallet(email: str, currency: str = "BDT", db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(404, "User not found")
    wallet = get_or_create_wallet(db, user.id, currency)
    return {"user_id": user.id, "currency": wallet.currency, "balance": wallet.balance}

class DeductRequest(BaseModel):
    email: str
    amount: float
    currency: str = "BDT"
    reason: str
    reference: str | None = None

@app.post("/wallet/deduct", dependencies=[Depends(require_internal_key)])
def deduct_wallet(req: DeductRequest, db: Session = Depends(get_db)):
    user = get_or_create_user(db, req.email)
    try:
        entry = apply_ledger_entry(db, user.id, req.currency.upper(), delta=-abs(req.amount), entry_type="deduction", reason=req.reason, reference=req.reference)
    except InsufficientBalanceError as e:
        raise HTTPException(402, str(e)) from e
    log_action(db, "wallet_deducted", user.id, {"amount": req.amount, "reason": req.reason})
    return {"balance_after": entry.balance_after, "ledger_entry_id": entry.id}

class FineRequest(BaseModel):
    email: str
    amount: float
    currency: str = "BDT"
    reason: str
    reference: str | None = None
    allow_negative_balance: bool = False

@app.post("/wallet/fine", dependencies=[Depends(require_internal_key)])
def fine_wallet(req: FineRequest, db: Session = Depends(get_db)):
    user = get_or_create_user(db, req.email)
    try:
        entry = apply_ledger_entry(db, user.id, req.currency.upper(), delta=-abs(req.amount), entry_type="fine", reason=req.reason, reference=req.reference, allow_negative=req.allow_negative_balance)
    except InsufficientBalanceError as e:
        raise HTTPException(402, str(e)) from e
    log_action(db, "wallet_fined", user.id, {"amount": req.amount, "reason": req.reason})
    return {"balance_after": entry.balance_after, "ledger_entry_id": entry.id}

class AdjustRequest(BaseModel):
    email: str
    amount: float
    currency: str = "BDT"
    reason: str

@app.post("/wallet/adjust", dependencies=[Depends(require_internal_key)])
def adjust_wallet(req: AdjustRequest, db: Session = Depends(get_db)):
    user = get_or_create_user(db, req.email)
    entry = apply_ledger_entry(db, user.id, req.currency.upper(), delta=req.amount, entry_type="adjustment_credit" if req.amount >= 0 else "adjustment_debit", reason=req.reason, allow_negative=True)
    log_action(db, "wallet_adjusted", user.id, {"amount": req.amount, "reason": req.reason})
    return {"balance_after": entry.balance_after, "ledger_entry_id": entry.id}

@app.get("/wallet/{email}/ledger")
def get_wallet_ledger(email: str, currency: str = "BDT", limit: int = 50, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(404, "User not found")
    entries = db.query(WalletLedgerEntry).filter(WalletLedgerEntry.user_id == user.id, WalletLedgerEntry.currency == currency.upper()).order_by(WalletLedgerEntry.created_at.desc()).limit(limit).all()
    return [{"id": e.id, "entry_type": e.entry_type, "amount": e.amount, "balance_after": e.balance_after, "reason": e.reason, "reference": e.reference, "created_at": e.created_at.isoformat()} for e in entries]

@app.get("/transactions/{email}")
def get_transactions(email: str, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(404, "User not found")
    txns = db.query(Transaction).filter(Transaction.user_id == user.id).order_by(Transaction.created_at.desc()).all()
    return [{"id": t.id, "gateway": t.gateway, "amount": t.amount, "currency": t.currency, "status": t.status, "is_demo": t.is_demo, "created_at": t.created_at.isoformat() if t.created_at else None} for t in txns]

class GatewayToggleRequest(BaseModel):
    enabled: bool
    note: str | None = None
    actor: str = "admin"

@app.post("/admin/gateways/{name}/toggle", dependencies=[Depends(require_internal_key)])
def toggle_gateway(name: str, req: GatewayToggleRequest, db: Session = Depends(get_db)):
    try:
        override = set_gateway_enabled(db, name, req.enabled, req.actor, req.note)
    except KeyError as e:
        raise HTTPException(400, str(e)) from e
    log_action(db, "gateway_toggled", req.actor, {"gateway": name, "enabled": req.enabled})
    return {"gateway": name, "admin_disabled": override.admin_disabled, "effectively_live": is_effectively_live(db, name)}

@app.get("/admin/gateways", dependencies=[Depends(require_internal_key)])
def admin_gateway_status(db: Session = Depends(get_db)):
    return {"gateways": list_gateway_status(db)}
