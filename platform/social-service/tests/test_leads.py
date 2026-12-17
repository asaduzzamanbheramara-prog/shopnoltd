import pytest
from pydantic import ValidationError

from app.api.leads import LeadCreate, LeadPatch, validate_source_url


def valid_payload(**overrides):
    values = {
        "lead_name": "Potential client",
        "service_category": "interior_design",
        "source_url": "https://example.com/public-post/123",
        "source_platform": "facebook",
        "evidence_summary": "Public request for a home redesign",
        "source_attestation": True,
        "contact_permission": False,
    }
    values.update(overrides)
    return values


def test_manual_lead_requires_source_attestation_and_defaults_to_no_contact_permission():
    lead = LeadCreate(**valid_payload())
    assert lead.source_attestation is True
    assert lead.contact_permission is False


def test_manual_lead_rejects_missing_source_attestation():
    with pytest.raises(ValidationError):
        LeadCreate(**valid_payload(source_attestation=False))


def test_manual_lead_rejects_blank_name():
    with pytest.raises(ValidationError):
        LeadCreate(**valid_payload(lead_name="   "))


@pytest.mark.parametrize("url", [
    "javascript:alert(1)",
    "file:///etc/passwd",
    "http://localhost/private",
    "http://127.0.0.1/admin",
    "http://192.168.1.10/",
    "https://user:pass@example.com/post",
])
def test_source_url_rejects_non_public_or_credential_urls(url):
    with pytest.raises(ValueError):
        validate_source_url(url)


def test_source_url_accepts_public_https_url():
    assert validate_source_url(" https://example.com/post/1 ") == "https://example.com/post/1"


def test_lead_pipeline_status_is_constrained():
    assert LeadPatch(status="qualified").status == "qualified"
    with pytest.raises(ValidationError):
        LeadPatch(status="auto_contacted")



def test_lead_api_authorization_requires_canonical_realm_admin_or_tenant_owner():
    from fastapi import HTTPException
    from app.api.leads import _require_lead_manager

    _require_lead_manager({"realm_access": {"roles": ["tenant_owner"]}})
    _require_lead_manager({"roles": ["platform_admin"]})
    _require_lead_manager({"realm_roles": ["tenant_owner"]})

    with pytest.raises(HTTPException) as exc:
        _require_lead_manager({"resource_access": {"api-service": {"roles": ["admin"]}}})
    assert exc.value.status_code == 403

    with pytest.raises(HTTPException) as exc:
        _require_lead_manager({"roles": ["customer"]})
    assert exc.value.status_code == 403
