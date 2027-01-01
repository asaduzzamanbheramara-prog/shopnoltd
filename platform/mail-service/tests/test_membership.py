import asyncio
import sys
from pathlib import Path

import pytest

SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

from app.core.config import settings
from app.providers.membership import MembershipLookupError, lookup_active_membership


@pytest.mark.parametrize(
    "subject",
    [
        "",
        "../admin",
        "subject?query=1",
        "subject#fragment",
        "subject with spaces",
        "subject\\nheader",
        "a" * 65,
    ],
)
def test_membership_lookup_rejects_unsafe_subject_before_network(monkeypatch, subject):
    monkeypatch.setattr(settings, "oauth_service_url", "https://oauth-service.shopno.svc")
    monkeypatch.setattr(settings, "oauth_service_internal_key", "test-internal-key")

    with pytest.raises(MembershipLookupError, match="invalid identity"):
        asyncio.run(lookup_active_membership(subject))
