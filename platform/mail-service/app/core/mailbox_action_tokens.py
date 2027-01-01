"""Single-use mailbox activation/reset token primitives.

Only a SHA-256 digest is persisted. The raw token is returned once to the
caller so a separate, verified email-delivery workflow can deliver it.
"""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Literal

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import MailboxActionToken

TokenPurpose = Literal["activation", "password_reset"]
TOKEN_TTL = timedelta(minutes=30)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def token_digest(raw_token: str) -> str:
    if not isinstance(raw_token, str) or len(raw_token) < 32 or len(raw_token) > 256:
        raise ValueError("invalid mailbox action token")
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


async def issue_mailbox_action_token(
    session: AsyncSession,
    *,
    mailbox_id: str,
    user_id: str,
    email: str,
    purpose: TokenPurpose,
) -> tuple[MailboxActionToken, str]:
    """Issue a high-entropy token and invalidate previous outstanding tokens."""
    if purpose not in {"activation", "password_reset"}:
        raise ValueError("invalid mailbox action")
    if not mailbox_id or not user_id or not email or len(email) > 256:
        raise ValueError("mailbox action identity is incomplete")

    now = _utcnow()
    await session.execute(
        update(MailboxActionToken)
        .where(
            MailboxActionToken.mailbox_id == mailbox_id,
            MailboxActionToken.user_id == user_id,
            MailboxActionToken.purpose == purpose,
            MailboxActionToken.consumed_at.is_(None),
        )
        .values(consumed_at=now)
    )
    raw_token = secrets.token_urlsafe(32)
    record = MailboxActionToken(
        mailbox_id=mailbox_id,
        user_id=user_id,
        email=email.strip().lower(),
        purpose=purpose,
        token_hash=token_digest(raw_token),
        expires_at=now + TOKEN_TTL,
        consumed_at=None,
        created_at=now,
    )
    session.add(record)
    await session.flush()
    return record, raw_token


async def consume_mailbox_action_token(
    session: AsyncSession,
    *,
    raw_token: str,
    purpose: TokenPurpose,
) -> dict | None:
    """Atomically consume an unexpired token once; concurrent replays fail."""
    if purpose not in {"activation", "password_reset"}:
        raise ValueError("invalid mailbox action")
    digest = token_digest(raw_token)
    now = _utcnow()
    result = await session.execute(
        update(MailboxActionToken)
        .where(
            MailboxActionToken.token_hash == digest,
            MailboxActionToken.purpose == purpose,
            MailboxActionToken.consumed_at.is_(None),
            MailboxActionToken.expires_at > now,
        )
        .values(consumed_at=now)
        .returning(
            MailboxActionToken.id,
            MailboxActionToken.mailbox_id,
            MailboxActionToken.user_id,
            MailboxActionToken.email,
            MailboxActionToken.purpose,
        )
    )
    row = result.one_or_none()
    if row is None:
        return None
    return {
        "id": row.id,
        "mailbox_id": row.mailbox_id,
        "user_id": row.user_id,
        "email": row.email,
        "purpose": row.purpose,
    }
