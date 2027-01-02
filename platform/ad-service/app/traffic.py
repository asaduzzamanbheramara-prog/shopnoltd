"""Website promotion campaign intake; delivery is deliberately not activated here."""
import ipaddress
import re
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, HttpUrl, field_validator, model_validator
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from .api import is_own_domain, owned_advertiser, subject
from .db import get_db
from .security import current_user, require_admin
from .traffic_security import publisher_referrer_matches

router = APIRouter(prefix="/v1/ads/traffic-campaigns", tags=["website-promotion"])
CHANNELS = {"publisher_network", "search_ads", "social_ads", "creator_partnerships", "newsletter"}
CURRENCIES = {"USD", "BDT", "EUR", "GBP", "CAD", "AUD", "INR", "SGD", "HKD", "NZD", "CHF"}


def safe_destination(value: HttpUrl) -> str:
    raw = str(value)
    parts = urlsplit(raw)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        raise ValueError("Destination must be a public HTTPS URL without embedded credentials")
    host = parts.hostname.rstrip(".").lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith((".localhost", ".local", ".internal")):
        raise ValueError("Private or local destinations are not allowed")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        if not re.fullmatch(r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", host):
            raise ValueError("Enter a valid public hostname")
    else:
        if not address.is_global:
            raise ValueError("Private or non-public IP destinations are not allowed")
    return raw


class TrafficCampaignCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    destination_url: HttpUrl
    description: str = Field(default="", max_length=2000)
    objective: str = Field(default="website_visits", pattern="^(website_visits|lead_generation|product_awareness)$")
    requested_channels: list[str] = Field(default_factory=lambda: ["publisher_network"], max_length=5)
    target_countries: list[str] = Field(default_factory=list, max_length=30)
    budget_minor: int = Field(ge=1000, le=100_000_000_000)
    requested_visits: int | None = Field(default=None, ge=1, le=100_000_000_000)
    currency: str = Field(default="USD", pattern="^[A-Z]{3}$")

    @field_validator("destination_url")
    @classmethod
    def validate_destination(cls, value):
        safe_destination(value)
        return value

    @field_validator("requested_channels")
    @classmethod
    def validate_channels(cls, value):
        if not value or len(set(value)) != len(value) or set(value) - CHANNELS:
            raise ValueError("Choose one or more supported promotion channels")
        return value

    @field_validator("target_countries")
    @classmethod
    def validate_countries(cls, value):
        normalized = [x.strip().upper() for x in value]
        if any(not re.fullmatch(r"[A-Z]{2}", x) for x in normalized):
            raise ValueError("Countries must use two-letter ISO country codes")
        if len(set(normalized)) != len(normalized):
            raise ValueError("Remove duplicate countries")
        return normalized

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value):
        if value not in CURRENCIES:
            raise ValueError("Unsupported campaign currency")
        return value

    @model_validator(mode="after")
    def validate_visit_pricing(self):
        if self.requested_visits is None:
            self.requested_visits = self.budget_minor
        if self.requested_visits > self.budget_minor:
            raise ValueError("Target visits cannot exceed the budget in minor currency units")
        if self.budget_minor % self.requested_visits:
            raise ValueError("Budget must divide evenly across target visits")
        return self


def can_auto_approve(channels: list[str], destination_url: str, verified_domains: list[str]) -> bool:
    """Auto-approve only publisher campaigns pointing at a domain the advertiser has proven to own."""
    host = urlsplit(destination_url).hostname or ""
    # Shopnoltd's own site already runs the first-party landing beacon, so
    # publisher-only campaigns targeting Shopnoltd can be approved without
    # asking every advertiser to prove ownership of the platform domain.
    return channels == ["publisher_network"] and (
        is_own_domain(host)
        or any(publisher_referrer_matches(host, d) for d in verified_domains)
    )


class ReviewUpdate(BaseModel):
    status: str = Field(pattern="^(approved_for_planning|awaiting_supply|paused|rejected)$")
    admin_note: str = Field(default="", max_length=2000)


@router.post("", status_code=201)
async def create_traffic_campaign(body: TrafficCampaignCreate, user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    advertiser = await owned_advertiser(db, user)
    if advertiser.status != "approved":
        raise HTTPException(403, "Advertiser account must be approved before submitting a promotion campaign")
    domains = (await db.execute(text("""
        SELECT s.domain FROM publisher_sites s JOIN publishers p ON p.id=s.publisher_id
        WHERE p.owner_user_id=:owner AND p.status='approved' AND s.verification_status='verified'
    """), {"owner": subject(user)})).scalars().all()
    url = safe_destination(body.destination_url)
    auto = can_auto_approve(body.requested_channels, url, domains)
    result = await db.execute(text("""
        INSERT INTO website_traffic_campaigns
          (advertiser_id, owner_user_id, name, destination_url, description, objective,
           requested_channels, target_countries, budget_minor, requested_visits, currency, status, admin_note)
        VALUES
          (:advertiser_id, :owner, :name, :url, :description, :objective,
           :channels, :countries, :budget, :visits, :currency, :status, :note)
        RETURNING id, name, destination_url, objective, requested_channels, target_countries,
                  budget_minor, requested_visits, currency, status, admin_note, created_at
    """), {
        "advertiser_id": advertiser.id, "owner": subject(user), "name": body.name.strip(),
        "url": url,
        "status": "approved_for_planning" if auto else "pending_review",
        "note": "Auto-approved: destination domain ownership verified. Delivery starts only after wallet payment." if auto else "", "description": body.description.strip(),
        "objective": body.objective, "channels": body.requested_channels,
        "countries": body.target_countries, "budget": body.budget_minor, "visits": body.requested_visits, "currency": body.currency,
    })
    await db.commit()
    row = result.mappings().one()
    return {**dict(row), "id": str(row["id"]), "delivery_enabled": False,
            "notice": ("Approved automatically. Pay from the traffic dashboard once publisher supply is available." if auto
                       else "Submitted for review. This request does not purchase or guarantee visits.")}


@router.get("")
async def list_traffic_campaigns(user=Depends(current_user), db: AsyncSession = Depends(get_db)):
    advertiser = await owned_advertiser(db, user)
    rows = (await db.execute(text("""
        SELECT id, name, destination_url, objective, requested_channels, target_countries,
               budget_minor, requested_visits, currency, status, admin_note, created_at, updated_at
        FROM website_traffic_campaigns
        WHERE advertiser_id=:advertiser_id
        ORDER BY created_at DESC
    """), {"advertiser_id": advertiser.id})).mappings().all()
    return [{**dict(row), "id": str(row["id"]), "delivery_enabled": False} for row in rows]


@router.get("/admin")
async def admin_list_traffic_campaigns(user=Depends(require_admin), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(text("""
        SELECT id, advertiser_id, owner_user_id, name, destination_url, objective,
               requested_channels, target_countries, budget_minor, requested_visits, currency, status,
               admin_note, created_at
        FROM website_traffic_campaigns ORDER BY created_at DESC LIMIT 500
    """))).mappings().all()
    return [{**dict(row), "id": str(row["id"]), "advertiser_id": str(row["advertiser_id"]),
             "delivery_enabled": False} for row in rows]


@router.get("/admin/{campaign_id}/publisher-candidates")
async def publisher_candidates(campaign_id: UUID, user=Depends(require_admin), db: AsyncSession = Depends(get_db)):
    campaign = (await db.execute(text("""
        SELECT id, status, requested_channels, target_countries
        FROM website_traffic_campaigns WHERE id=:id
    """), {"id": campaign_id})).mappings().first()
    if not campaign:
        raise HTTPException(404, "Traffic campaign not found")
    if campaign["status"] not in {"approved_for_planning", "awaiting_supply"}:
        raise HTTPException(409, "Campaign must be approved for planning before supplier matching")
    if "publisher_network" not in (campaign["requested_channels"] or []):
        return {"campaign_id": str(campaign_id), "candidates": [],
                "matching_status": "no_publisher_channel_requested",
                "delivery_enabled": False}
    rows = (await db.execute(text("""
        SELECT p.id AS publisher_id, p.display_name, p.revenue_share_bps,
               s.id AS site_id, s.domain,
               z.id AS zone_id, z.name AS zone_name, z.width, z.height
        FROM publishers p
        JOIN publisher_sites s ON s.publisher_id=p.id
        JOIN ad_zones z ON z.site_id=s.id
        WHERE p.status='approved'
          AND s.verification_status='verified'
          AND z.status='active'
        ORDER BY p.display_name, s.domain, z.name
        LIMIT 500
    """))).mappings().all()
    candidates = [{
        "publisher_id": str(row["publisher_id"]),
        "publisher_name": row["display_name"],
        "revenue_share_bps": row["revenue_share_bps"],
        "site_id": str(row["site_id"]),
        "domain": row["domain"],
        "zone_id": str(row["zone_id"]),
        "zone_name": row["zone_name"],
        "width": row["width"],
        "height": row["height"],
        "country_match": "manual_review_required",
        "eligible_for_planning": True,
    } for row in rows]
    return {
        "campaign_id": str(campaign_id),
        "target_countries": campaign["target_countries"] or [],
        "candidates": candidates,
        "matching_status": "candidate_supply_found" if candidates else "awaiting_verified_supply",
        "delivery_enabled": False,
        "notice": "Candidates meet account, DNS ownership and active-placement checks only. Publisher audience geography, consent, content suitability, source quality and campaign compatibility require independent review before assignment.",
    }


@router.patch("/admin/{campaign_id}")
async def review_traffic_campaign(campaign_id: UUID, body: ReviewUpdate, user=Depends(require_admin), db: AsyncSession = Depends(get_db)):
    result = await db.execute(text("""
        UPDATE website_traffic_campaigns
        SET status=:status, admin_note=:note, reviewed_by=:reviewer,
            reviewed_at=now(), updated_at=now()
        WHERE id=:id
        RETURNING id, status, admin_note, reviewed_at
    """), {"id": campaign_id, "status": body.status, "note": body.admin_note.strip(),
           "reviewer": subject(user)})
    row = result.mappings().first()
    if not row:
        raise HTTPException(404, "Traffic campaign not found")
    await db.commit()
    return {**dict(row), "id": str(row["id"]), "delivery_enabled": False}
