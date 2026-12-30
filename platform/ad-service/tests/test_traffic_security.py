from app.traffic_security import (
    mint_click_token,
    publisher_referrer_matches,
    verify_click_token,
)


def test_publisher_referrer_accepts_registered_domain_and_subdomains():
    assert publisher_referrer_matches("publisher.example", "publisher.example")
    assert publisher_referrer_matches("www.publisher.example", "publisher.example")
    assert publisher_referrer_matches("news.publisher.example.", "publisher.example")


def test_publisher_referrer_rejects_lookalike_and_unrelated_domains():
    assert not publisher_referrer_matches("publisher.example.attacker.test", "publisher.example")
    assert not publisher_referrer_matches("notpublisher.example", "publisher.example")
    assert not publisher_referrer_matches("", "publisher.example")
    assert not publisher_referrer_matches("publisher.example", "")


def test_click_tokens_are_unique_even_for_same_ip_and_second():
    campaign = "11111111-1111-4111-8111-111111111111"
    zone = "22222222-2222-4222-8222-222222222222"
    first = mint_click_token(campaign, zone, "203.0.113.10", "ci-test-secret", timestamp=1_800_000_000)
    second = mint_click_token(campaign, zone, "203.0.113.10", "ci-test-secret", timestamp=1_800_000_000)
    assert first != second
    assert verify_click_token(campaign, zone, first, "203.0.113.10", "ci-test-secret", now=1_800_000_010)
    assert verify_click_token(campaign, zone, second, "203.0.113.10", "ci-test-secret", now=1_800_000_010)
    # Landing forms are commonly submitted within the same second as minting.
    assert verify_click_token(campaign, zone, first, "203.0.113.10", "ci-test-secret", now=1_800_000_000)
    # A token from the future must not be accepted.
    assert not verify_click_token(campaign, zone, first, "203.0.113.10", "ci-test-secret", now=1_799_999_999)


def test_click_token_rejects_tampering_wrong_ip_and_expiry():
    campaign = "11111111-1111-4111-8111-111111111111"
    zone = "22222222-2222-4222-8222-222222222222"
    token = mint_click_token(campaign, zone, "203.0.113.10", "ci-test-secret", timestamp=1_800_000_000)
    assert not verify_click_token(campaign, zone, token + "x", "203.0.113.10", "ci-test-secret", now=1_800_000_010)
    assert not verify_click_token(campaign, zone, token, "203.0.113.11", "ci-test-secret", now=1_800_000_010)
    assert not verify_click_token(campaign, zone, token, "203.0.113.10", "ci-test-secret", now=1_800_000_601)


def test_legacy_click_tokens_remain_valid_during_short_compatibility_window():
    import hashlib
    import hmac

    campaign = "11111111-1111-4111-8111-111111111111"
    zone = "22222222-2222-4222-8222-222222222222"
    ts = "1800000000"
    ip = "203.0.113.10"
    mac = hmac.new(b"ci-test-secret", f"{campaign}:{zone}:{ts}:{ip}".encode(), hashlib.sha256).hexdigest()
    assert verify_click_token(campaign, zone, f"{ts}.{mac}", ip, "ci-test-secret", now=1_800_000_010)


def test_click_tokens_fail_closed_without_signing_secret():
    assert not verify_click_token("campaign", "zone", "token", "203.0.113.10", "", now=1_800_000_010)


def test_all_delivery_token_verification_calls_supply_signing_secret():
    import ast
    from pathlib import Path

    source = Path(__file__).parents[1] / "app" / "delivery.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "verify_click_token"
    ]
    assert len(calls) >= 2
    assert all(len(call.args) == 5 for call in calls)


def test_click_token_rejects_oversized_untrusted_input_without_raising():
    campaign = "11111111-1111-4111-8111-111111111111"
    zone = "22222222-2222-4222-8222-222222222222"
    ip = "203.0.113.10"
    secret = "ci-test-secret"

    assert not verify_click_token(campaign, zone, "9" * 5000 + ".deadbeef", ip, secret)
    assert not verify_click_token(campaign, zone, "9" * 13 + "." + "a" * 32 + "." + "b" * 64, ip, secret)
    assert not verify_click_token(campaign, zone, "１２３４５６７８９０." + "a" * 32 + "." + "b" * 64, ip, secret)
    assert not verify_click_token(campaign, zone, "x" * 129, ip, secret)
