import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from app import main


def _domain_token(address, operation_id, action):
    import base64, hashlib, hmac, json, time
    claims = {"iss": "shopnoltd-mail-service", "aud": "dms-mail-provisioner",
              "domain": address.rsplit("@", 1)[1], "tenant_id": "tenant-1",
              "owner_user_id": "user-1", "operation_id": operation_id,
              "action": action, "iat": int(time.time()), "exp": int(time.time()) + 120}
    raw = json.dumps(claims, sort_keys=True, separators=(",", ":")).encode()
    encoded = base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
    sig = hmac.new(("d" * 48).encode(), encoded.encode(), hashlib.sha256).digest()
    return encoded + "." + base64.urlsafe_b64encode(sig).rstrip(b"=").decode()


@pytest.fixture
def setup_agent(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(main, "LOCK_PATH", tmp_path / "check-for-changes.sh.lock")
    monkeypatch.setattr(main, "ACCOUNTS_PATH", tmp_path / "postfix-accounts.cf")
    monkeypatch.setattr(main, "QUOTAS_PATH", tmp_path / "dovecot-quotas.cf")
    monkeypatch.setattr(main, "OPERATIONS_PATH", tmp_path / "mail-provisioner-operations.json")
    monkeypatch.setattr(main, "TOKEN", "t" * 48)
    monkeypatch.setattr(main, "FINGERPRINT_KEY", "k" * 48)
    monkeypatch.setattr(main, "DOMAIN_AUTHORIZATION_KEY", "d" * 48)
    monkeypatch.setattr(main, "QUOTAS_ENABLED", True)
    monkeypatch.setattr(main, "_wait_for_auth", lambda *_: asyncio.sleep(0, result=True))
    return tmp_path


def test_hash_and_config_creation(setup_agent):
    request = main.MailboxRequest(address="Alice@example.test", password="correct-horse-battery-staple-123", quota_mb=512, operation_id="mailbox-op-123456")
    address, replay = main._apply_request(request)
    assert address == "alice@example.test"
    assert replay is False
    account = (setup_agent / "postfix-accounts.cf").read_text()
    assert account.startswith("alice@example.test|{SHA512-CRYPT}$6$")
    assert "correct-horse-battery-staple-123" not in account
    assert (setup_agent / "dovecot-quotas.cf").read_text() == "alice@example.test:512M\n"
    ledger = json.loads((setup_agent / "mail-provisioner-operations.json").read_text())
    assert ledger["mailbox-op-123456"]["state"] == "applied"


def test_same_operation_replay_does_not_rotate_hash(setup_agent):
    request = main.MailboxRequest(address="alice@example.test", password="correct-horse-battery-staple-123", quota_mb=512, operation_id="mailbox-op-123456")
    main._apply_request(request)
    before = (setup_agent / "postfix-accounts.cf").read_text()
    address, replay = main._apply_request(request)
    assert address == "alice@example.test"
    assert replay is True
    assert (setup_agent / "postfix-accounts.cf").read_text() == before


def test_same_operation_with_changed_password_is_conflict(setup_agent):
    first = main.MailboxRequest(address="alice@example.test", password="correct-horse-battery-staple-123", quota_mb=512, operation_id="mailbox-op-123456")
    changed = main.MailboxRequest(address="alice@example.test", password="different-password-123456", quota_mb=512, operation_id="mailbox-op-123456")
    main._apply_request(first)
    with pytest.raises(ValueError, match="different parameters"):
        main._apply_request(changed)


def test_different_operation_for_existing_address_is_conflict(setup_agent):
    first = main.MailboxRequest(address="alice@example.test", password="correct-horse-battery-staple-123", quota_mb=512, operation_id="mailbox-op-123456")
    second = main.MailboxRequest(address="alice@example.test", password="correct-horse-battery-staple-123", quota_mb=512, operation_id="mailbox-op-654321")
    main._apply_request(first)
    with pytest.raises(ValueError, match="already exists"):
        main._apply_request(second)


def test_lock_contention_fails_closed_without_deleting_other_lock(setup_agent):
    lock = setup_agent / "check-for-changes.sh.lock"
    lock.write_text("owned-by-dms\n")
    with pytest.raises(TimeoutError):
        with main.ConfigLock(timeout=0.1):
            pass
    assert lock.read_text() == "owned-by-dms\n"


def test_rejects_unapproved_domain(setup_agent):
    request = main.MailboxRequest(address="alice@shopnoltd.dpdns.org", password="correct-horse-battery-staple-123", quota_mb=512, operation_id="mailbox-op-123456")
    with pytest.raises(ValueError, match="platform domain"):
        main._apply_request(request)


def test_rejects_alias_collision(setup_agent):
    (setup_agent / "postfix-virtual.cf").write_text("alice@example.test other@example.test\n")
    request = main.MailboxRequest(address="alice@example.test", password="correct-horse-battery-staple-123", quota_mb=512, operation_id="mailbox-op-123456")
    with pytest.raises(ValueError, match="alias"):
        main._apply_request(request)


def test_http_requires_bearer_and_returns_no_password(setup_agent):
    client = TestClient(main.app)
    payload = {"address": "alice@example.test", "password": "correct-horse-battery-staple-123", "quota_mb": 512, "operation_id": "mailbox-op-123456"}
    payload["domain_authorization"] = _domain_token(payload["address"], payload["operation_id"], "create")
    assert client.post("/v1/mailboxes", json=payload).status_code == 401
    response = client.post("/v1/mailboxes", json=payload, headers={"Authorization": "Bearer " + "t" * 48})
    assert response.status_code == 200
    assert "password" not in response.json()
    assert response.json()["operation_id"] == payload["operation_id"]


def test_extra_request_fields_are_rejected(setup_agent):
    client = TestClient(main.app)
    payload = {"address": "alice@example.test", "password": "correct-horse-battery-staple-123", "quota_mb": 512, "operation_id": "mailbox-op-123456", "admin": True}
    response = client.post("/v1/mailboxes", json=payload, headers={"Authorization": "Bearer " + "t" * 48})
    assert response.status_code == 422
    assert "correct-horse-battery-staple-123" not in response.text


def test_password_control_characters_are_rejected_without_echo(setup_agent):
    client = TestClient(main.app)
    secret = "valid-password-123\nInjected-Header"
    payload = {"address": "alice@example.test", "password": secret, "quota_mb": 512, "operation_id": "mailbox-op-123456"}
    response = client.post("/v1/mailboxes", json=payload, headers={"Authorization": "Bearer " + "t" * 48})
    assert response.status_code == 422
    assert secret not in response.text
    assert "Injected-Header" not in response.text


def test_provisioning_fails_closed_when_quota_enforcement_is_disabled(setup_agent, monkeypatch):
    monkeypatch.setattr(main, "QUOTAS_ENABLED", False)
    request = main.MailboxRequest(address="alice@example.test", password="correct-horse-battery-staple-123", quota_mb=512, operation_id="mailbox-op-123456")
    with pytest.raises(RuntimeError, match="quota enforcement"):
        main._apply_request(request)


def test_preserves_unrelated_accounts_and_comments(setup_agent):
    (setup_agent / "postfix-accounts.cf").write_text("# managed accounts\nbob@example.test|{SHA512-CRYPT}$6$existing\n")
    (setup_agent / "dovecot-quotas.cf").write_text("# quotas\nbob@example.test:1G\n")
    request = main.MailboxRequest(address="alice@example.test", password="correct-horse-battery-staple-123", quota_mb=512, operation_id="mailbox-op-123456")
    main._apply_request(request)
    accounts = (setup_agent / "postfix-accounts.cf").read_text()
    quotas = (setup_agent / "dovecot-quotas.cf").read_text()
    assert "# managed accounts" in accounts
    assert "bob@example.test|{SHA512-CRYPT}$6$existing" in accounts
    assert "# quotas" in quotas
    assert "bob@example.test:1G" in quotas
    assert "alice@example.test:" in quotas


def test_replay_repairs_prepared_operation_without_changing_password(setup_agent):
    request = main.MailboxRequest(address="alice@example.test", password="correct-horse-battery-staple-123", quota_mb=512, operation_id="mailbox-op-123456")
    main._apply_request(request)
    (setup_agent / "postfix-accounts.cf").unlink()
    (setup_agent / "dovecot-quotas.cf").unlink()
    address, replay = main._apply_request(request)
    assert address == "alice@example.test"
    assert replay is True
    assert "alice@example.test|{SHA512-CRYPT}$6$" in (setup_agent / "postfix-accounts.cf").read_text()
    assert (setup_agent / "dovecot-quotas.cf").read_text() == "alice@example.test:512M\n"


def test_same_operation_with_changed_quota_is_conflict(setup_agent):
    first = main.MailboxRequest(address="alice@example.test", password="correct-horse-battery-staple-123", quota_mb=512, operation_id="mailbox-op-123456")
    changed = main.MailboxRequest(address="alice@example.test", password="correct-horse-battery-staple-123", quota_mb=1024, operation_id="mailbox-op-123456")
    main._apply_request(first)
    with pytest.raises(ValueError, match="different parameters"):
        main._apply_request(changed)


def test_config_files_are_written_with_restrictive_permissions(setup_agent):
    request = main.MailboxRequest(address="alice@example.test", password="correct-horse-battery-staple-123", quota_mb=512, operation_id="mailbox-op-123456")
    main._apply_request(request)
    for name in ("postfix-accounts.cf", "dovecot-quotas.cf", "mail-provisioner-operations.json"):
        assert (setup_agent / name).stat().st_mode & 0o777 == 0o600


def test_duplicate_quota_entries_fail_closed(setup_agent):
    (setup_agent / "dovecot-quotas.cf").write_text("bob@example.test:512M\nBOB@example.test:1G\n")
    request = main.MailboxRequest(address="alice@example.test", password="correct-horse-battery-staple-123", quota_mb=512, operation_id="mailbox-op-123456")
    with pytest.raises(RuntimeError, match="duplicate"):
        main._apply_request(request)


def _create_test_mailbox():
    return main.MailboxRequest(
        address="alice@example.test",
        password="initial-mailbox-password-123",
        quota_mb=512,
        operation_id="mailbox-op-123456",
    )


def test_password_change_updates_existing_account_and_keeps_secret_out_of_ledger(setup_agent):
    main._apply_request(_create_test_mailbox())
    change = main.PasswordChangeRequest(
        address="alice@example.test",
        password="new-mailbox-password-123456",
        operation_id="password-reset-op-123456",
    )
    address, replay = main._apply_password_change(change)
    assert address == "alice@example.test"
    assert replay is False
    stored = main._parse_account_lines((setup_agent / "postfix-accounts.cf").read_text())[address]
    encoded = stored.removeprefix("{SHA512-CRYPT}")
    assert main.sha512_crypt.verify("new-mailbox-password-123456", encoded)
    assert not main.sha512_crypt.verify("initial-mailbox-password-123", encoded)
    ledger_text = (setup_agent / "mail-provisioner-operations.json").read_text()
    assert "new-mailbox-password-123456" not in ledger_text
    assert "initial-mailbox-password-123" not in ledger_text


def test_password_change_replay_is_idempotent(setup_agent):
    main._apply_request(_create_test_mailbox())
    change = main.PasswordChangeRequest(
        address="alice@example.test",
        password="new-mailbox-password-123456",
        operation_id="password-reset-op-123456",
    )
    main._apply_password_change(change)
    before = (setup_agent / "postfix-accounts.cf").read_text()
    address, replay = main._apply_password_change(change)
    assert address == "alice@example.test"
    assert replay is True
    assert (setup_agent / "postfix-accounts.cf").read_text() == before


def test_password_change_operation_id_cannot_be_reused_with_new_password(setup_agent):
    main._apply_request(_create_test_mailbox())
    first = main.PasswordChangeRequest(
        address="alice@example.test",
        password="new-mailbox-password-123456",
        operation_id="password-reset-op-123456",
    )
    changed = main.PasswordChangeRequest(
        address="alice@example.test",
        password="another-mailbox-password-123456",
        operation_id="password-reset-op-123456",
    )
    main._apply_password_change(first)
    with pytest.raises(ValueError, match="different parameters"):
        main._apply_password_change(changed)


def test_password_change_requires_existing_mailbox(setup_agent):
    change = main.PasswordChangeRequest(
        address="alice@example.test",
        password="new-mailbox-password-123456",
        operation_id="password-reset-op-123456",
    )
    with pytest.raises(ValueError, match="does not exist"):
        main._apply_password_change(change)


def test_password_change_http_requires_bearer_and_never_returns_password(setup_agent):
    main._apply_request(_create_test_mailbox())
    client = TestClient(main.app)
    payload = {
        "address": "alice@example.test",
        "password": "new-mailbox-password-123456",
        "operation_id": "password-reset-op-123456",
        "domain_authorization": _domain_token("alice@example.test", "password-reset-op-123456", "password_change"),
    }
    assert client.post("/v1/mailboxes/password", json=payload).status_code == 401
    response = client.post(
        "/v1/mailboxes/password",
        json=payload,
        headers={"Authorization": "Bearer " + "t" * 48},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "updated"
    assert "password" not in response.json()
    assert "new-mailbox-password-123456" not in response.text


def test_password_change_validation_does_not_echo_password(setup_agent):
    client = TestClient(main.app)
    secret = "valid-password-123\nInjected-Header"
    payload = {
        "address": "alice@example.test",
        "password": secret,
        "operation_id": "password-reset-op-123456",
    }
    response = client.post(
        "/v1/mailboxes/password",
        json=payload,
        headers={"Authorization": "Bearer " + "t" * 48},
    )
    assert response.status_code == 422
    assert secret not in response.text

def test_signed_domain_authorization_rejects_tampering(setup_agent):
    token = _domain_token("alice@example.test", "mailbox-op-123456", "create") + "x"
    with pytest.raises(ValueError, match="invalid or expired"):
        main._validate_domain_authorization(token, "alice@example.test", "mailbox-op-123456", "create")


def test_signed_domain_authorization_is_bound_to_address_operation_and_action(setup_agent):
    token = _domain_token("alice@example.test", "mailbox-op-123456", "create")
    with pytest.raises(ValueError, match="invalid or expired"):
        main._validate_domain_authorization(token, "alice@other.test", "mailbox-op-123456", "create")
    with pytest.raises(ValueError, match="invalid or expired"):
        main._validate_domain_authorization(token, "alice@example.test", "different-op-123456", "create")
    with pytest.raises(ValueError, match="invalid or expired"):
        main._validate_domain_authorization(token, "alice@example.test", "mailbox-op-123456", "password_change")


def test_signed_domain_authorization_rejects_expired_claim(setup_agent):
    import base64, hashlib, hmac, json, time
    claims = {"iss": "shopnoltd-mail-service", "aud": "dms-mail-provisioner",
              "domain": "example.test", "tenant_id": "tenant-1", "owner_user_id": "user-1",
              "operation_id": "mailbox-op-123456", "action": "create",
              "iat": int(time.time()) - 500, "exp": int(time.time()) - 1}
    encoded = base64.urlsafe_b64encode(json.dumps(claims, sort_keys=True, separators=(",", ":")).encode()).rstrip(b"=").decode()
    sig = hmac.new(("d" * 48).encode(), encoded.encode(), hashlib.sha256).digest()
    token = encoded + "." + base64.urlsafe_b64encode(sig).rstrip(b"=").decode()
    with pytest.raises(ValueError, match="invalid or expired"):
        main._validate_domain_authorization(token, "alice@example.test", "mailbox-op-123456", "create")
