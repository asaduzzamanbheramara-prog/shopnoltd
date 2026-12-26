import os\nos.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost/test")\n\nfrom pydantic import ValidationError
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
