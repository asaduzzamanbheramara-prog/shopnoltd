import os
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost/test")

from pydantic import ValidationError
import pytest

from app.traffic import TrafficCampaignCreate
from app.delivery import mint_click_token, publisher_referrer_matches, sign, verify_click_token
from app.config import settings
from uuid import UUID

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


def test_publisher_referrer_accepts_registered_domain_and_subdomains():
    assert publisher_referrer_matches("publisher.example", "publisher.example")
    assert publisher_referrer_matches("www.publisher.example", "publisher.example")
    assert publisher_referrer_matches("news.publisher.example.", "publisher.example")


def test_publisher_referrer_rejects_lookalike_and_unrelated_domains():
    assert not publisher_referrer_matches("publisher.example.attacker.test", "publisher.example")
    assert not publisher_referrer_matches("notpublisher.example", "publisher.example")
    assert not publisher_referrer_matches("", "publisher.example")
    assert not publisher_referrer_matches("publisher.example", "")


def test_click_tokens_are_unique_even_for_same_ip_and_second(monkeypatch):
    monkeypatch.setattr(settings, "internal_api_key", "ci-test-secret")
    campaign = UUID("11111111-1111-4111-8111-111111111111")
    zone = UUID("22222222-2222-4222-8222-222222222222")
    first = mint_click_token(campaign, zone, "203.0.113.10", timestamp=1_800_000_000)
    second = mint_click_token(campaign, zone, "203.0.113.10", timestamp=1_800_000_000)
    assert first != second
    assert verify_click_token(campaign, zone, first, "203.0.113.10", now=1_800_000_010)
    assert verify_click_token(campaign, zone, second, "203.0.113.10", now=1_800_000_010)


def test_click_token_rejects_tampering_wrong_ip_and_expiry(monkeypatch):
    monkeypatch.setattr(settings, "internal_api_key", "ci-test-secret")
    campaign = UUID("11111111-1111-4111-8111-111111111111")
    zone = UUID("22222222-2222-4222-8222-222222222222")
    token = mint_click_token(campaign, zone, "203.0.113.10", timestamp=1_800_000_000)
    assert not verify_click_token(campaign, zone, token + "x", "203.0.113.10", now=1_800_000_010)
    assert not verify_click_token(campaign, zone, token, "203.0.113.11", now=1_800_000_010)
    assert not verify_click_token(campaign, zone, token, "203.0.113.10", now=1_800_000_601)


def test_legacy_click_tokens_remain_valid_during_short_compatibility_window(monkeypatch):
    monkeypatch.setattr(settings, "internal_api_key", "ci-test-secret")
    campaign = UUID("11111111-1111-4111-8111-111111111111")
    zone = UUID("22222222-2222-4222-8222-222222222222")
    ts = "1800000000"
    token = f"{ts}.{sign(f'{campaign}:{zone}:{ts}:203.0.113.10')}"
    assert verify_click_token(campaign, zone, token, "203.0.113.10", now=1_800_000_010)
