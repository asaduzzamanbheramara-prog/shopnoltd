import asyncio
import math
import os
import secrets
import threading
import time
from datetime import datetime

import httpx

import stripe
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool

from app_platform.api.security import verify_admin_token

from app_platform.api.state_store import PostgresStateStore, STATE_KEYS, serialize_state

app = FastAPI(
    title="Shopnoltd Complete Platform",
    description="Multi-currency payment platform with exchange",
    version="5.0.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==================== DATABASES ====================
wallets_db = {}
transactions_db = {}
users_db = {}
payment_methods_db = {}
audit_log_db = []
exchange_orders_db = {}
state_store = PostgresStateStore()
state_request_lock = asyncio.Lock()


@app.middleware("http")
async def persist_state_after_request(request: Request, call_next):
    """Refresh durable state per request and serialize every mutation safely."""
    # Probe endpoints must remain available even when the persistence schema is
    # missing or PostgreSQL is unavailable. They perform no state operations.
    if request.url.path in {"/health", "/readyz", "/api/admin/database-identity"}:
        return await call_next(request)

    is_mutation = request.method not in {"GET", "HEAD", "OPTIONS"}
    if is_mutation and not state_store.enabled:
        return JSONResponse(
            status_code=503,
            content={
                "detail": "Durable storage is not configured; write operations are disabled.",
                "code": "PERSISTENCE_UNAVAILABLE",
            },
        )

    def snapshot():
        return serialize_state(
            {
                "wallets": wallets_db,
                "transactions": transactions_db,
                "users": users_db,
                "payment_methods": payment_methods_db,
                "audit_log": audit_log_db,
                "exchange_orders": exchange_orders_db,
            }
        )

    def restore(state):
        wallets_db.clear()
        wallets_db.update(state["wallets"])
        transactions_db.clear()
        transactions_db.update(state["transactions"])
        users_db.clear()
        users_db.update(state["users"])
        payment_methods_db.clear()
        payment_methods_db.update(state["payment_methods"])
        audit_log_db[:] = state["audit_log"]
        exchange_orders_db.clear()
        exchange_orders_db.update(state["exchange_orders"])

    # This process-local async lock protects the shared dictionaries. The
    # PostgreSQL advisory lock below additionally coordinates other instances.
    async with state_request_lock:
        write_lock = None
        before = None
        if state_store.enabled:
            try:
                if is_mutation:
                    write_lock = await run_in_threadpool(state_store.acquire_write_lock)
                loaded = await run_in_threadpool(state_store.load, STATE_KEYS)
                wallets_db.clear()
                wallets_db.update(loaded.get("wallets") or {})
                transactions_db.clear()
                transactions_db.update(loaded.get("transactions") or {})
                users_db.clear()
                users_db.update(loaded.get("users") or {})
                payment_methods_db.clear()
                payment_methods_db.update(loaded.get("payment_methods") or {})
                audit_log_db[:] = loaded.get("audit_log") or []
                exchange_orders_db.clear()
                exchange_orders_db.update(loaded.get("exchange_orders") or {})
                before = snapshot()
            except Exception:
                if write_lock is not None:
                    try:
                        await run_in_threadpool(state_store.release_write_lock, write_lock)
                    except Exception:
                        pass
                return JSONResponse(
                    status_code=503,
                    content={
                        "detail": "Durable storage is unavailable; the request was not processed.",
                        "code": "PERSISTENCE_READ_FAILED",
                    },
                )

        try:
            response = await call_next(request)
            if state_store.enabled and is_mutation:
                if response.status_code < 400:
                    try:
                        state = snapshot()
                        await run_in_threadpool(state_store.save, state)
                    except Exception:
                        restore(before)
                        return JSONResponse(
                            status_code=503,
                            content={
                                "detail": "The operation was not saved; durable storage is unavailable.",
                                "code": "PERSISTENCE_WRITE_FAILED",
                            },
                        )
                else:
                    restore(before)
            return response
        except Exception:
            if before is not None:
                restore(before)
            raise
        finally:
            if write_lock is not None:
                try:
                    await run_in_threadpool(state_store.release_write_lock, write_lock)
                except Exception:
                    pass

@app.middleware("http")
async def require_admin_for_private_api(request: Request, call_next):
    """Protect all operational API routes; expose only non-sensitive read-only catalog data."""
    path = request.url.path
    if request.method == "OPTIONS":
        return await call_next(request)
    public_gets = {
        "/api/v1/ads/config",
        "/api/exchange/rates",
        "/api/exchange/popular",
        "/api/exchange/convert",
    }
    is_public_exchange_rate = path.startswith("/api/exchange/rate/")
    is_public_plan = path == "/api/billing/plans" or (
        path.startswith("/api/billing/plans/") and request.method == "GET"
    )
    if request.method == "GET" and (path in public_gets or is_public_exchange_rate or is_public_plan):
        return await call_next(request)

    if path.startswith("/api/"):
        authorization = request.headers.get("Authorization", "")
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            return JSONResponse(
                status_code=401,
                content={"detail": "Bearer token required"},
                headers={"WWW-Authenticate": "Bearer"},
            )
        try:
            await run_in_threadpool(verify_admin_token, token.strip())
        except HTTPException as exc:
            return JSONResponse(
                status_code=exc.status_code,
                content={"detail": exc.detail},
                headers=exc.headers or {},
            )
    return await call_next(request)




# ==================== PUBLIC AD POLICY CONFIG ====================
@app.get("/api/v1/ads/config")
def public_ad_config(domain: str):
    """Read the exact-host advertising policy without requiring an admin JWT.

    This endpoint exposes only the public delivery switches. Missing policy rows
    and missing policy tables fail closed, so a routing fix cannot enable ads.
    """
    import ipaddress
    import re

    raw_host = (domain or "").strip().rstrip(".")
    if (
        not raw_host
        or "://" in raw_host
        or "/" in raw_host
        or ":" in raw_host
        or "*" in raw_host
    ):
        raise HTTPException(422, "Enter a hostname only")
    try:
        hostname = raw_host.encode("idna").decode("ascii").lower()
    except UnicodeError:
        raise HTTPException(422, "Invalid hostname") from None
    if len(hostname) > 253 or "." not in hostname:
        raise HTTPException(422, "Enter a fully-qualified hostname")
    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        raise HTTPException(422, "IP addresses are not valid advertising hosts")
    if any(
        not label
        or len(label) > 63
        or not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", label)
        for label in hostname.split(".")
    ):
        raise HTTPException(422, "Invalid hostname")

    default_networks = {
        key: False for key in ("adsense", "adsterra", "monetag", "profiton")
    }
    default_placements = {
        key: False for key in ("home", "services", "blog", "feed", "downloads")
    }
    ads_database_url = os.getenv("ADS_DATABASE_URL", "").strip()
    if not ads_database_url:
        raise HTTPException(503, "Advertising policy database is not configured")

    try:
        import psycopg2

        with psycopg2.connect(ads_database_url, connect_timeout=8) as conn, conn.cursor() as cur:
            cur.execute("SELECT to_regclass('public.external_ad_policies')")
            if cur.fetchone()[0] is None:
                return {
                    "hostname": hostname,
                    "enabled": False,
                    "networks": default_networks,
                    "placements": default_placements,
                }
            cur.execute(
                """
                SELECT enabled, networks, placements
                FROM public.external_ad_policies
                WHERE hostname = %s
                """,
                (hostname,),
            )
            row = cur.fetchone()
    except Exception as exc:
        # Never return an enabled policy when PostgreSQL cannot be read.
        raise HTTPException(503, "Advertising policy storage is unavailable") from exc

    if row is None:
        return {
            "hostname": hostname,
            "enabled": False,
            "networks": default_networks,
            "placements": default_placements,
        }

    enabled, networks, placements = row
    return {
        "hostname": hostname,
        "enabled": bool(enabled),
        "networks": {
            key: bool((networks or {}).get(key, False))
            for key in default_networks
        },
        "placements": {
            key: bool((placements or {}).get(key, False))
            for key in default_placements
        },
    }


# ==================== EXCHANGE RATES (Updated) ====================
EXCHANGE_RATES = {
    "USD": 1.0,
    "EUR": 0.92,
    "GBP": 0.79,
    "BDT": 109.5,
    "INR": 83.2,
    "JPY": 149.5,
    "CNY": 7.24,
    "AUD": 1.52,
    "CAD": 1.37,
    "SGD": 1.34,
    "MYR": 4.72,
    "PKR": 278.5,
    "LKR": 308.0,
    "NPR": 133.0,
    "AED": 3.67,
    "SAR": 3.75,
}

CURRENCY_INFO = {
    "USD": {"name": "US Dollar", "symbol": "$", "flag": "🇺🇸"},
    "EUR": {"name": "Euro", "symbol": "€", "flag": "🇪🇺"},
    "GBP": {"name": "British Pound", "symbol": "£", "flag": "🇬🇧"},
    "BDT": {"name": "Bangladeshi Taka", "symbol": "৳", "flag": "🇧🇩"},
    "INR": {"name": "Indian Rupee", "symbol": "₹", "flag": "🇮🇳"},
    "JPY": {"name": "Japanese Yen", "symbol": "¥", "flag": "🇯🇵"},
    "CNY": {"name": "Chinese Yuan", "symbol": "¥", "flag": "🇨🇳"},
    "AUD": {"name": "Australian Dollar", "symbol": "A$", "flag": "🇦🇺"},
    "CAD": {"name": "Canadian Dollar", "symbol": "C$", "flag": "🇨🇦"},
    "SGD": {"name": "Singapore Dollar", "symbol": "S$", "flag": "🇸🇬"},
}


FALLBACK_EXCHANGE_RATES = dict(EXCHANGE_RATES)
RATE_CACHE_SECONDS = 3600
RATE_FAILURE_RETRY_SECONDS = 300
_rate_cache = {
    "fetched_at": 0.0,
    "date": None,
    "source": "static_fallback",
    "fallback_currencies": list(FALLBACK_EXCHANGE_RATES),
    "currency_sources": {},
}
_rate_lock = threading.Lock()


def refresh_exchange_rates(force: bool = False) -> dict:
    """Refresh indicative reference rates from Frankfurter; never block payments on FX."""
    global EXCHANGE_RATES
    now = time.monotonic()
    with _rate_lock:
        age = now - _rate_cache["fetched_at"]
        ttl = RATE_FAILURE_RETRY_SECONDS if _rate_cache["source"] == "static_fallback" else RATE_CACHE_SECONDS
        if not force and _rate_cache["fetched_at"] and age < ttl:
            return dict(_rate_cache)

        quotes = ",".join(code for code in FALLBACK_EXCHANGE_RATES if code != "USD")
        try:
            response = httpx.get(
                "https://api.frankfurter.dev/v2/rates",
                params={"base": "USD", "quotes": quotes},
                timeout=5.0,
            )
            response.raise_for_status()
            rows = response.json()
            if not isinstance(rows, list):
                raise ValueError("Unexpected exchange-rate response")

            rates = {"USD": 1.0}
            currency_sources = {"USD": "base"}
            observed_dates = set()
            for row in rows:
                if not isinstance(row, dict):
                    continue
                quote = str(row.get("quote") or "").upper()
                value = row.get("rate")
                if quote not in FALLBACK_EXCHANGE_RATES:
                    continue
                try:
                    numeric_rate = float(value)
                except (TypeError, ValueError):
                    continue
                if not math.isfinite(numeric_rate) or numeric_rate <= 0:
                    continue
                rates[quote] = numeric_rate
                currency_sources[quote] = "Frankfurter"
                if row.get("date"):
                    observed_dates.add(str(row["date"]))

            if len(rates) < 2:
                raise ValueError("Exchange-rate provider returned no usable rates")

            fallback_currencies = []
            for code, value in FALLBACK_EXCHANGE_RATES.items():
                if code not in rates:
                    rates[code] = value
                    currency_sources[code] = "static_fallback"
                    fallback_currencies.append(code)

            EXCHANGE_RATES = rates
            _rate_cache.update({
                "fetched_at": now,
                "date": max(observed_dates) if observed_dates else None,
                "source": "Frankfurter reference rates",
                "fallback_currencies": fallback_currencies,
                "currency_sources": currency_sources,
            })
        except Exception:
            EXCHANGE_RATES = dict(FALLBACK_EXCHANGE_RATES)
            _rate_cache.update({
                "fetched_at": now,
                "date": None,
                "source": "static_fallback",
                "fallback_currencies": list(FALLBACK_EXCHANGE_RATES),
                "currency_sources": {code: "static_fallback" for code in FALLBACK_EXCHANGE_RATES},
            })
        return dict(_rate_cache)


# ==================== HELPER FUNCTIONS ====================
def new_id(prefix):
    return f"{prefix}_{secrets.token_hex(8)}"


def log_action(action, user_id, details):
    audit_log_db.append(
        {
            "id": new_id("log"),
            "action": action,
            "user_id": user_id,
            "details": details,
            "timestamp": datetime.utcnow().isoformat(),
        }
    )


def validate_positive_amount(amount: float, field_name: str = "amount") -> float:
    """Reject non-finite, zero, and negative values before any money mutation."""
    if not math.isfinite(amount) or amount <= 0:
        raise HTTPException(
            status_code=400,
            detail=f"{field_name} must be a finite number greater than zero",
        )
    return amount


def convert_currency(amount, from_curr, to_curr):
    """Convert using cached indicative reference rates; fees and provider quotes are separate."""
    refresh_exchange_rates()
    rates = EXCHANGE_RATES.copy()
    if from_curr == to_curr:
        return amount, 1.0
    if from_curr not in rates or to_curr not in rates:
        raise HTTPException(400, f"Unsupported currency: {from_curr} or {to_curr}")

    usd_amount = amount / rates[from_curr]
    converted = usd_amount * rates[to_curr]
    rate = rates[to_curr] / rates[from_curr]
    return round(converted, 2), round(rate, 6)


# ==================== ROOT ENDPOINTS ====================
@app.get("/")
def root():
    return {
        "brand": "Shopnoltd",
        "company": "Shopno Database Firm",
        "platform": "Complete Multi-Currency Payment Platform",
        "version": "5.0.0",
        "status": "running",
        "features": [
            "Wallets",
            "Transfers",
            "Currency Exchange",
            "Multi-currency",
            "KYC",
            "Fraud Detection",
            "Payment Gateways",
        ],
        "supported_currencies": list(EXCHANGE_RATES.keys()),
        "timestamp": datetime.utcnow().isoformat(),
    }


@app.get("/health")
def health():
    """Liveness probe: report process health without depending on PostgreSQL."""
    return {
        "status": "alive",
        "service": "shopnoltd-platform",
        "persistence_configured": state_store.enabled,
        "wallets": len(wallets_db),
        "transactions": len(transactions_db),
        "users": len(users_db),
        "exchange_orders": len(exchange_orders_db),
        "audit_logs": len(audit_log_db),
    }


@app.get("/readyz")
def readyz():
    """Readiness probe: require a working durable PostgreSQL connection."""
    persistence = state_store.health()
    if persistence != "postgres":
        return JSONResponse(
            status_code=503,
            content={
                "status": "not_ready",
                "service": "shopnoltd-platform",
                "persistence": persistence,
            },
        )
    return {
        "status": "ready",
        "service": "shopnoltd-platform",
        "persistence": "postgres",
    }


@app.get("/api/admin/database-identity")
def database_identity():
    """Return database identity; the API authorization middleware enforces admin access."""
    identity = state_store.identity()
    if identity is None:
        return JSONResponse(
            status_code=503,
            content={
                "status": "unavailable",
                "persistence": "unavailable",
            },
        )
    return {
        "status": "connected",
        "persistence": "postgres",
        **identity,
    }


# ==================== STRIPE WEBHOOK ====================
stripe_api_key = os.getenv("STRIPE_SECRET_KEY")
stripe_webhook_secret = os.getenv("STRIPE_WEBHOOK_SECRET")
if stripe_api_key:
    stripe.api_key = stripe_api_key


@app.post("/billing/webhook")
async def billing_webhook(request: Request, stripe_signature: str = Header(None)):
    """Receive Stripe webhook events and verify signature using STRIPE_WEBHOOK_SECRET."""
    payload = await request.body()
    sig_header = stripe_signature or request.headers.get("Stripe-Signature")
    if not stripe_webhook_secret:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "PAYMENT_WEBHOOK_NOT_CONFIGURED",
                "message": "Stripe webhook verification is not configured; event was not accepted.",
            },
        )
    try:
        event = stripe.Webhook.construct_event(
            payload=payload, sig_header=sig_header, secret=stripe_webhook_secret
        )
    except ValueError:
        # Invalid payload
        raise HTTPException(status_code=400, detail="Invalid payload")
    except stripe.error.SignatureVerificationError:
        # Invalid signature
        raise HTTPException(status_code=400, detail="Invalid signature")

    # Handle a few important event types
    etype = event.get("type")
    data = event.get("data", {}).get("object", {})

    if etype == "checkout.session.completed":
        # Example: create user subscription, mark invoice paid, etc.
        session_id = data.get("id")
        log_action("stripe_checkout_completed", "system", {"session_id": session_id})
    elif etype == "invoice.paid":
        invoice_id = data.get("id")
        log_action("stripe_invoice_paid", "system", {"invoice_id": invoice_id})
    elif etype == "payment_intent.succeeded":
        pi = data.get("id")
        log_action("stripe_payment_succeeded", "system", {"payment_intent": pi})
    else:
        # Generic log for other events
        log_action("stripe_event", "system", {"event_type": etype})

    return {"received": True}


# ==================== STATS (must come first) ====================
@app.get("/api/stats")
def get_stats():
    total_usd = sum(
        w["balance"] / EXCHANGE_RATES.get(w["currency"], 1.0) for w in wallets_db.values()
    )
    return {
        "wallets": len(wallets_db),
        "transactions": len(transactions_db),
        "users": len(users_db),
        "exchange_orders": len(exchange_orders_db),
        "total_money_usd": round(total_usd, 2),
        "audit_logs": len(audit_log_db),
        "currencies_supported": len(EXCHANGE_RATES),
        "timestamp": datetime.utcnow().isoformat(),
    }


@app.get("/api/audit-log")
def get_audit_log(limit: int = 100, user_id: str = None):
    logs = audit_log_db
    if user_id:
        logs = [l for l in logs if l["user_id"] == user_id]
    logs = sorted(logs, key=lambda x: x["timestamp"], reverse=True)[:limit]
    return {"total": len(logs), "logs": logs}


# ==================== CURRENCY EXCHANGE SYSTEM ====================
@app.get("/api/exchange/rates")
def get_exchange_rates():
    """Get cached daily reference rates with explicit source and fallback metadata."""
    metadata = refresh_exchange_rates()
    rates_snapshot = EXCHANGE_RATES.copy()
    rates = []
    for curr, rate in rates_snapshot.items():
        info = CURRENCY_INFO.get(curr, {})
        rates.append(
            {
                "currency": curr,
                "name": info.get("name", curr),
                "symbol": info.get("symbol", ""),
                "flag": info.get("flag", ""),
                "rate_to_usd": 1.0 / rate,
                "rate_from_usd": rate,
                "source": metadata["currency_sources"].get(curr, "static_fallback"),
                "rate_date": metadata["date"],
            }
        )
    return {
        "base": "USD",
        "rates": rates,
        "total_currencies": len(rates),
        "source": metadata["source"],
        "rate_date": metadata["date"],
        "fallback_currencies": metadata["fallback_currencies"],
        "rate_type": "indicative_reference_mid_market",
        "disclaimer": "Reference rates are not guaranteed bank, remittance, cash-exchange, or payment-settlement prices.",
        "timestamp": datetime.utcnow().isoformat(),
    }


@app.get("/api/exchange/rate/{from_curr}/{to_curr}")
def get_specific_rate(from_curr: str, to_curr: str):
    """Get exchange rate between two currencies"""
    metadata = refresh_exchange_rates()
    converted, rate = convert_currency(1.0, from_curr, to_curr)
    return {
        "from": from_curr,
        "to": to_curr,
        "rate": rate,
        "inverse_rate": round(1.0 / rate, 6) if rate else 0,
        "example_100": convert_currency(100, from_curr, to_curr)[0],
        "source": metadata["source"],
        "rate_date": metadata["date"],
        "rate_type": "indicative_reference_mid_market",
        "timestamp": datetime.utcnow().isoformat(),
    }


@app.get("/api/exchange/convert")
def convert(amount: float, from_currency: str, to_currency: str):
    """Convert amount between currencies"""
    validate_positive_amount(amount)
    metadata = refresh_exchange_rates()
    converted, rate = convert_currency(amount, from_currency, to_currency)
    return {
        "from": {"currency": from_currency, "amount": amount},
        "to": {"currency": to_currency, "amount": converted},
        "exchange_rate": rate,
        "source": metadata["source"],
        "rate_date": metadata["date"],
        "rate_type": "indicative_reference_mid_market",
        "timestamp": datetime.utcnow().isoformat(),
    }


@app.post("/api/exchange/order")
def create_exchange_order(from_currency: str, to_currency: str, amount: float, wallet_id: str):
    """Create a currency exchange order"""
    validate_positive_amount(amount)
    if wallet_id not in wallets_db:
        raise HTTPException(404, "Wallet not found")

    w = wallets_db[wallet_id]
    if w["currency"] != from_currency:
        raise HTTPException(400, f"Wallet is in {w['currency']}, not {from_currency}")

    if w["available_balance"] < amount:
        raise HTTPException(400, "Insufficient funds")

    metadata = refresh_exchange_rates()
    converted, rate = convert_currency(amount, from_currency, to_currency)
    fee = converted * 0.005  # 0.5% exchange fee
    net = round(converted - fee, 2)

    # Deduct from source wallet
    w["balance"] -= amount
    w["available_balance"] -= amount

    # Create destination wallet or use existing
    target_wallet_id = None
    for wid, wdata in wallets_db.items():
        if wdata["owner_id"] == w["owner_id"] and wdata["currency"] == to_currency:
            target_wallet_id = wid
            wdata["balance"] += net
            wdata["available_balance"] += net
            break

    if not target_wallet_id:
        target_wallet_id = new_id("wal")
        wallets_db[target_wallet_id] = {
            "wallet_id": target_wallet_id,
            "owner_id": w["owner_id"],
            "owner_type": w["owner_type"],
            "currency": to_currency,
            "balance": net,
            "available_balance": net,
            "pending_balance": 0,
            "status": "active",
            "created_at": datetime.utcnow().isoformat(),
            "updated_at": datetime.utcnow().isoformat(),
        }

    order_id = new_id("ex")
    exchange_orders_db[order_id] = {
        "order_id": order_id,
        "wallet_id": wallet_id,
        "target_wallet_id": target_wallet_id,
        "from_currency": from_currency,
        "to_currency": to_currency,
        "from_amount": amount,
        "to_amount": net,
        "exchange_rate": rate,
        "rate_source": metadata["source"],
        "rate_date": metadata["date"],
        "fee": round(fee, 2),
        "status": "completed",
        "timestamp": datetime.utcnow().isoformat(),
    }

    log_action(
        "exchange",
        w["owner_id"],
        {"order_id": order_id, "from": from_currency, "to": to_currency, "amount": amount},
    )

    return exchange_orders_db[order_id]


@app.get("/api/exchange/orders/{wallet_id}")
def get_exchange_orders(wallet_id: str):
    """Get exchange order history"""
    orders = [o for o in exchange_orders_db.values() if o["wallet_id"] == wallet_id]
    return {"wallet_id": wallet_id, "total": len(orders), "orders": orders}


@app.get("/api/exchange/popular")
def popular_exchanges():
    """Get popular currency exchange pairs"""
    popular = [
        {"from": "USD", "to": "BDT", "reason": "Most remittance"},
        {"from": "USD", "to": "EUR", "reason": "Business"},
        {"from": "BDT", "to": "USD", "reason": "Freelancers"},
        {"from": "USD", "to": "INR", "reason": "IT services"},
        {"from": "EUR", "to": "USD", "reason": "Tourism"},
    ]
    result = []
    for p in popular:
        try:
            _, rate = convert_currency(1.0, p["from"], p["to"])
            result.append({**p, "current_rate": rate})
        except:
            pass
    return {"popular_pairs": result}


# ==================== WALLET SYSTEM ====================
@app.post("/api/wallet/create")
def create_wallet(owner_id: str, currency: str = "USD", initial_balance: float = 0):
    if not math.isfinite(initial_balance) or initial_balance < 0:
        raise HTTPException(400, "initial_balance must be a finite number greater than or equal to zero")
    currency = currency.upper()
    if currency not in EXCHANGE_RATES:
        raise HTTPException(400, f"Unsupported currency: {currency}")
    wallet_id = new_id("wal")
    wallets_db[wallet_id] = {
        "wallet_id": wallet_id,
        "owner_id": owner_id,
        "owner_type": "user",
        "currency": currency,
        "balance": initial_balance,
        "available_balance": initial_balance,
        "pending_balance": 0,
        "status": "active",
        "created_at": datetime.utcnow().isoformat(),
        "updated_at": datetime.utcnow().isoformat(),
    }
    log_action("wallet_created", owner_id, {"wallet_id": wallet_id, "currency": currency})
    return wallets_db[wallet_id]


@app.post("/api/wallet/add-funds")
def add_funds(wallet_id: str, amount: float, source: str = "bank_transfer"):
    validate_positive_amount(amount)
    if wallet_id not in wallets_db:
        raise HTTPException(404, "Wallet not found")
    w = wallets_db[wallet_id]
    w["balance"] += amount
    w["available_balance"] += amount
    tx_id = new_id("tx")
    transactions_db[tx_id] = {
        "transaction_id": tx_id,
        "type": "credit",
        "wallet_id": wallet_id,
        "amount": amount,
        "currency": w["currency"],
        "source": source,
        "timestamp": datetime.utcnow().isoformat(),
    }
    log_action("funds_added", w["owner_id"], {"wallet_id": wallet_id, "amount": amount})
    return {"transaction_id": tx_id, "new_balance": w["balance"], "amount_added": amount}


@app.post("/api/wallet/subtract-funds")
def subtract_funds(wallet_id: str, amount: float, destination: str = "withdrawal"):
    validate_positive_amount(amount)
    if wallet_id not in wallets_db:
        raise HTTPException(404, "Wallet not found")
    w = wallets_db[wallet_id]
    if w["available_balance"] < amount:
        raise HTTPException(400, "Insufficient funds")
    w["balance"] -= amount
    w["available_balance"] -= amount
    tx_id = new_id("tx")
    transactions_db[tx_id] = {
        "transaction_id": tx_id,
        "type": "debit",
        "wallet_id": wallet_id,
        "amount": amount,
        "currency": w["currency"],
        "destination": destination,
        "timestamp": datetime.utcnow().isoformat(),
    }
    return {"transaction_id": tx_id, "new_balance": w["balance"]}


@app.get("/api/wallet/{wallet_id}")
def get_wallet(wallet_id: str):
    if wallet_id not in wallets_db:
        raise HTTPException(404, "Wallet not found")
    return wallets_db[wallet_id]


@app.get("/api/wallet/{wallet_id}/balance")
def get_balance(wallet_id: str):
    refresh_exchange_rates()
    if wallet_id not in wallets_db:
        raise HTTPException(404, "Wallet not found")
    w = wallets_db[wallet_id]
    # Also show USD equivalent
    usd_equiv = round(w["balance"] / EXCHANGE_RATES.get(w["currency"], 1.0), 2)
    return {
        "wallet_id": wallet_id,
        "currency": w["currency"],
        "balance": w["balance"],
        "available": w["available_balance"],
        "pending": w["pending_balance"],
        "balance_usd": usd_equiv,
        "as_of": datetime.utcnow().isoformat(),
    }


# ==================== TRANSFERS ====================
@app.post("/api/transfer")
def transfer_funds(from_wallet: str, to_wallet: str, amount: float, description: str = "Transfer"):
    validate_positive_amount(amount)
    if from_wallet not in wallets_db:
        raise HTTPException(404, "Source wallet not found")
    if to_wallet not in wallets_db:
        raise HTTPException(404, "Destination wallet not found")

    from_w = wallets_db[from_wallet]
    to_w = wallets_db[to_wallet]

    if from_w["available_balance"] < amount:
        raise HTTPException(400, "Insufficient funds")

    # Auto currency conversion
    converted, rate = convert_currency(amount, from_w["currency"], to_w["currency"])

    from_w["balance"] -= amount
    from_w["available_balance"] -= amount
    to_w["balance"] += converted
    to_w["available_balance"] += converted

    tx_id = new_id("tx")
    transactions_db[tx_id] = {
        "transaction_id": tx_id,
        "type": "transfer",
        "from_wallet": from_wallet,
        "to_wallet": to_wallet,
        "amount": amount,
        "converted_amount": converted if from_w["currency"] != to_w["currency"] else None,
        "from_currency": from_w["currency"],
        "to_currency": to_w["currency"],
        "exchange_rate": rate if from_w["currency"] != to_w["currency"] else None,
        "description": description,
        "timestamp": datetime.utcnow().isoformat(),
    }
    log_action(
        "transfer", from_w["owner_id"], {"from": from_wallet, "to": to_wallet, "amount": amount}
    )
    return {
        "transaction_id": tx_id,
        "amount": amount,
        "converted_amount": converted if from_w["currency"] != to_w["currency"] else None,
        "exchange_rate": rate if from_w["currency"] != to_w["currency"] else None,
        "status": "completed",
    }


@app.get("/api/transactions/{wallet_id}")
def get_transactions(wallet_id: str, limit: int = 50):
    if wallet_id not in wallets_db:
        raise HTTPException(404, "Wallet not found")
    txs = [
        tx
        for tx in transactions_db.values()
        if tx.get("wallet_id") == wallet_id
        or tx.get("from_wallet") == wallet_id
        or tx.get("to_wallet") == wallet_id
    ]
    txs.sort(key=lambda x: x["timestamp"], reverse=True)
    return {"wallet_id": wallet_id, "total": len(txs[:limit]), "transactions": txs[:limit]}


# ==================== GATEWAY ROUTING ====================
@app.get("/api/gateway/status")
def payment_gateway_status():
    """Report live payment readiness without pretending mock routing is processing payments."""
    return {
        "status": "not_configured",
        "live_processing_enabled": False,
        "configured_providers": [],
        "reason": "No live payment provider adapter and credentials are configured.",
        "no_charge_attempted": True,
    }


@app.post("/api/gateway/route-payment")
def route_payment(amount: float, currency: str, country: str, method_type: str):
    """Fail closed until a real provider checkout and webhook adapter is configured."""
    raise HTTPException(
        status_code=503,
        detail={
            "code": "PAYMENT_PROVIDER_NOT_CONFIGURED",
            "message": "Live payment processing is not configured. No charge was attempted.",
            "currency": currency.upper(),
            "country": country.upper(),
            "method": method_type,
        },
    )


# ==================== KYC / AML ====================
@app.post("/api/kyc/submit")
def submit_kyc(
    user_id: str, full_name: str, document_type: str, document_number: str, country: str = "US"
):
    kyc_id = new_id("kyc")
    users_db[user_id] = {
        "user_id": user_id,
        "full_name": full_name,
        "kyc_status": "pending",
        "kyc_id": kyc_id,
        "document_type": document_type,
        "country": country,
        "submitted_at": datetime.utcnow().isoformat(),
    }
    log_action("kyc_submitted", user_id, {"kyc_id": kyc_id})
    return {"kyc_id": kyc_id, "user_id": user_id, "status": "pending"}


@app.post("/api/kyc/approve")
def approve_kyc(user_id: str, reviewer: str = "system"):
    if user_id not in users_db:
        users_db[user_id] = {"user_id": user_id}
    users_db[user_id]["kyc_status"] = "approved"
    return {"user_id": user_id, "kyc_status": "approved"}


# ==================== FRAUD DETECTION ====================
@app.post("/api/fraud/check")
def check_fraud(transaction_id: str, amount: float, user_id: str, country: str = "US"):
    validate_positive_amount(amount)
    risk_score = 0
    flags = []
    if amount > 10000:
        risk_score += 30
        flags.append("large_amount")
    if country in ["XX", "ZZ"]:
        risk_score += 50
        flags.append("high_risk_country")
    risk_level = "low" if risk_score < 30 else "medium" if risk_score < 60 else "high"
    return {
        "transaction_id": transaction_id,
        "amount": amount,
        "risk_score": risk_score,
        "risk_level": risk_level,
        "flags": flags,
        "recommendation": "approve"
        if risk_level == "low"
        else "review"
        if risk_level == "medium"
        else "block",
    }


# ==================== BILLING ====================
PLANS = [
    {
        "id": "starter",
        "name": "Starter",
        "price": 9.99,
        "currency": "USD",
        "features": ["5 Users", "10GB Storage"],
        "trial_days": 14,
    },
    {
        "id": "pro",
        "name": "Professional",
        "price": 29.99,
        "currency": "USD",
        "features": ["25 Users", "100GB Storage", "Custom Branding"],
        "trial_days": 14,
        "popular": True,
    },
    {
        "id": "enterprise",
        "name": "Enterprise",
        "price": 99.99,
        "currency": "USD",
        "features": ["Unlimited Users", "1TB Storage", "SLA"],
        "trial_days": 30,
    },
]


@app.get("/api/billing/plans")
def get_plans():
    return {"plans": PLANS}


@app.get("/api/billing/plans/{plan_id}")
def get_plan(plan_id: str):
    plan = next((p for p in PLANS if p["id"] == plan_id), None)
    if not plan:
        return {"detail": "Plan not found"}
    return plan


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
