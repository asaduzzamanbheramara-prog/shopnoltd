"""Authenticated STARTTLS delivery for Shopnoltd transactional mail.

Brevo is used only as an outbound SMTP relay; mailbox storage and IMAP remain
provided by the configured mailbox provider. Credentials and message bodies are
never logged or included in exceptions.
"""
import asyncio
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import parseaddr

from app.core.config import settings


class SMTPDeliveryError(RuntimeError):
    """Raised when the outbound SMTP relay cannot confirm delivery acceptance."""


def _valid_address(value: str) -> bool:
    if not isinstance(value, str) or not value or len(value) > 254:
        return False
    if any(ord(ch) < 33 or ord(ch) == 127 for ch in value):
        return False
    _name, address = parseaddr(value)
    return address == value and bool(re.fullmatch(r"[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+", address))


def _send_sync(recipient: str, subject: str, text_body: str, html_body: str | None) -> None:
    host = settings.smtp_host.strip()
    username = settings.smtp_username.strip()
    password = settings.smtp_password
    sender = settings.smtp_envelope_from.strip()
    port = settings.smtp_port
    timeout = settings.smtp_timeout_seconds

    if not host or not username or not password or not _valid_address(sender):
        raise SMTPDeliveryError("transactional SMTP is not configured")
    if not _valid_address(recipient):
        raise SMTPDeliveryError("recipient address is invalid")
    if not isinstance(subject, str) or not subject or len(subject) > 200 or any(ord(c) < 32 or ord(c) == 127 for c in subject):
        raise SMTPDeliveryError("message subject is invalid")
    if not isinstance(text_body, str) or not text_body or len(text_body) > 20000:
        raise SMTPDeliveryError("message body is invalid")
    if html_body is not None and (not isinstance(html_body, str) or len(html_body) > 40000):
        raise SMTPDeliveryError("HTML message body is invalid")
    if port != 587 or timeout < 3 or timeout > 60:
        raise SMTPDeliveryError("transactional SMTP transport settings are invalid")

    message = EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(text_body)
    if html_body is not None:
        message.add_alternative(html_body, subtype="html")

    try:
        with smtplib.SMTP(host=host, port=port, timeout=timeout) as client:
            client.ehlo()
            client.starttls(context=ssl.create_default_context())
            client.ehlo()
            client.login(username, password)
            refused = client.send_message(message, from_addr=sender, to_addrs=[recipient])
            if refused:
                raise SMTPDeliveryError("SMTP relay did not accept the recipient")
    except SMTPDeliveryError:
        raise
    except (OSError, smtplib.SMTPException, ssl.SSLError) as exc:
        # Do not chain provider exceptions: they can contain host/account data.
        raise SMTPDeliveryError("transactional SMTP delivery was not confirmed") from None


async def send_transactional_email(
    recipient: str,
    subject: str,
    text_body: str,
    html_body: str | None = None,
) -> None:
    """Send one transactional message using authenticated STARTTLS only."""
    await asyncio.to_thread(_send_sync, recipient, subject, text_body, html_body)
