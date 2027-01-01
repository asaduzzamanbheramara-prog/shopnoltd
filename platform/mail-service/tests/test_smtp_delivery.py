import asyncio
import sys
from email import message_from_string
from pathlib import Path
from types import SimpleNamespace

import pytest

SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

from app.providers import smtp


def run(coro):
    return asyncio.run(coro)


class FakeSMTP:
    instances = []

    def __init__(self, host, port, timeout):
        self.args = (host, port, timeout)
        self.calls = []
        self.message = None
        self.__class__.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def ehlo(self):
        self.calls.append("ehlo")

    def starttls(self, context):
        self.calls.append(("starttls", context))

    def login(self, username, password):
        self.calls.append(("login", username, password))

    def send_message(self, message, from_addr, to_addrs):
        self.message = message
        self.calls.append(("send", from_addr, to_addrs))
        return {}


def configured(monkeypatch):
    monkeypatch.setattr(smtp.settings, "smtp_host", "smtp-relay.brevo.com")
    monkeypatch.setattr(smtp.settings, "smtp_port", 587)
    monkeypatch.setattr(smtp.settings, "smtp_username", "smtp-user")
    monkeypatch.setattr(smtp.settings, "smtp_password", "smtp-secret")
    monkeypatch.setattr(smtp.settings, "smtp_envelope_from", "no-reply@shopnoltd.dpdns.org")
    monkeypatch.setattr(smtp.settings, "smtp_timeout_seconds", 15)
    FakeSMTP.instances.clear()
    monkeypatch.setattr(smtp.smtplib, "SMTP", FakeSMTP)


def test_transactional_mail_uses_authenticated_starttls(monkeypatch):
    configured(monkeypatch)
    run(smtp.send_transactional_email(
        "user@example.com", "Mailbox activation", "Open the secure activation link.",
        "<p>Open the secure activation link.</p>",
    ))
    client = FakeSMTP.instances[0]
    assert client.args == ("smtp-relay.brevo.com", 587, 15)
    assert [call for call in client.calls if call == "ehlo"] == ["ehlo", "ehlo"]
    assert client.calls[1][0] == "starttls"
    assert client.calls[2] == ("login", "smtp-user", "smtp-secret")
    assert client.calls[-1] == ("send", "no-reply@shopnoltd.dpdns.org", ["user@example.com"])
    assert client.message["To"] == "user@example.com"
    assert client.message["Subject"] == "Mailbox activation"
    assert client.message.get_content().strip() == "Open the secure activation link."
    assert client.message.get_content_type() == "multipart/alternative"


def test_delivery_fails_closed_when_credentials_missing(monkeypatch):
    configured(monkeypatch)
    monkeypatch.setattr(smtp.settings, "smtp_password", "")
    with pytest.raises(smtp.SMTPDeliveryError):
        run(smtp.send_transactional_email("user@example.com", "Test", "Body"))
    assert FakeSMTP.instances == []


@pytest.mark.parametrize("recipient", ["bad", "user@example.com\\nBcc:attacker@example.com", "user@example.com\r"])
def test_rejects_invalid_recipient_and_header_injection(monkeypatch, recipient):
    configured(monkeypatch)
    with pytest.raises(smtp.SMTPDeliveryError):
        run(smtp.send_transactional_email(recipient, "Test", "Body"))
    assert FakeSMTP.instances == []


def test_rejects_subject_header_injection(monkeypatch):
    configured(monkeypatch)
    with pytest.raises(smtp.SMTPDeliveryError):
        run(smtp.send_transactional_email("user@example.com", "Hello\\nBcc:attacker@example.com", "Body"))
    assert FakeSMTP.instances == []


def test_provider_exception_is_redacted(monkeypatch):
    configured(monkeypatch)

    class BrokenSMTP(FakeSMTP):
        def login(self, _username, _password):
            raise smtp.smtplib.SMTPAuthenticationError(535, b"private-account-detail")

    monkeypatch.setattr(smtp.smtplib, "SMTP", BrokenSMTP)
    with pytest.raises(smtp.SMTPDeliveryError) as raised:
        run(smtp.send_transactional_email("user@example.com", "Test", "Body"))
    assert "private-account-detail" not in str(raised.value)
    assert raised.value.__cause__ is None


def test_sender_address_must_be_configured_and_valid(monkeypatch):
    configured(monkeypatch)
    monkeypatch.setattr(smtp.settings, "smtp_envelope_from", "not-an-email")
    with pytest.raises(smtp.SMTPDeliveryError):
        run(smtp.send_transactional_email("user@example.com", "Test", "Body"))
    assert FakeSMTP.instances == []
