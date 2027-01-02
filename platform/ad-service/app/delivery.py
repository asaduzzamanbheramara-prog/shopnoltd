"""Paid website-visit delivery: wallet debit, publisher click-throughs and verified landing visits."""
import hashlib
import hmac
import json
import re
import time
from datetime import datetime, timezone
from decimal import Decimal
from html import escape
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import UUID, uuid4

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from .api import owned_advertiser, owned_publisher, subject
from .config import settings
from .db import SessionLocal, get_db
from .security import current_user, require_admin
from .traffic_security import mint_click_token, publisher_referrer_matches, verify_click_token

router = APIRouter(prefix="/v1/ads/traffic", tags=["traffic-delivery"])
PUBLIC = "https://ads-api.shopnoltd.dpdns.org/v1/ads/traffic"
SUPPORTED_CURRENCIES = {"USD", "BDT", "EUR", "GBP", "CAD", "AUD", "INR", "SGD", "HKD", "NZD", "CHF"}
BOTS = re.compile(r"bot|crawl|spider|headless|curl|wget|python|preview", re.I)
ELIGIBLE_ZONES = """SELECT 1 FROM ad_zones z JOIN publisher_sites s ON s.id=z.site_id
  JOIN publishers p ON p.id=s.publisher_id
  WHERE z.status='active' AND s.verification_status='verified' AND p.status='approved'"""
ZONE_OK = ELIGIBLE_ZONES + " AND z.id=:z"
LIVE = "c.status IN ('approved_for_planning','awaiting_supply')"


def sign(value: str) -> str:
    if not settings.internal_api_key:
        raise HTTPException(503, "Delivery is not configured")
    return hmac.new(settings.internal_api_key.encode(), value.encode(), hashlib.sha256).hexdigest()


def split_visit_revenue(unit_price_minor: int, publisher_share_bps: int) -> tuple[int, int, int]:
    """Return gross, publisher and platform shares in 1/10,000 minor-unit micros."""
    gross_micros = max(0, int(unit_price_minor)) * 10000
    share_bps = max(0, min(10000, int(publisher_share_bps)))
    publisher_micros = int(unit_price_minor) * share_bps
    return gross_micros, publisher_micros, gross_micros - publisher_micros


def client_ip(request: Request) -> str:
    return request.headers.get("cf-connecting-ip", "")


@router.post("/{campaign_id}/pay")
async def pay(campaign_id: UUID, user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    advertiser = await owned_advertiser(db, user)
    c = (await db.execute(text("""SELECT status, budget_minor, requested_visits, currency, requested_channels, objective, target_countries
        FROM website_traffic_campaigns WHERE id=:id AND advertiser_id=:a FOR UPDATE"""),
        {"id": campaign_id, "a": advertiser.id})).mappings().first()
    if not c:
        raise HTTPException(404, "Campaign not found")
    if advertiser.status != "approved" or c["status"] not in ("approved_for_planning", "awaiting_supply"):
        raise HTTPException(409, "Campaign must be approved before payment")
    if c["currency"] not in SUPPORTED_CURRENCIES:
        raise HTTPException(422, "Campaign currency is not enabled for wallet delivery")
    if (c["requested_channels"] or []) != ["publisher_network"]:
        raise HTTPException(422, "Wallet-funded delivery currently supports verified publisher websites only. Submit a publisher-only campaign to start.")
    exists = await db.scalar(text("SELECT 1 FROM traffic_orders WHERE campaign_id=:id"), {"id": campaign_id})
    if not exists:
        target_countries = [str(x).upper() for x in (c["target_countries"] or [])]
        if target_countries:
            for country_code in target_countries:
                if not re.fullmatch(r"[A-Z]{2}", country_code):
                    raise HTTPException(422, "Target countries must use ISO-3166-1 alpha-2 country codes")
                supply = (await db.execute(text("""SELECT COALESCE(sum(v.request_count), 0) AS requests,
                        count(DISTINCT s.id) AS sites, count(DISTINCT v.day) AS active_days
                    FROM traffic_publisher_supply v
                    JOIN ad_zones z ON z.id=v.zone_id
                    JOIN publisher_sites s ON s.id=z.site_id
                    JOIN publishers p ON p.id=s.publisher_id
                    WHERE v.country=:country AND v.day >= CURRENT_DATE - 6
                      AND z.status='active' AND s.verification_status='verified' AND p.status='approved'"""),
                    {"country": country_code})).mappings().one()
                if int(supply["requests"]) < 20 or int(supply["sites"]) < 3 or int(supply["active_days"]) < 3:
                    raise HTTPException(409, f"Not enough recent publisher supply for {country_code}; requires 20 tag requests from at least 3 verified sites across 3 days in the last week")
        else:
            supply = (await db.execute(text("""SELECT COALESCE(sum(v.request_count), 0) AS requests,
                    count(DISTINCT s.id) AS sites, count(DISTINCT v.day) AS active_days
                FROM traffic_publisher_supply v
                JOIN ad_zones z ON z.id=v.zone_id
                JOIN publisher_sites s ON s.id=z.site_id
                JOIN publishers p ON p.id=s.publisher_id
                WHERE v.day >= CURRENT_DATE - 6 AND v.country <> 'ZZ'
                  AND z.status='active' AND s.verification_status='verified' AND p.status='approved'"""))).mappings().one()
            if int(supply["requests"]) < 100 or int(supply["sites"]) < 3 or int(supply["active_days"]) < 3:
                raise HTTPException(409, "Not enough recent publisher supply; worldwide campaigns require 100 tag requests from at least 3 verified sites across 3 days in the last week")
        if not await db.scalar(text(ELIGIBLE_ZONES + " LIMIT 1")):
            raise HTTPException(409, "No verified publisher placement is available yet")
        await db.execute(text("""INSERT INTO traffic_orders (campaign_id, visits_target, price_minor, currency)
            VALUES (:id, :v, :p, :currency) ON CONFLICT DO NOTHING"""),
            {"id": campaign_id, "v": c["requested_visits"], "p": c["budget_minor"], "currency": c["currency"]})
    await db.commit()
    order = (await db.execute(text("SELECT status, price_minor FROM traffic_orders WHERE campaign_id=:id"),
                              {"id": campaign_id})).mappings().one()
    if order["status"] != "paying":
        return {"status": order["status"]}
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.post(
                f"{settings.payment_service_url.rstrip('/')}/api/v1/internal/ad-network/wallet-operation",
                headers={"X-Internal-Api-Key": settings.internal_api_key},
                json={"tenant_id": "default", "user_id": subject(user), "currency": c["currency"],
                      "amount": str(Decimal(order["price_minor"]) / 100), "operation": "debit",
                      "idempotency_key": f"traffic-pay:{campaign_id}",
                      "reference": f"traffic-campaign:{campaign_id}"})
        if r.status_code == 409:
            raise HTTPException(409, "Payment refused. Check your wallet balance")
        r.raise_for_status()
        payment_id = str(r.json()["transaction_id"])
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        raise HTTPException(503, "Payment service unavailable; it is safe to retry") from exc
    await db.execute(text("""UPDATE traffic_orders SET status='running', payment_id=:p
        WHERE campaign_id=:id AND status='paying'"""), {"p": payment_id, "id": campaign_id})
    await db.commit()
    return {"status": "running"}


@router.get("/progress")
async def progress(user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    advertiser = await owned_advertiser(db, user)
    params = {"a": advertiser.id}
    orders = (await db.execute(text("""SELECT o.*, c.status AS campaign_status FROM traffic_orders o
        JOIN website_traffic_campaigns c ON c.id=o.campaign_id WHERE c.advertiser_id=:a"""), params)).mappings().all()
    days = (await db.execute(text("""SELECT v.campaign_id, v.day, count(*) AS visits FROM traffic_landing_visits v
        JOIN website_traffic_campaigns c ON c.id=v.campaign_id WHERE c.advertiser_id=:a
        GROUP BY v.campaign_id, v.day ORDER BY v.day DESC"""), params)).mappings().all()
    clicks = (await db.execute(text("""SELECT v.campaign_id, count(*) AS clicks FROM traffic_visits v
        JOIN website_traffic_campaigns c ON c.id=v.campaign_id WHERE c.advertiser_id=:a
        GROUP BY v.campaign_id"""), params)).mappings().all()
    click_counts = {str(row["campaign_id"]): row["clicks"] for row in clicks}
    earnings = (await db.execute(text("""SELECT e.campaign_id,
        COALESCE(SUM(e.amount_micros), 0) AS total_micros,
        COALESCE(SUM(e.amount_micros) FILTER (WHERE p.status='pending'), 0) AS pending_micros,
        COALESCE(SUM(e.amount_micros) FILTER (WHERE p.status='settled'), 0) AS settled_micros
        FROM traffic_publisher_earnings e
        LEFT JOIN traffic_publisher_payouts p ON p.id=e.payout_id
        JOIN website_traffic_campaigns c ON c.id=e.campaign_id
        WHERE c.advertiser_id=:a GROUP BY e.campaign_id"""), params)).mappings().all()
    earning_map = {str(row["campaign_id"]): row for row in earnings}
    out = {}
    for o in orders:
        done, target = o["visits_delivered"], o["visits_target"]
        paid = 0 if o["status"] == "paying" else o["price_minor"]
        spent = paid * done // target if paid else 0
        refunded = max(0, paid - spent) if o["status"] == "cancelled" else 0
        out[str(o["campaign_id"])] = {
            "status": ("paused" if o["status"] == "running" and o["campaign_status"] not in {"approved_for_planning", "awaiting_supply"} else o["status"]), "currency": o["currency"], "target": target, "delivered": done, "remaining": max(0, target - done),
            "percent": min(100, round(done * 100 / target, 1)), "paid_minor": paid,
            "spent_minor": spent, "remaining_minor": max(0, paid - spent - refunded), "refunded_minor": refunded, "unit_price_minor": o["price_minor"] // target,
            "verified_visits": done, "unique_click_throughs": click_counts.get(str(o["campaign_id"]), 0),
            "publisher_accrued": str(Decimal(earning_map.get(str(o["campaign_id"]), {}).get("total_micros", 0)) / Decimal("1000000")),
            "publisher_pending": str(Decimal(earning_map.get(str(o["campaign_id"]), {}).get("pending_micros", 0)) / Decimal("1000000")),
            "publisher_settled": str(Decimal(earning_map.get(str(o["campaign_id"]), {}).get("settled_micros", 0)) / Decimal("1000000")),
            "daily": [{"day": str(d["day"]), "visits": d["visits"]} for d in days if d["campaign_id"] == o["campaign_id"]],
        }
    return out


@router.get("/tag/{zone_id}.js")
async def tag(zone_id: UUID, request: Request, db: AsyncSession = Depends(get_db)):
    row = None
    country = request.headers.get("cf-ipcountry", "").upper()
    referer_host = (urlsplit(request.headers.get("referer", "")).hostname or "").lower()
    inventory = (await db.execute(text("""SELECT s.domain FROM ad_zones z
        JOIN publisher_sites s ON s.id=z.site_id JOIN publishers p ON p.id=s.publisher_id
        WHERE z.id=:z AND z.status='active' AND s.verification_status='verified' AND p.status='approved'"""),
        {"z": zone_id})).mappings().first()
    host_matches = bool(inventory and publisher_referrer_matches(referer_host, str(inventory["domain"])))
    ua = request.headers.get("user-agent", "")
    # Never serve or count an ad request when the browser does not provide
    # a verifiable registered-site referrer. This prevents empty-referrer
    # traffic from bypassing the publisher-domain gate.
    if not host_matches or not ua or BOTS.search(ua):
        return Response("", media_type="application/javascript", headers={
            "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"
        })
    eligible = await db.scalar(text(ZONE_OK), {"z": zone_id})
    if eligible:
        if host_matches and ua and not BOTS.search(ua):
            if not re.fullmatch(r"[A-Z]{2}", country) or country == "XX":
                country = "ZZ"
            day = datetime.now(timezone.utc).date()
            await db.execute(text("""INSERT INTO traffic_publisher_supply (zone_id, country, day, request_count)
                VALUES (:zone, :country, :day, 1)
                ON CONFLICT (zone_id, country, day)
                DO UPDATE SET request_count=traffic_publisher_supply.request_count + 1"""),
                {"zone": zone_id, "country": country, "day": day})
            await db.commit()
        row = (await db.execute(text(f"""SELECT c.id, c.name FROM traffic_orders o
            JOIN website_traffic_campaigns c ON c.id=o.campaign_id
            WHERE o.status='running' AND {LIVE} AND 'publisher_network'=ANY(c.requested_channels) AND o.visits_delivered < o.visits_target AND (COALESCE(cardinality(c.target_countries), 0)=0 OR (:country <> '' AND :country=ANY(c.target_countries))) ORDER BY (o.visits_delivered::numeric / NULLIF(o.visits_target, 0)) ASC, o.created_at ASC LIMIT 1"""), {"country": country})).mappings().first()
    js = ""
    if row:
        js = ("(function(){var a=document.createElement('a');a.href=%s;a.target='_blank';a.rel='sponsored noopener';"
              "a.textContent=%s;document.currentScript.after(a)})();") % (
            json.dumps(f"{PUBLIC}/go/{row['id']}/{zone_id}"), json.dumps("Sponsored: " + row["name"]))
    return Response(js, media_type="application/javascript", headers={"Cache-Control": "no-store"})


@router.get("/go/{campaign_id}/{zone_id}")
async def landing(campaign_id: UUID, zone_id: UUID, request: Request, db: AsyncSession = Depends(get_db)):
    # Mint signed visit tokens only for a live campaign and a verified publisher
    # placement whose registered domain is the page that actually referred here.
    ip = client_ip(request)
    ua = request.headers.get("user-agent", "")
    country = request.headers.get("cf-ipcountry", "").upper()
    referer_host = (urlsplit(request.headers.get("referer", "")).hostname or "").lower().rstrip(".")
    if not ip or not ua or BOTS.search(ua) or not referer_host:
        raise HTTPException(403, "A valid publisher-page referral is required")
    campaign = (await db.execute(text(f"""SELECT c.destination_url, c.target_countries, s.domain
        FROM website_traffic_campaigns c
        JOIN traffic_orders o ON o.campaign_id=c.id
        JOIN ad_zones z ON z.id=:zone
        JOIN publisher_sites s ON s.id=z.site_id
        JOIN publishers p ON p.id=s.publisher_id
        WHERE c.id=:campaign AND o.status='running'
          AND o.visits_delivered < o.visits_target AND {LIVE}
          AND 'publisher_network'=ANY(c.requested_channels)
          AND z.status='active' AND s.verification_status='verified' AND p.status='approved'
          AND (COALESCE(cardinality(c.target_countries), 0)=0 OR :country=ANY(c.target_countries))"""),
        {"campaign": campaign_id, "zone": zone_id, "country": country})).mappings().first()
    registered_domain = str(campaign["domain"]) if campaign else ""
    if not campaign or not publisher_referrer_matches(referer_host, registered_domain):
        raise HTTPException(404, "Campaign placement is not available for this publisher page")
    token = mint_click_token(campaign_id, zone_id, ip, settings.internal_api_key)
    return HTMLResponse(
        "<!doctype html><meta name=viewport content='width=device-width'>"
        "<p>You are leaving for a sponsored website.</p>"
        f"<form method=post action='?t={escape(token)}'><button>Continue</button></form>",
        headers={"Cache-Control": "no-store"})


@router.post("/go/{campaign_id}/{zone_id}")
async def visit(campaign_id: UUID, zone_id: UUID, t: str, request: Request, db: AsyncSession = Depends(get_db)):
    # Recheck campaign and placement eligibility after the confirmation page.
    country = request.headers.get("cf-ipcountry", "").upper()
    campaign = (await db.execute(text(f"""SELECT c.destination_url, c.target_countries
        FROM website_traffic_campaigns c
        JOIN traffic_orders o ON o.campaign_id=c.id
        JOIN ad_zones z ON z.id=:zone
        JOIN publisher_sites s ON s.id=z.site_id
        JOIN publishers p ON p.id=s.publisher_id
        WHERE c.id=:campaign AND o.status='running'
          AND o.visits_delivered < o.visits_target AND {LIVE}
          AND 'publisher_network'=ANY(c.requested_channels)
          AND z.status='active' AND s.verification_status='verified' AND p.status='approved'
          AND (COALESCE(cardinality(c.target_countries), 0)=0 OR :country=ANY(c.target_countries))"""),
        {"campaign": campaign_id, "zone": zone_id, "country": country})).mappings().first()
    if not campaign:
        raise HTTPException(404, "Campaign placement is not available")
    url = campaign["destination_url"]
    ua = request.headers.get("user-agent", "")
    ip = client_ip(request)
    country = request.headers.get("cf-ipcountry", "").upper()
    valid = verify_click_token(campaign_id, zone_id, t, ip, settings.internal_api_key)
    if not valid or not ip or not ua or BOTS.search(ua):
        raise HTTPException(403, "Publisher visit token is invalid or expired")
    if not await db.scalar(text(ZONE_OK), {"z": zone_id}):
        raise HTTPException(404, "Publisher placement is no longer eligible")
    running = await db.scalar(text(f"""SELECT 1 FROM traffic_orders o
        JOIN website_traffic_campaigns c ON c.id=o.campaign_id
        WHERE o.campaign_id=:id AND o.status='running' AND o.visits_delivered < o.visits_target AND {LIVE}
          AND (COALESCE(cardinality(c.target_countries), 0)=0 OR :cc = ANY(c.target_countries))
        FOR UPDATE OF o"""), {"id": campaign_id, "cc": country})
    if not running:
        raise HTTPException(409, "Campaign is no longer accepting publisher clicks")
    day = datetime.now(timezone.utc).date()
    await db.scalar(text("""INSERT INTO traffic_visits (campaign_id, zone_id, visitor_hash, day)
        VALUES (:id, :z, :h, :d) ON CONFLICT DO NOTHING RETURNING 1"""),
        {"id": campaign_id, "z": zone_id, "h": sign(f"{ip}|{day}"), "d": day})
    # This row records a publisher click only; the landing beacon counts visits.
    await db.commit()
    # Carry a short-lived, IP-bound signed click token to the destination.
    # The destination's first-party beacon redeems it only after the page loads.
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query.update({"snt_campaign": str(campaign_id), "snt_zone": str(zone_id), "snt_visit": t})
    tracked_url = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))
    return RedirectResponse(tracked_url, status_code=303)


@router.post("/land/{campaign_id}")
async def landing_visit(campaign_id: UUID, t: str, request: Request, background_tasks: BackgroundTasks, db: AsyncSession = Depends(get_db)):
    """Redeem a signed publisher click only when the destination page actually loads."""
    origin = request.headers.get("origin", "").rstrip("/")
    ip = client_ip(request)
    ua = request.headers.get("user-agent", "")
    if not origin or not t or not ip or not ua or BOTS.search(ua):
        raise HTTPException(400, "Invalid visit beacon")
    campaign = (await db.execute(text("""SELECT c.destination_url, c.target_countries, c.status,
            o.status AS order_status, o.visits_delivered, o.visits_target, o.price_minor, o.currency
        FROM website_traffic_campaigns c JOIN traffic_orders o ON o.campaign_id=c.id
        WHERE c.id=:id FOR UPDATE OF o"""), {"id": campaign_id})).mappings().first()
    if not campaign or campaign["order_status"] != "running" or campaign["visits_delivered"] >= campaign["visits_target"] or campaign["status"] not in {"approved_for_planning", "awaiting_supply"}:
        raise HTTPException(409, "Campaign is not accepting verified visits")
    destination = urlsplit(campaign["destination_url"])
    expected_origin = f"{destination.scheme}://{destination.netloc}".rstrip("/")
    if not hmac.compare_digest(origin.encode(), expected_origin.encode()):
        raise HTTPException(403, "Visit beacon origin does not match the campaign destination")
    zone_id = request.query_params.get("zone", "")
    try:
        zone = UUID(zone_id)
    except ValueError as exc:
        raise HTTPException(400, "Invalid publisher zone") from exc
    valid = verify_click_token(campaign_id, zone, t, ip, settings.internal_api_key)
    country = request.headers.get("cf-ipcountry", "").upper()
    if not re.fullmatch(r"[A-Z]{2}", country):
        country = "ZZ"
    allowed = campaign["target_countries"] or []
    if not valid or (allowed and country not in allowed) or not await db.scalar(text(ZONE_OK), {"z": zone}):
        raise HTTPException(403, "Visit verification failed")
    try:
        beacon_data = await request.json()
        visitor_id = str(beacon_data.get("visitor_id", "")) if isinstance(beacon_data, dict) else ""
        visitor_id = str(UUID(visitor_id))
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(400, "A valid consented first-party visitor ID is required")
    day = datetime.now(timezone.utc).date()
    # Use a consented first-party browser ID for daily deduplication. IP remains
    # bound to the signed publisher token, but shared NATs no longer collapse
    # unrelated visitors into one paid visit.
    visitor_hash = sign(f"landing|{visitor_id}|{day}")
    token_hash = sign(f"redeemed|{t}")
    zone_owner = (await db.execute(text("""SELECT p.id AS publisher_id, p.revenue_share_bps
        FROM ad_zones z JOIN publisher_sites s ON s.id=z.site_id
        JOIN publishers p ON p.id=s.publisher_id
        WHERE z.id=:z AND z.status='active' AND s.verification_status='verified' AND p.status='approved'"""),
        {"z": zone})).mappings().first()
    if not zone_owner:
        raise HTTPException(403, "Publisher placement is no longer eligible")
    added = await db.scalar(text("""INSERT INTO traffic_landing_visits
        (campaign_id, zone_id, visitor_hash, click_token_hash, day, country)
        VALUES (:id, :zone, :visitor, :token, :day, :country)
        ON CONFLICT DO NOTHING RETURNING 1"""),
        {"id": campaign_id, "zone": zone, "visitor": visitor_hash, "token": token_hash, "day": day, "country": country})
    if added:
        # Record both sides of each verified visit using the publisher's approved
        # revenue share. The remainder is Shopnoltd platform revenue; it is not
        # silently discarded and is never paid to an individual admin wallet.
        unit_price_minor = int(campaign["price_minor"]) // int(campaign["visits_target"])
        revenue_share_bps = max(0, min(10000, int(zone_owner["revenue_share_bps"])))
        gross_micros, earning_micros, platform_micros = split_visit_revenue(
            unit_price_minor, revenue_share_bps
        )
        if earning_micros > 0:
            await db.execute(text("""INSERT INTO traffic_publisher_earnings
                (campaign_id, zone_id, publisher_id, visitor_hash, day, currency, amount_micros)
                VALUES (:campaign, :zone, :publisher, :visitor, :day, :currency, :amount)
                ON CONFLICT (campaign_id, visitor_hash, day) DO NOTHING"""),
                {"campaign": campaign_id, "zone": zone, "publisher": zone_owner["publisher_id"],
                 "visitor": visitor_hash, "day": day, "currency": campaign["currency"], "amount": earning_micros})
            background_tasks.add_task(_auto_settle_publisher_earnings,
                                      str(zone_owner["publisher_id"]), campaign["currency"])
        await db.execute(text("""INSERT INTO traffic_platform_earnings
            (campaign_id, zone_id, publisher_id, visitor_hash, day, currency,
             gross_micros, publisher_micros, platform_micros, publisher_share_bps)
            VALUES (:campaign, :zone, :publisher, :visitor, :day, :currency,
                    :gross, :publisher_amount, :platform_amount, :share_bps)
            ON CONFLICT (campaign_id, visitor_hash, day) DO NOTHING"""),
            {"campaign": campaign_id, "zone": zone, "publisher": zone_owner["publisher_id"],
             "visitor": visitor_hash, "day": day, "currency": campaign["currency"],
             "gross": gross_micros, "publisher_amount": earning_micros,
             "platform_amount": platform_micros, "share_bps": revenue_share_bps})
        await db.execute(text("""UPDATE traffic_orders SET visits_delivered=visits_delivered+1,
            status=CASE WHEN visits_delivered+1 >= visits_target THEN 'completed' ELSE status END
            WHERE campaign_id=:id AND status='running' AND visits_delivered < visits_target"""), {"id": campaign_id})
    await db.commit()
    return {"accepted": bool(added), "verified_visits": int(campaign["visits_delivered"]) + (1 if added else 0)}


@router.get("/publishers/earnings")
async def publisher_earnings(user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    """Return accrued, pending and settled publisher revenue by currency."""
    publisher = await owned_publisher(db, user)
    rows = (await db.execute(text("""SELECT e.currency,
        COALESCE(SUM(e.amount_micros) FILTER (WHERE pe.payout_id IS NULL), 0) AS accrued_micros,
        COALESCE(SUM(e.amount_micros) FILTER (WHERE p.status IN ('pending', 'processing')), 0) AS pending_micros,
        COALESCE(SUM(e.amount_micros) FILTER (WHERE p.status='settled'), 0) AS settled_micros
        FROM traffic_publisher_earnings e
        LEFT JOIN traffic_publisher_payouts p ON p.id=e.payout_id
        WHERE e.publisher_id=:publisher GROUP BY e.currency ORDER BY e.currency"""),
        {"publisher": publisher.id})).mappings().all()
    return [{"currency": r["currency"],
             "accrued": str(Decimal(r["accrued_micros"]) / Decimal("1000000")),
             "pending": str(Decimal(r["pending_micros"]) / Decimal("1000000")),
             "settled": str(Decimal(r["settled_micros"]) / Decimal("1000000"))} for r in rows]


@router.get("/admin/platform-earnings")
async def admin_platform_earnings(user=Depends(require_admin), db: AsyncSession = Depends(get_db)):
    """Admin-only, visit-level reconciled gross, publisher and platform allocations."""
    rows = (await db.execute(text("""SELECT e.currency,
            COUNT(*) AS verified_visits,
            COALESCE(SUM(e.gross_micros), 0) AS gross_micros,
            COALESCE(SUM(e.publisher_micros), 0) AS publisher_micros,
            COALESCE(SUM(e.platform_micros), 0) AS platform_micros,
            COALESCE(SUM(e.publisher_micros) FILTER (WHERE pe.payout_id IS NULL), 0) AS publisher_accrued_micros,
            COALESCE(SUM(e.publisher_micros) FILTER (WHERE p.status IN ('pending','processing')), 0) AS publisher_pending_micros,
            COALESCE(SUM(e.publisher_micros) FILTER (WHERE p.status='settled'), 0) AS publisher_settled_micros
        FROM traffic_platform_earnings e
        LEFT JOIN traffic_publisher_earnings pe
          ON pe.campaign_id=e.campaign_id AND pe.visitor_hash=e.visitor_hash AND pe.day=e.day
        LEFT JOIN traffic_publisher_payouts p ON p.id=pe.payout_id
        GROUP BY e.currency ORDER BY e.currency"""))).mappings().all()
    return [{
        "currency": row["currency"],
        "verified_visits": int(row["verified_visits"]),
        "gross": str(Decimal(row["gross_micros"]) / Decimal("1000000")),
        "publisher_earnings": str(Decimal(row["publisher_micros"]) / Decimal("1000000")),
        "publisher_accrued": str(Decimal(row["publisher_accrued_micros"]) / Decimal("1000000")),
        "publisher_pending": str(Decimal(row["publisher_pending_micros"]) / Decimal("1000000")),
        "publisher_settled": str(Decimal(row["publisher_settled_micros"]) / Decimal("1000000")),
        "shopnoltd_revenue": str(Decimal(row["platform_micros"]) / Decimal("1000000")),
    } for row in rows]


@router.post("/admin/publisher-payouts/settle")
async def settle_publisher_earnings(user=Depends(require_admin), db: AsyncSession = Depends(get_db)):
    """Create durable publisher payout batches and credit their Shopnoltd wallets."""
    rows = (await db.execute(text("""SELECT id, publisher_id, currency, amount_micros
        FROM traffic_publisher_earnings WHERE payout_id IS NULL
        ORDER BY created_at LIMIT 5000 FOR UPDATE SKIP LOCKED"""))).mappings().all()
    grouped = {}
    for row in rows:
        key = (str(row["publisher_id"]), row["currency"])
        grouped.setdefault(key, []).append(row)
    for (publisher_id, currency), earnings in grouped.items():
        payout_id = uuid4()
        amount_micros = sum(int(e["amount_micros"]) for e in earnings)
        await db.execute(text("""INSERT INTO traffic_publisher_payouts
            (id, publisher_id, currency, amount_micros, idempotency_key, status)
            VALUES (:id, :publisher, :currency, :amount, :key, 'pending')"""),
            {"id": payout_id, "publisher": publisher_id, "currency": currency,
             "amount": amount_micros, "key": f"traffic-publisher-payout:{payout_id}"})
        for earning in earnings:
            await db.execute(text("UPDATE traffic_publisher_earnings SET payout_id=:p WHERE id=:id AND payout_id IS NULL"),
                              {"p": payout_id, "id": earning["id"]})
    await db.commit()

    # Recover abandoned claims, then atomically claim a bounded batch. The
    # claim is committed before wallet I/O so no database row lock is held
    # across a network request. Stable wallet idempotency keys protect retries.
    await db.execute(text("""UPDATE traffic_publisher_payouts
        SET status='pending', processing_at=NULL
        WHERE status='processing' AND processing_at < now() - interval '5 minutes'"""))
    pending = (await db.execute(text("""WITH candidates AS (
            SELECT id FROM traffic_publisher_payouts
            WHERE status='pending' ORDER BY created_at
            LIMIT 10 FOR UPDATE SKIP LOCKED
        )
        UPDATE traffic_publisher_payouts po
        SET status='processing', processing_at=now()
        FROM candidates c, publishers p
        WHERE po.id=c.id AND p.id=po.publisher_id
        RETURNING po.id, po.publisher_id, p.owner_user_id AS user_id,
                  po.currency, po.amount_micros, po.idempotency_key"""))).mappings().all()
    await db.commit()
    results = []
    for payout in pending:
        amount = (Decimal(payout["amount_micros"]) / Decimal("1000000")).quantize(Decimal("0.00000001"))
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                response = await client.post(
                    f"{settings.payment_service_url.rstrip('/')}/api/v1/internal/ad-network/wallet-operation",
                    headers={"X-Internal-Api-Key": settings.internal_api_key},
                    json={"tenant_id": "default", "user_id": str(payout["user_id"]),
                          "currency": payout["currency"], "amount": str(amount), "operation": "credit",
                          "idempotency_key": payout["idempotency_key"],
                          "reference": f"traffic-publisher-payout:{payout['id']}"},
                )
            response.raise_for_status()
            payment_id = response.json()["transaction_id"]
            await db.execute(text("""UPDATE traffic_publisher_payouts
                SET status='settled', payment_id=:payment, settled_at=now(), processing_at=NULL
                WHERE id=:id AND status='processing'"""),
                {"payment": payment_id, "id": payout["id"]})
            await db.commit()
            results.append({"payout_id": str(payout["id"]), "status": "settled", "amount": str(amount), "currency": payout["currency"]})
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            await db.rollback()
            await db.execute(text("""UPDATE traffic_publisher_payouts
                SET status='pending', processing_at=NULL
                WHERE id=:id AND status='processing'"""), {"id": payout["id"]})
            await db.commit()
            results.append({"payout_id": str(payout["id"]), "status": "pending", "error": str(exc)[:200]})
    return {"created_batches": len(grouped), "processed_batches": len(results), "payouts": results}


@router.post("/{campaign_id}/cancel")
async def cancel_campaign(campaign_id: UUID, user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    """Stop an active campaign and idempotently refund its unspent prepaid balance."""
    advertiser = await owned_advertiser(db, user)
    order = (await db.execute(text("""SELECT o.visits_target, o.visits_delivered, o.price_minor,
            o.currency, o.status, o.refund_payment_id
        FROM traffic_orders o JOIN website_traffic_campaigns c ON c.id=o.campaign_id
        WHERE o.campaign_id=:id AND c.advertiser_id=:advertiser
        FOR UPDATE OF o"""), {"id": campaign_id, "advertiser": advertiser.id})).mappings().first()
    if not order:
        raise HTTPException(404, "Campaign order not found")
    if order["status"] == "cancelled":
        paid = int(order["price_minor"])
        spent = paid * int(order["visits_delivered"]) // int(order["visits_target"])
        return {"status": "cancelled", "refunded_minor": max(0, paid - spent),
                "currency": order["currency"], "refund_payment_id": str(order["refund_payment_id"]) if order["refund_payment_id"] else None}
    if order["status"] == "completed":
        raise HTTPException(409, "Campaign already completed; there is no unused campaign balance")
    if order["status"] == "paying":
        raise HTTPException(409, "Campaign funding is still processing; retry cancellation after payment status updates")
    if order["status"] not in {"running", "paused"}:
        raise HTTPException(409, "Campaign cannot be cancelled from its current status")

    paid = int(order["price_minor"])
    spent = paid * int(order["visits_delivered"]) // int(order["visits_target"])
    refund_minor = max(0, paid - spent)

    # Freeze delivery durably before contacting the wallet. The row lock above
    # serializes this transition with landing_visit; committing paused prevents
    # new visits from changing the refund amount while the external credit is
    # in flight. If the process crashes after wallet success, retry uses the
    # same amount and idempotency key instead of refunding a changed balance.
    await db.execute(text("""UPDATE traffic_orders SET status='paused'
        WHERE campaign_id=:id AND status IN ('running','paused')"""), {"id": campaign_id})
    await db.commit()

    payment_id = None
    if refund_minor:
        amount = (Decimal(refund_minor) / Decimal("100")).quantize(Decimal("0.01"))
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                response = await client.post(
                    f"{settings.payment_service_url.rstrip('/')}/api/v1/internal/ad-network/wallet-operation",
                    headers={"X-Internal-Api-Key": settings.internal_api_key},
                    json={"tenant_id": "default", "user_id": subject(user), "currency": order["currency"],
                          "amount": str(amount), "operation": "credit",
                          "idempotency_key": f"traffic-refund:{campaign_id}",
                          "reference": f"traffic-campaign-refund:{campaign_id}"},
                )
            response.raise_for_status()
            payment_id = response.json()["transaction_id"]
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            raise HTTPException(503, "Refund is pending; safely retry cancellation to reconcile the same wallet credit") from exc

    await db.execute(text("""UPDATE traffic_orders SET status='cancelled', refund_payment_id=:payment
        WHERE campaign_id=:id AND status IN ('running','paused')"""),
        {"payment": payment_id, "id": campaign_id})
    await db.commit()
    return {"status": "cancelled", "refunded_minor": refund_minor,
            "currency": order["currency"], "refund_payment_id": payment_id}


@router.get("/beacon.js")
async def destination_beacon():
    """Serve a standalone consent-aware beacon for external advertiser websites."""
    js = r"""
(function () {
  if (window.__shopnoTrafficBeaconLoaded) return;
  window.__shopnoTrafficBeaconLoaded = true;
  var params = new URLSearchParams(window.location.search);
  var campaign = params.get("snt_campaign");
  var zone = params.get("snt_zone");
  var token = params.get("snt_visit");
  if (!campaign || !zone || !token) return;
  var api = "https://ads-api.shopnoltd.dpdns.org/v1/ads/traffic/land/";
  var key = "shopno_traffic_visitor_id_v1";
  var sending = false;
  var finished = false;

  function readConsent() {
    if (typeof window.ShopnoAdvertisingConsent === "boolean") return window.ShopnoAdvertisingConsent;
    try {
      var value = JSON.parse(localStorage.getItem("shopno_consent_preferences") || "null");
      if (value && typeof value.advertising === "boolean") return value.advertising;
    } catch (_) {}
    return null;
  }
  function cleanUrl() {
    params.delete("snt_campaign");
    params.delete("snt_zone");
    params.delete("snt_visit");
    var query = params.toString();
    window.history.replaceState(window.history.state, "", window.location.pathname +
      (query ? "?" + query : "") + window.location.hash);
  }
  function attempt() {
    if (sending || finished) return;
    var consent = readConsent();
    if (consent === false) { finished = true; cleanUrl(); return; }
    if (consent !== true) return;
    var visitorId;
    try {
      visitorId = localStorage.getItem(key);
      if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(visitorId || "")) {
        if (window.crypto && typeof window.crypto.randomUUID === "function") {
          visitorId = window.crypto.randomUUID();
        } else if (window.crypto && typeof window.crypto.getRandomValues === "function") {
          var bytes = new Uint8Array(16);
          window.crypto.getRandomValues(bytes);
          bytes[6] = (bytes[6] & 0x0f) | 0x40;
          bytes[8] = (bytes[8] & 0x3f) | 0x80;
          var hex = Array.prototype.map.call(bytes, function (value) {
            return value.toString(16).padStart(2, "0");
          }).join("");
          visitorId = hex.slice(0, 8) + "-" + hex.slice(8, 12) + "-" +
            hex.slice(12, 16) + "-" + hex.slice(16, 20) + "-" + hex.slice(20);
        } else {
          return;
        }
        localStorage.setItem(key, visitorId);
      }
    } catch (_) {
      // Do not bill an ephemeral visitor ID: without durable storage, repeat
      // page loads could be counted as separate people.
      return;
    }
    sending = true;
    fetch(api + encodeURIComponent(campaign) + "?zone=" + encodeURIComponent(zone) +
      "&t=" + encodeURIComponent(token), {
        method: "POST", mode: "cors", credentials: "omit", keepalive: true,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ visitor_id: visitorId })
      }).then(function (response) {
        if (response.ok || [400, 403, 409].indexOf(response.status) !== -1) {
          finished = true;
          cleanUrl();
        }
      }).catch(function () {
        // Keep the signed token for a safe retry after connectivity returns.
      }).finally(function () { sending = false; });
  }
  window.addEventListener("shopno:advertising-consent", attempt);
  window.addEventListener("shopno:consent-updated", attempt);
  window.addEventListener("online", attempt);
  attempt();
})();
"""
    return Response(js, media_type="application/javascript",
                    headers={"Cache-Control": "public, max-age=300", "X-Content-Type-Options": "nosniff"})


async def _retry_pending_publisher_payouts(max_publishers: int = 5):
    """Retry durable publisher wallet credits even when no new traffic arrives."""
    async with SessionLocal() as session:
        rows = (await session.execute(text("""SELECT p.publisher_id, p.currency,
                MIN(p.created_at) AS oldest
            FROM traffic_publisher_payouts p
            WHERE p.status='pending'
               OR (p.status='processing'
                   AND p.processing_at < now() - interval '5 minutes')
            GROUP BY p.publisher_id, p.currency
            ORDER BY oldest
            LIMIT :limit"""), {"limit": max(1, min(int(max_publishers), 10))})).mappings().all()
    for row in rows:
        await _auto_settle_publisher_earnings(str(row["publisher_id"]), row["currency"])
    return len(rows)


async def _auto_settle_publisher_earnings(publisher_id: str, currency: str):
    """Automatically batch and settle earnings once a publisher reaches 5 currency units.

    Unassigned accruals are locked and attached to a durable payout before the
    payment service is called. Failed or interrupted payouts remain retryable
    with the same idempotency key; the admin settlement action can force smaller
    balances or retry any pending batch.
    """
    async with SessionLocal() as session:
        # Serialize threshold evaluation per publisher. Without this lock,
        # simultaneous background events can split one qualifying balance
        # into sub-threshold SKIP LOCKED slices and leave it unpaid.
        publisher_exists = await session.scalar(text(
            "SELECT id FROM publishers WHERE id=:publisher FOR UPDATE"
        ), {"publisher": publisher_id})
        if not publisher_exists:
            await session.rollback()
            return
        rows = (await session.execute(text("""SELECT id, amount_micros
            FROM traffic_publisher_earnings
            WHERE publisher_id=:publisher AND currency=:currency AND payout_id IS NULL
            ORDER BY created_at LIMIT 5000 FOR UPDATE SKIP LOCKED"""),
            {"publisher": publisher_id, "currency": currency})).mappings().all()
        if sum(int(row["amount_micros"]) for row in rows) >= 5_000_000:
            payout_id = uuid4()
            amount_micros = sum(int(row["amount_micros"]) for row in rows)
            await session.execute(text("""INSERT INTO traffic_publisher_payouts
                (id, publisher_id, currency, amount_micros, idempotency_key, status)
                VALUES (:id, :publisher, :currency, :amount, :key, 'pending')"""),
                {"id": payout_id, "publisher": publisher_id, "currency": currency,
                 "amount": amount_micros, "key": f"traffic-publisher-payout:{payout_id}"})
            for row in rows:
                await session.execute(text("""UPDATE traffic_publisher_earnings
                    SET payout_id=:payout WHERE id=:id AND payout_id IS NULL"""),
                    {"payout": payout_id, "id": row["id"]})
            await session.commit()
        else:
            await session.rollback()

        # Reclaim stale work and atomically claim this publisher's next
        # bounded batch before calling the wallet service outside the DB lock.
        await session.execute(text("""UPDATE traffic_publisher_payouts
            SET status='pending', processing_at=NULL
            WHERE publisher_id=:publisher AND currency=:currency
              AND status='processing' AND processing_at < now() - interval '5 minutes'"""),
            {"publisher": publisher_id, "currency": currency})
        pending = (await session.execute(text("""WITH candidates AS (
                SELECT id FROM traffic_publisher_payouts
                WHERE publisher_id=:publisher AND currency=:currency AND status='pending'
                ORDER BY created_at LIMIT 10 FOR UPDATE SKIP LOCKED
            )
            UPDATE traffic_publisher_payouts po
            SET status='processing', processing_at=now()
            FROM candidates c, publishers p
            WHERE po.id=c.id AND p.id=po.publisher_id
            RETURNING po.id, p.owner_user_id AS user_id,
                      po.currency, po.amount_micros, po.idempotency_key"""),
            {"publisher": publisher_id, "currency": currency})).mappings().all()
        await session.commit()
        for payout in pending:
            amount = (Decimal(payout["amount_micros"]) / Decimal("1000000")).quantize(Decimal("0.00000001"))
            try:
                async with httpx.AsyncClient(timeout=15) as client:
                    response = await client.post(
                        f"{settings.payment_service_url.rstrip('/')}/api/v1/internal/ad-network/wallet-operation",
                        headers={"X-Internal-Api-Key": settings.internal_api_key},
                        json={"tenant_id": "default", "user_id": str(payout["user_id"]),
                              "currency": payout["currency"], "amount": str(amount), "operation": "credit",
                              "idempotency_key": payout["idempotency_key"],
                              "reference": f"traffic-publisher-payout:{payout['id']}"},
                    )
                response.raise_for_status()
                payment_id = response.json()["transaction_id"]
                await session.execute(text("""UPDATE traffic_publisher_payouts
                    SET status='settled', payment_id=:payment, settled_at=now(), processing_at=NULL
                    WHERE id=:id AND status='processing'"""),
                    {"payment": payment_id, "id": payout["id"]})
                await session.commit()
            except (httpx.HTTPError, ValueError, KeyError):
                await session.rollback()
                await session.execute(text("""UPDATE traffic_publisher_payouts
                    SET status='pending', processing_at=NULL
                    WHERE id=:id AND status='processing'"""), {"id": payout["id"]})
                await session.commit()
                # Durable pending batch remains available for the next event or admin retry.
                continue
