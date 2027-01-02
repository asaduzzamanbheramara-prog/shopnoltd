from decimal import Decimal
import ipaddress
import json
import re
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
import dns.asyncresolver

from .config import settings
from .db import get_db
from .models import AdZone, Advertiser, Campaign, CampaignFunding, Creative, Publisher, PublisherSite
from .schemas import CampaignCreate, CreativeCreate, ExternalAdPolicyUpdate, OwnerCreate, SiteCreate, ZoneCreate
from .security import current_user, is_admin, require_admin

router = APIRouter(prefix="/v1/ads", tags=["advertising"])


OWN_DOMAIN = "shopnoltd.dpdns.org"


def is_own_domain(domain: str) -> bool:
    return domain == OWN_DOMAIN or domain.endswith("." + OWN_DOMAIN)


async def auto_verify_own_site(db: AsyncSession, site: PublisherSite) -> None:
    """Platform admins need no DNS proof for the platform's own hostnames."""
    site.verification_method = "admin"
    site.verification_status = "verified"
    await db.flush()
    if not await db.scalar(select(AdZone.id).where(AdZone.site_id == site.id).limit(1)):
        db.add(AdZone(site_id=site.id, name="Main placement", width=300, height=250))


def subject(user: dict) -> str:
    return str(user["sub"])


async def owned_advertiser(db: AsyncSession, user: dict) -> Advertiser:
    row = await db.scalar(select(Advertiser).where(Advertiser.owner_user_id == subject(user)))
    if not row:
        raise HTTPException(404, "Advertiser account not found")
    return row


async def owned_publisher(db: AsyncSession, user: dict) -> Publisher:
    row = await db.scalar(select(Publisher).where(Publisher.owner_user_id == subject(user)))
    if not row:
        raise HTTPException(404, "Publisher account not found")
    return row


@router.post("/advertisers", status_code=201)
async def register_advertiser(body: OwnerCreate, user=Depends(current_user), db=Depends(get_db)):
    existing = await db.scalar(select(Advertiser).where(Advertiser.owner_user_id == subject(user)))
    if existing:
        raise HTTPException(409, "Advertiser account already exists")
    # Registration is automatic; each campaign is still checked before it can be paid.
    row = Advertiser(owner_user_id=subject(user), legal_name=body.display_name, status="approved")
    db.add(row)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "Advertiser account already exists") from None
    await db.refresh(row)
    return {"id": str(row.id), "status": row.status, "legal_name": row.legal_name}


@router.get("/advertisers/me")
async def get_advertiser(user=Depends(current_user), db=Depends(get_db)):
    row = await owned_advertiser(db, user)
    return {"id": str(row.id), "status": row.status, "legal_name": row.legal_name}


@router.post("/publishers", status_code=201)
async def register_publisher(body: OwnerCreate, user=Depends(current_user), db=Depends(get_db)):
    existing = await db.scalar(select(Publisher).where(Publisher.owner_user_id == subject(user)))
    if existing:
        raise HTTPException(409, "Publisher account already exists")
    row = Publisher(owner_user_id=subject(user), display_name=body.display_name)
    db.add(row)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "Publisher account already exists") from None
    await db.refresh(row)
    return {"id": str(row.id), "status": row.status, "display_name": row.display_name}


@router.get("/publishers/me")
async def get_publisher(user=Depends(current_user), db=Depends(get_db)):
    row = await owned_publisher(db, user)
    return {"id": str(row.id), "status": row.status, "display_name": row.display_name, "revenue_share_bps": row.revenue_share_bps}


@router.get("/publishers/sites")
async def list_publisher_sites(user=Depends(current_user), db=Depends(get_db)):
    publisher = await owned_publisher(db, user)
    rows = (await db.execute(text("""
        SELECT s.id, s.domain, s.verification_status, s.verification_token, s.created_at,
               COALESCE(jsonb_agg(jsonb_build_object(
                   'id', z.id, 'name', z.name, 'width', z.width,
                   'height', z.height, 'status', z.status
               )) FILTER (WHERE z.id IS NOT NULL), '[]'::jsonb) AS zones
        FROM publisher_sites s
        LEFT JOIN ad_zones z ON z.site_id=s.id
        WHERE s.publisher_id=:publisher_id
        GROUP BY s.id
        ORDER BY s.created_at DESC
    """), {"publisher_id": publisher.id})).mappings().all()
    return [{**dict(row), "id": str(row["id"])} for row in rows]


@router.get("/admin/inventory")
async def admin_verified_inventory(user=Depends(require_admin), db=Depends(get_db)):
    rows = (await db.execute(text("""
        SELECT p.id AS publisher_id, p.display_name, p.status AS publisher_status,
               s.id AS site_id, s.domain, s.verification_status,
               z.id AS zone_id, z.name AS zone_name, z.width, z.height, z.status AS zone_status
        FROM publishers p
        JOIN publisher_sites s ON s.publisher_id=p.id
        LEFT JOIN ad_zones z ON z.site_id=s.id
        WHERE p.status='approved' AND s.verification_status='verified'
        ORDER BY p.display_name, s.domain, z.name
        LIMIT 1000
    """))).mappings().all()
    return [{**dict(row), "publisher_id": str(row["publisher_id"]),
             "site_id": str(row["site_id"]),
             "zone_id": str(row["zone_id"]) if row["zone_id"] else None}
            for row in rows]


@router.post("/publishers/sites", status_code=201)
async def create_site(body: SiteCreate, user=Depends(current_user), db=Depends(get_db)):
    publisher = await owned_publisher(db, user)
    domain = body.domain.strip().lower().rstrip(".")
    if publisher.status not in {"pending", "approved"}:
        raise HTTPException(403, "Publisher account is not eligible for domain verification")
    existing = await db.scalar(select(PublisherSite).where(PublisherSite.publisher_id == publisher.id, PublisherSite.domain == domain))
    if existing:
        raise HTTPException(409, "Site already registered")
    import secrets
    row = PublisherSite(
        publisher_id=publisher.id,
        domain=domain,
        verification_method="dns",
        verification_token=secrets.token_urlsafe(32),
    )
    db.add(row)
    if is_admin(user) and is_own_domain(domain):
        await auto_verify_own_site(db, row)
        publisher.status = "approved"
    await db.commit()
    await db.refresh(row)
    return {"id": str(row.id), "domain": row.domain, "verification_status": row.verification_status,
            "publisher_status": publisher.status, "verification_token": row.verification_token}


@router.post("/publishers/sites/{site_id}/verify")
async def verify_site(site_id: UUID, user=Depends(current_user), db=Depends(get_db)):
    publisher = await owned_publisher(db, user)
    site = await db.scalar(select(PublisherSite).where(PublisherSite.id == site_id, PublisherSite.publisher_id == publisher.id))
    if not site:
        raise HTTPException(404, "Site not found")
    if publisher.status not in {"pending", "approved"}:
        raise HTTPException(403, "Publisher account is not eligible for domain verification")
    record_name = f"_shopnoltd-verify.{site.domain}".rstrip(".")
    if is_admin(user) and is_own_domain(site.domain):
        await auto_verify_own_site(db, site)
        publisher.status = "approved"
        await db.commit()
        return {"id": str(site.id), "domain": site.domain, "verification_status": site.verification_status, "publisher_status": publisher.status, "record_name": record_name}
    resolver = dns.asyncresolver.Resolver()
    resolver.timeout = 3.0
    resolver.lifetime = 5.0
    try:
        answers = await resolver.resolve(record_name, "TXT")
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer, dns.resolver.NoNameservers, dns.exception.Timeout):
        site.verification_status = "failed"
        await db.commit()
        raise HTTPException(422, f"DNS TXT verification record not found at {record_name}") from None
    token = site.verification_token
    values = {"".join(part.decode("utf-8") if isinstance(part, bytes) else part for part in r.strings) for r in answers}
    if token not in values:
        site.verification_status = "failed"
        await db.commit()
        raise HTTPException(422, "DNS TXT verification token does not match")
    site.verification_method = "dns"
    site.verification_status = "verified"
    # DNS proof is the publisher ownership gate. Approve pending publisher
    # accounts automatically only after they prove control of a public domain.
    publisher.status = "approved"
    await db.commit()
    return {"id": str(site.id), "domain": site.domain, "verification_status": site.verification_status, "publisher_status": publisher.status, "record_name": record_name}


@router.post("/publishers/sites/{site_id}/zones", status_code=201)
async def create_zone(site_id: UUID, body: ZoneCreate, user=Depends(current_user), db=Depends(get_db)):
    publisher = await owned_publisher(db, user)
    site = await db.scalar(select(PublisherSite).where(PublisherSite.id == site_id, PublisherSite.publisher_id == publisher.id))
    if not site:
        raise HTTPException(404, "Site not found")
    if publisher.status != "approved":
        raise HTTPException(403, "Publisher account must remain approved before creating ad zones")
    if site.verification_status != "verified":
        raise HTTPException(403, "Site ownership must be verified before creating ad zones")
    row = AdZone(site_id=site.id, name=body.name.strip(), width=body.width, height=body.height)
    db.add(row)
    try:
        await db.commit()
    except Exception:
        await db.rollback()
        raise HTTPException(409, "Ad zone already exists") from None
    await db.refresh(row)
    return {"id": str(row.id), "name": row.name, "width": row.width, "height": row.height, "status": row.status}


@router.post("/campaigns", status_code=201)
async def create_campaign(body: CampaignCreate, user=Depends(current_user), db=Depends(get_db)):
    advertiser = await owned_advertiser(db, user)
    if advertiser.status != "approved":
        raise HTTPException(403, "Advertiser account must be approved before creating campaigns")
    if body.ends_at <= body.starts_at:
        raise HTTPException(422, "ends_at must be after starts_at")
    row = Campaign(advertiser_id=advertiser.id, **body.model_dump())
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return {"id": str(row.id), "status": row.status, "budget_minor": row.budget_minor, "currency": row.currency}


@router.post("/campaigns/{campaign_id}/fund")
async def fund_campaign(campaign_id: UUID, user=Depends(current_user), db=Depends(get_db)):
    """Charge the advertiser wallet once for the campaign budget.

    Funding is a durable saga: the intent is committed before the external
    debit, and payment-service idempotency makes retries safe after crashes or
    network timeouts.
    """
    advertiser = await owned_advertiser(db, user)
    campaign = await db.scalar(
        select(Campaign).where(Campaign.id == campaign_id, Campaign.advertiser_id == advertiser.id).with_for_update()
    )
    if not campaign:
        raise HTTPException(404, "Campaign not found")
    if campaign.status != "approved":
        raise HTTPException(409, "Campaign must be approved before funding")

    funding = await db.scalar(select(CampaignFunding).where(CampaignFunding.campaign_id == campaign.id))
    if funding is None:
        funding = CampaignFunding(
            campaign_id=campaign.id,
            advertiser_user_id=subject(user),
            amount_minor=campaign.budget_minor,
            currency=campaign.currency,
            idempotency_key=f"ad-campaign-fund:{campaign.id}",
            status="pending",
        )
        db.add(funding)
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            funding = await db.scalar(select(CampaignFunding).where(CampaignFunding.campaign_id == campaign.id))
            if funding is None:
                raise HTTPException(409, "Funding intent conflict")
    elif funding.advertiser_user_id != subject(user):
        raise HTTPException(403, "Campaign funding ownership mismatch")

    if funding.status == "charged":
        return {"campaign_id": str(campaign.id), "status": "funded", "amount_minor": funding.amount_minor, "currency": funding.currency, "payment_id": str(funding.payment_id)}

    if funding.status == "failed":
        raise HTTPException(409, funding.error_detail or "Campaign funding previously failed")

    amount_major = (Decimal(funding.amount_minor) / Decimal("100")).quantize(Decimal("0.00000001"))
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                f"{settings.payment_service_url.rstrip('/')}/api/v1/internal/ad-network/wallet-operation",
                headers={"X-Internal-Api-Key": settings.internal_api_key},
                json={
                    "tenant_id": "default",
                    "user_id": subject(user),
                    "currency": funding.currency,
                    "amount": str(amount_major),
                    "operation": "debit",
                    "idempotency_key": funding.idempotency_key,
                    "reference": f"ad-campaign:{campaign.id}",
                },
            )
        response.raise_for_status()
        payment = response.json()
    except httpx.HTTPStatusError as exc:
        detail = exc.response.text[:500]
        if 400 <= exc.response.status_code < 500 and exc.response.status_code != 409:
            funding.status = "failed"
            funding.error_detail = f"payment-service rejected funding: {detail}"
            await db.commit()
            raise HTTPException(502, "Campaign funding request was rejected") from None
        # Insufficient funds (409) and transient 5xx responses remain pending.
        # Retrying with the same idempotency key is safe.
        raise HTTPException(503, "Campaign funding remains retryable") from None
    except (httpx.HTTPError, ValueError) as exc:
        # Leave pending so the exact same idempotency key can safely be retried.
        raise HTTPException(503, "Payment service unavailable; funding remains retryable") from exc

    funding.payment_id = UUID(payment["transaction_id"])
    funding.status = "charged"
    funding.error_detail = None
    await db.commit()
    return {
        "campaign_id": str(campaign.id),
        "status": "funded",
        "amount_minor": funding.amount_minor,
        "currency": funding.currency,
        "payment_id": str(funding.payment_id),
    }


@router.post("/campaigns/{campaign_id}/activate")
async def activate_campaign(campaign_id: UUID, user=Depends(current_user), db=Depends(get_db)):
    """Activate only a funded campaign with at least one approved creative."""
    advertiser = await owned_advertiser(db, user)
    campaign = await db.scalar(
        select(Campaign).where(
            Campaign.id == campaign_id,
            Campaign.advertiser_id == advertiser.id,
        ).with_for_update()
    )
    if not campaign:
        raise HTTPException(404, "Campaign not found")
    if campaign.status != "approved":
        raise HTTPException(409, f"Campaign cannot be activated from status '{campaign.status}'")

    funding = await db.scalar(select(CampaignFunding).where(CampaignFunding.campaign_id == campaign.id))
    if not funding or funding.status != "charged":
        raise HTTPException(409, "Campaign must be fully funded before activation")

    approved_creative = await db.scalar(
        select(Creative.id).where(
            Creative.campaign_id == campaign.id,
            Creative.status == "approved",
        ).limit(1)
    )
    if not approved_creative:
        raise HTTPException(409, "At least one approved creative is required before activation")

    campaign.status = "active"
    await db.commit()
    return {"id": str(campaign.id), "status": campaign.status, "funding_status": funding.status}


@router.get("/campaigns")
async def list_campaigns(user=Depends(current_user), db=Depends(get_db)):
    advertiser = await owned_advertiser(db, user)
    rows = (await db.scalars(select(Campaign).where(Campaign.advertiser_id == advertiser.id).order_by(Campaign.created_at.desc()))).all()
    return [{"id": str(x.id), "name": x.name, "status": x.status, "budget_minor": x.budget_minor, "spent_minor": x.spent_minor, "currency": x.currency} for x in rows]


@router.post("/creatives", status_code=201)
async def create_creative(body: CreativeCreate, user=Depends(current_user), db=Depends(get_db)):
    advertiser = await owned_advertiser(db, user)
    campaign = await db.scalar(select(Campaign).where(Campaign.id == body.campaign_id, Campaign.advertiser_id == advertiser.id))
    if not campaign:
        raise HTTPException(404, "Campaign not found")
    row = Creative(campaign_id=campaign.id, **{**body.model_dump(exclude={"campaign_id"}), "asset_url": str(body.asset_url), "click_url": str(body.click_url)})
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return {"id": str(row.id), "status": row.status, "campaign_id": str(row.campaign_id)}


@router.post("/serve")
async def serve(site_id: UUID, zone_id: UUID, db=Depends(get_db)):
    """Public, fail-closed inventory check for publisher ad tags.

    This endpoint intentionally does not require a normal user JWT. Publisher
    inventory remains protected by verified site ownership and approved
    publisher state, while paid serving stays disabled until the financial,
    consent/privacy, fraud, signing, and event-ledger gates are complete.
    """
    eligible = await db.scalar(select(AdZone.id).join(PublisherSite, PublisherSite.id == AdZone.site_id).join(Publisher, Publisher.id == PublisherSite.publisher_id).where(
        AdZone.id == zone_id,
        PublisherSite.id == site_id,
        AdZone.status == "active",
        PublisherSite.verification_status == "verified",
        Publisher.status == "approved",
    ).limit(1))
    if not eligible:
        return {"fill": False, "reason": "INVENTORY_NOT_ELIGIBLE"}
    return {"fill": False, "reason": "PAID_SERVING_NOT_ENABLED"}


@router.get("/admin/advertisers")
async def admin_advertisers(user=Depends(require_admin), db=Depends(get_db)):
    rows = (await db.scalars(select(Advertiser).order_by(Advertiser.created_at.desc()))).all()
    return [{"id": str(x.id), "owner_user_id": x.owner_user_id, "legal_name": x.legal_name, "status": x.status} for x in rows]


@router.post("/admin/advertisers/{advertiser_id}/approve")
async def approve_advertiser(advertiser_id: UUID, user=Depends(require_admin), db=Depends(get_db)):
    row = await db.get(Advertiser, advertiser_id)
    if not row:
        raise HTTPException(404, "Advertiser not found")
    row.status = "approved"
    await db.commit()
    return {"id": str(row.id), "status": row.status}


@router.get("/admin/campaigns")
async def admin_campaigns(user=Depends(require_admin), db=Depends(get_db)):
    rows = (await db.scalars(select(Campaign).order_by(Campaign.created_at.desc()))).all()
    return [{
        "id": str(x.id), "advertiser_id": str(x.advertiser_id), "name": x.name,
        "status": x.status, "budget_minor": x.budget_minor,
        "spent_minor": x.spent_minor, "currency": x.currency,
        "starts_at": x.starts_at.isoformat(), "ends_at": x.ends_at.isoformat(),
    } for x in rows]


@router.post("/admin/campaigns/{campaign_id}/approve")
async def approve_campaign(campaign_id: UUID, user=Depends(require_admin), db=Depends(get_db)):
    row = await db.get(Campaign, campaign_id)
    if not row:
        raise HTTPException(404, "Campaign not found")
    if row.status not in {"draft", "pending"}:
        raise HTTPException(409, f"Campaign cannot be approved from status '{row.status}'")
    if row.budget_minor <= 0:
        raise HTTPException(422, "Campaign budget must be greater than zero before approval")
    row.status = "approved"
    await db.commit()
    return {"id": str(row.id), "status": row.status}


@router.get("/admin/creatives")
async def admin_creatives(user=Depends(require_admin), db=Depends(get_db)):
    rows = (await db.scalars(select(Creative).order_by(Creative.created_at.desc()))).all()
    return [{
        "id": str(x.id), "campaign_id": str(x.campaign_id), "name": x.name,
        "status": x.status, "mime_type": x.mime_type,
        "width": x.width, "height": x.height,
    } for x in rows]


@router.post("/admin/creatives/{creative_id}/approve")
async def approve_creative(creative_id: UUID, user=Depends(require_admin), db=Depends(get_db)):
    row = await db.get(Creative, creative_id)
    if not row:
        raise HTTPException(404, "Creative not found")
    campaign = await db.get(Campaign, row.campaign_id)
    if not campaign or campaign.status not in {"approved", "active"}:
        raise HTTPException(409, "Campaign must be approved before creative approval")
    if row.status != "pending":
        raise HTTPException(409, f"Creative cannot be approved from status '{row.status}'")
    row.status = "approved"
    await db.commit()
    return {"id": str(row.id), "status": row.status}


@router.get("/admin/publishers")
async def admin_publishers(user=Depends(require_admin), db=Depends(get_db)):
    rows = (await db.scalars(select(Publisher).order_by(Publisher.created_at.desc()))).all()
    return [{"id": str(x.id), "owner_user_id": x.owner_user_id, "display_name": x.display_name, "status": x.status, "revenue_share_bps": x.revenue_share_bps} for x in rows]


@router.post("/admin/publishers/{publisher_id}/approve")
async def approve_publisher(publisher_id: UUID, user=Depends(require_admin), db=Depends(get_db)):
    row = await db.get(Publisher, publisher_id)
    if not row:
        raise HTTPException(404, "Publisher not found")
    row.status = "approved"
    await db.commit()
    return {"id": str(row.id), "status": row.status}


# External publisher networks are controlled per exact hostname. Wildcards are
# intentionally unsupported: a newly-created subdomain must be reviewed before
# any third-party script can load there.
_ALLOWED_NETWORKS = {"adsense", "adsterra", "monetag", "profiton"}
_ALLOWED_PLACEMENTS = {"home", "services", "blog", "feed", "downloads"}


def normalize_ad_hostname(value: str) -> str:
    raw = (value or "").strip().rstrip(".")
    if "://" in raw or "/" in raw or ":" in raw or "*" in raw:
        raise HTTPException(422, "Enter a hostname only; wildcards, schemes, ports and paths are not allowed")
    try:
        host = raw.encode("idna").decode("ascii").lower()
    except UnicodeError:
        raise HTTPException(422, "Invalid internationalized hostname") from None
    if len(host) > 253 or "." not in host:
        raise HTTPException(422, "Enter a fully-qualified domain or subdomain")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise HTTPException(422, "IP addresses cannot be registered as advertising hosts")
    labels = host.split(".")
    if any(not label or len(label) > 63 or not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", label) for label in labels):
        raise HTTPException(422, "Invalid hostname")
    return host


def validate_ad_policy(hostname: str, body: ExternalAdPolicyUpdate) -> tuple[dict, dict]:
    unknown_networks = set(body.networks) - _ALLOWED_NETWORKS
    unknown_placements = set(body.placements) - _ALLOWED_PLACEMENTS
    if unknown_networks or unknown_placements:
        raise HTTPException(422, "Unknown advertising network or placement")
    networks = {key: bool(body.networks.get(key, False)) for key in sorted(_ALLOWED_NETWORKS)}
    placements = {key: bool(body.placements.get(key, False)) for key in sorted(_ALLOWED_PLACEMENTS)}
    # The Monetag publisher dashboard has verified shopnoltd.dpdns.org.
    # Keep delivery on ordinary public content placements only; the shared
    # placement resolver excludes authentication, account, financial and admin routes.
    if networks["monetag"]:
        if hostname != "shopnoltd.dpdns.org":
            raise HTTPException(409, "Monetag is approved only for shopnoltd.dpdns.org")
        allowed_monetag_placements = {"home", "services", "blog", "downloads"}
        if not any(placements[key] for key in allowed_monetag_placements):
            raise HTTPException(409, "Monetag may run only on public home, services, blog or downloads placements")
    if networks["profiton"] and hostname != "shopnoltd.dpdns.org":
        raise HTTPException(409, "ProfitOn is currently approved only for shopnoltd.dpdns.org; verify the additional host with ProfitOn before enabling it")
    return networks, placements


@router.get("/config")
async def public_external_ad_config(domain: str, db: AsyncSession = Depends(get_db)):
    hostname = normalize_ad_hostname(domain)
    row = (await db.execute(text("""
        SELECT hostname, enabled, networks, placements
        FROM external_ad_policies WHERE hostname=:hostname
    """), {"hostname": hostname})).mappings().first()
    if not row:
        return {
            "hostname": hostname, "enabled": False,
            "networks": {key: False for key in sorted(_ALLOWED_NETWORKS)},
            "placements": {key: False for key in sorted(_ALLOWED_PLACEMENTS)},
        }
    return {
        "hostname": row["hostname"], "enabled": bool(row["enabled"]),
        "networks": row["networks"], "placements": row["placements"],
    }


@router.get("/admin/external-policies")
async def list_external_ad_policies(user=Depends(require_admin), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(text("""
        SELECT hostname, enabled, networks, placements, updated_by, updated_at
        FROM external_ad_policies ORDER BY hostname
    """))).mappings().all()
    return [{
        "hostname": row["hostname"], "enabled": bool(row["enabled"]),
        "networks": row["networks"], "placements": row["placements"],
        "updated_by": row["updated_by"],
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
    } for row in rows]


@router.put("/admin/external-policies/{hostname}")
async def upsert_external_ad_policy(
    hostname: str,
    body: ExternalAdPolicyUpdate,
    user=Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    host = normalize_ad_hostname(hostname)
    networks, placements = validate_ad_policy(host, body)
    result = await db.execute(text("""
        INSERT INTO external_ad_policies(hostname, enabled, networks, placements, updated_by, updated_at)
        VALUES (:hostname, :enabled, CAST(:networks AS jsonb), CAST(:placements AS jsonb), :actor, now())
        ON CONFLICT(hostname) DO UPDATE SET
          enabled=EXCLUDED.enabled, networks=EXCLUDED.networks,
          placements=EXCLUDED.placements, updated_by=EXCLUDED.updated_by,
          updated_at=now()
        RETURNING hostname, enabled, networks, placements, updated_by, updated_at
    """), {
        "hostname": host, "enabled": body.enabled,
        "networks": json.dumps(networks), "placements": json.dumps(placements),
        "actor": subject(user),
    })
    row = result.mappings().one()
    await db.execute(text("""
        INSERT INTO external_ad_policy_audit(hostname, actor_user_id, enabled, networks, placements)
        VALUES (:hostname, :actor, :enabled, CAST(:networks AS jsonb), CAST(:placements AS jsonb))
    """), {
        "hostname": host, "actor": subject(user), "enabled": body.enabled,
        "networks": json.dumps(networks), "placements": json.dumps(placements),
    })
    await db.commit()
    return {
        "hostname": row["hostname"], "enabled": bool(row["enabled"]),
        "networks": row["networks"], "placements": row["placements"],
        "updated_by": row["updated_by"],
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
    }
