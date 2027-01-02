import os
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost/test")

from pydantic import ValidationError
import pytest

from app.traffic import TrafficCampaignCreate

def payload(**overrides):
    data = {
        "name": "Regional launch",
        "destination_url": "https://example.com/landing",
        "objective": "website_visits",
        "requested_channels": ["publisher_network"],
        "target_countries": ["BD"],
        "budget_minor": 100000,
        "requested_visits": 1000,
        "currency": "BDT",
    }
    data.update(overrides)
    return data

def test_bangladesh_campaign_accepts_bdt_and_iso_country():
    campaign = TrafficCampaignCreate(**payload())
    assert campaign.currency == "BDT"
    assert campaign.target_countries == ["BD"]
    assert campaign.requested_visits == 1000

def test_worldwide_campaign_can_leave_country_list_empty():
    campaign = TrafficCampaignCreate(**payload(target_countries=[], currency="USD", budget_minor=2500, requested_visits=2500))
    assert campaign.target_countries == []
    assert campaign.requested_visits == 2500

def test_legacy_campaign_defaults_to_one_minor_unit_per_visit():
    campaign = TrafficCampaignCreate(**payload(currency="USD", budget_minor=2500, requested_visits=None))
    assert campaign.requested_visits == 2500

def test_visit_target_must_divide_budget_exactly():
    with pytest.raises(ValidationError):
        TrafficCampaignCreate(**payload(budget_minor=2500, requested_visits=1000))

def test_visit_target_cannot_exceed_budget_minor_units():
    with pytest.raises(ValidationError):
        TrafficCampaignCreate(**payload(budget_minor=1000, requested_visits=1001))

def test_unsupported_currency_is_rejected():
    with pytest.raises(ValidationError):
        TrafficCampaignCreate(**payload(currency="JPY"))



def test_publisher_payout_workers_use_bounded_claims_and_recovery_lease():
    from pathlib import Path
    delivery = (Path(__file__).parents[1] / "app" / "delivery.py").read_text()
    assert "LIMIT 10 FOR UPDATE SKIP LOCKED" in delivery
    assert "processing_at < now() - interval '5 minutes'" in delivery
    assert "SET status='processing', processing_at=now()" in delivery


def test_automatic_settlement_serializes_publisher_threshold_check():
    from pathlib import Path
    delivery = (Path(__file__).parents[1] / "app" / "delivery.py").read_text()
    auto_settlement = delivery.split("async def _auto_settle_publisher_earnings", 1)[1]
    assert "SELECT id FROM publishers WHERE id=:publisher FOR UPDATE" in auto_settlement
    assert "WHERE publisher_id=:publisher AND currency=:currency AND payout_id IS NULL" in auto_settlement


def test_automatic_payout_uses_same_recovery_lease_and_larger_bounded_threshold_scan():
    from pathlib import Path
    delivery = (Path(__file__).parents[1] / "app" / "delivery.py").read_text()
    auto_settlement = delivery.split("async def _auto_settle_publisher_earnings", 1)[1]
    assert "processing_at < now() - interval '5 minutes'" in auto_settlement
    assert "ORDER BY created_at LIMIT 5000 FOR UPDATE SKIP LOCKED" in auto_settlement


def test_campaign_refund_freezes_delivery_before_external_wallet_credit():
    from pathlib import Path
    delivery = (Path(__file__).parents[1] / "app" / "delivery.py").read_text()
    cancel = delivery.split("async def cancel_campaign", 1)[1].split("@router.get(\"/beacon.js\")", 1)[0]
    freeze = cancel.index("UPDATE traffic_orders SET status='paused'")
    freeze_commit = cancel.index("await db.commit()", freeze)
    wallet_call = cancel.index("client.post(")
    assert freeze < freeze_commit < wallet_call
    assert 'idempotency_key": f"traffic-refund:{campaign_id}"' in cancel


def test_landing_and_refund_serialize_on_the_same_order_row():
    from pathlib import Path
    delivery = (Path(__file__).parents[1] / "app" / "delivery.py").read_text()
    landing = delivery.split("async def landing_visit", 1)[1].split("@router.get(\"/publishers/earnings\")", 1)[0]
    cancel = delivery.split("async def cancel_campaign", 1)[1].split("@router.get(\"/beacon.js\")", 1)[0]
    assert "FOR UPDATE OF o" in landing
    assert "FOR UPDATE OF o" in cancel


def test_publisher_earnings_counts_in_flight_wallet_credits_as_pending():
    from pathlib import Path
    delivery = (Path(__file__).parents[1] / "app" / "delivery.py").read_text()
    earnings = delivery.split("async def publisher_earnings", 1)[1].split(
        '@router.post("/admin/publisher-payouts/settle")', 1
    )[0]
    assert "p.status IN ('pending', 'processing')" in earnings



def test_pending_payouts_have_bounded_background_retry_without_new_traffic():
    from pathlib import Path
    delivery = (Path(__file__).parents[1] / "app" / "delivery.py").read_text()
    main = (Path(__file__).parents[1] / "app" / "main.py").read_text()
    retry = delivery.split("async def _retry_pending_publisher_payouts", 1)[1].split(
        "async def _auto_settle_publisher_earnings", 1
    )[0]
    assert "p.status='pending'" in retry
    assert "p.status='processing'" in retry
    assert "LIMIT :limit" in retry
    assert "_auto_settle_publisher_earnings" in retry
    assert "await asyncio.sleep(60)" in main
    assert "asyncio.create_task(" in main
    assert "retry_task.cancel()" in main


def test_auto_approval_requires_owned_domain_or_shopnoltd_and_publisher_channel_only():
    from app.traffic import can_auto_approve
    assert can_auto_approve(["publisher_network"], "https://shop.example.com/x", ["example.com"])
    assert can_auto_approve(["publisher_network"], "https://shopnoltd.dpdns.org/traffic", [])
    assert can_auto_approve(["publisher_network"], "https://app.shopnoltd.dpdns.org/traffic", [])
    assert not can_auto_approve(["publisher_network"], "https://badshopnoltd.dpdns.org/", [])
    assert not can_auto_approve(["publisher_network"], "https://badexample.com/", ["example.com"])
    assert not can_auto_approve(["publisher_network"], "https://example.com/", [])
    assert not can_auto_approve(["publisher_network", "social_ads"], "https://shopnoltd.dpdns.org/", [])


def test_visit_revenue_split_reconciles_gross_publisher_and_platform():
    from app.delivery import split_visit_revenue

    gross, publisher, platform = split_visit_revenue(1, 7000)
    assert gross == 10000
    assert publisher == 7000
    assert platform == 3000
    assert gross == publisher + platform


def test_visit_revenue_split_clamps_invalid_publisher_share():
    from app.delivery import split_visit_revenue

    assert split_visit_revenue(1, -1) == (10000, 0, 10000)
    assert split_visit_revenue(1, 15000) == (10000, 10000, 0)


def test_platform_revenue_ledger_is_written_only_after_unique_verified_visit():
    from pathlib import Path
    delivery = (Path(__file__).parents[1] / "app" / "delivery.py").read_text()
    landing = delivery.split("async def landing_visit", 1)[1].split(
        '@router.get("/publishers/earnings")', 1
    )[0]
    assert "if added:" in landing
    assert "INSERT INTO traffic_platform_earnings" in landing
    assert "ON CONFLICT (campaign_id, visitor_hash, day) DO NOTHING" in landing
    assert "gross_micros, publisher_micros, platform_micros" in landing


def test_admin_platform_earnings_endpoint_is_admin_protected():
    from pathlib import Path
    delivery = (Path(__file__).parents[1] / "app" / "delivery.py").read_text()
    endpoint = delivery.split('async def admin_platform_earnings', 1)[1].split(
        '@router.post("/admin/publisher-payouts/settle")', 1
    )[0]
    assert 'user=Depends(require_admin)' in endpoint
    assert 'FROM traffic_platform_earnings' in endpoint
    assert '"shopnoltd_revenue"' in endpoint


def test_admin_platform_earnings_uses_publisher_ledger_for_payout_status():
    from pathlib import Path
    delivery = (Path(__file__).parents[1] / "app" / "delivery.py").read_text()
    endpoint = delivery.split('async def admin_platform_earnings', 1)[1].split(
        '@router.post("/admin/publisher-payouts/settle")', 1
    )[0]
    assert "pe.payout_id IS NULL" in endpoint
    assert "FILTER (WHERE e.payout_id" not in endpoint
    assert "LEFT JOIN traffic_publisher_payouts p ON p.id=pe.payout_id" in endpoint


def test_publisher_can_verify_domain_and_activate_without_manual_admin_queue():
    from pathlib import Path
    api = (Path(__file__).parents[1] / "app" / "api.py").read_text()
    create_site = api.split('async def create_site', 1)[1].split(
        '@router.post("/publishers/sites/{site_id}/verify")', 1
    )[0]
    verify_site = api.split('async def verify_site', 1)[1].split(
        '@router.post("/publishers/sites/{site_id}/zones")', 1
    )[0]
    assert 'publisher.status not in {"pending", "approved"}' in create_site
    assert 'publisher.status not in {"pending", "approved"}' in verify_site
    assert 'publisher.status = "approved"' in verify_site
    assert '"publisher_status": publisher.status' in verify_site
    assert 'site.verification_status = "verified"' in verify_site


def test_publisher_zones_still_require_verified_domain_and_approved_account():
    from pathlib import Path
    api = (Path(__file__).parents[1] / "app" / "api.py").read_text()
    create_zone = api.split('async def create_zone', 1)[1].split(
        '@router.post("/campaigns",', 1
    )[0]
    assert 'publisher.status != "approved"' in create_zone
    assert 'site.verification_status != "verified"' in create_zone
