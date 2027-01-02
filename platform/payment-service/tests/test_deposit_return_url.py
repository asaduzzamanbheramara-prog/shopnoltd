from urllib.parse import parse_qs, urlparse

from app.api.deposits import transaction_return_url


def test_transaction_return_url_replaces_untrusted_reference_with_transaction_uuid():
    transaction_id = "7a1f8b25-9e3d-4a51-8a72-5c1f8e9d2b30"
    result = transaction_return_url(
        "https://shopnoltd.dpdns.org/checkout/complete?ref=client-generated-reference&source=checkout",
        transaction_id,
    )

    parsed = urlparse(result)
    query = parse_qs(parsed.query)
    assert parsed.scheme == "https"
    assert parsed.netloc == "shopnoltd.dpdns.org"
    assert parsed.path == "/checkout/complete"
    assert query == {"ref": [transaction_id], "source": ["checkout"]}


def test_transaction_return_url_replaces_duplicate_reference_parameters():
    transaction_id = "7a1f8b25-9e3d-4a51-8a72-5c1f8e9d2b30"
    result = transaction_return_url(
        "https://shopnoltd.dpdns.org/checkout/complete?ref=old&ref=forged",
        transaction_id,
    )

    assert parse_qs(urlparse(result).query) == {"ref": [transaction_id]}


def test_transaction_return_url_without_url_stays_none():
    assert transaction_return_url(None, "transaction-id") is None
