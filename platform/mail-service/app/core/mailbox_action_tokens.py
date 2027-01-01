"""Single-use mailbox activation/reset tokens with retry-safe provider operations.

Only token digests are persisted. A claimed token retains one stable provider
operation ID so a timeout can be retried without rotating credentials twice.
"""
import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal

from sqlalchemy import func, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import MailboxActionToken

TokenPurpose = Literal["activation", "password_reset"]
TOKEN_TTL = timedelta(minutes=30)
PROCESSING_LEASE = timedelta(minutes=2)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def token_digest(raw_token: str) -> str:
    if not isinstance(raw_token, str) or len(raw_token) < 32 or len(raw_token) > 256:
        raise ValueError("invalid mailbox action token")
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


async def issue_mailbox_action_token(
    session: AsyncSession, *, mailbox_id: str, user_id: str, email: str,
    purpose: TokenPurpose,
) -> tuple[MailboxActionToken, str]:
    if purpose not in {"activation", "password_reset"}:
        raise ValueError("invalid mailbox action")
    if not mailbox_id or not user_id or not email or len(email) > 256:
        raise ValueError("mailbox action identity is incomplete")

    now = _utcnow()
    # Never revoke an operation that may already have reached DMS. A caller
    # must wait for its short processing lease to expire before issuing a new link.
    from sqlalchemy import select
    pending = await session.execute(
        select(MailboxActionToken.id).where(
            MailboxActionToken.mailbox_id == mailbox_id,
            MailboxActionToken.user_id == user_id,
            MailboxActionToken.purpose == purpose,
            MailboxActionToken.consumed_at.is_(None),
            MailboxActionToken.processing_at.is_not(None),
            MailboxActionToken.processing_at >= now - PROCESSING_LEASE,
        ).limit(1)
    )
    if pending.first() is not None:
        raise RuntimeError("mailbox action is already processing")

    await session.execute(
        update(MailboxActionToken).where(
            MailboxActionToken.mailbox_id == mailbox_id,
            MailboxActionToken.user_id == user_id,
            MailboxActionToken.purpose == purpose,
            MailboxActionToken.consumed_at.is_(None),
            (MailboxActionToken.processing_at.is_(None)
             | (MailboxActionToken.processing_at < now - PROCESSING_LEASE)),
        ).values(consumed_at=now)
    )
    raw_token = secrets.token_urlsafe(32)
    record = MailboxActionToken(
        mailbox_id=mailbox_id, user_id=user_id, email=email.strip().lower(),
        purpose=purpose, token_hash=token_digest(raw_token),
        expires_at=now + TOKEN_TTL, consumed_at=None, created_at=now,
    )
    session.add(record)
    await session.flush()
    return record, raw_token


async def claim_mailbox_action_token(
    session: AsyncSession, *, raw_token: str, purpose: TokenPurpose,
) -> dict | None:
    """Claim once; after a 2-minute lease, retry with the same stable operation ID."""
    if purpose not in {"activation", "password_reset"}:
        raise ValueError("invalid mailbox action")
    now = _utcnow()
    digest = token_digest(raw_token)
    operation_id = str(uuid.uuid4())
    result = await session.execute(
        update(MailboxActionToken).where(
            MailboxActionToken.token_hash == digest,
            MailboxActionToken.purpose == purpose,
            MailboxActionToken.consumed_at.is_(None),
            MailboxActionToken.expires_at > now,
            (MailboxActionToken.processing_at.is_(None)
             | (MailboxActionToken.processing_at < now - PROCESSING_LEASE)),
        ).values(
            processing_at=now,
            operation_id=func.coalesce(MailboxActionToken.operation_id, operation_id),
        ).returning(
            MailboxActionToken.id, MailboxActionToken.mailbox_id,
            MailboxActionToken.user_id, MailboxActionToken.email,
            MailboxActionToken.purpose, MailboxActionToken.operation_id,
        )
    )
    row = result.one_or_none()
    if row is None:
        return None
    return {
        "id": row.id, "mailbox_id": row.mailbox_id, "user_id": row.user_id,
        "email": row.email, "purpose": row.purpose,
        "operation_id": row.operation_id,
    }


async def complete_mailbox_action_token(
    session: AsyncSession, *, token_id: str, operation_id: str,
) -> bool:
    now = _utcnow()
    result = await session.execute(
        update(MailboxActionToken).where(
            MailboxActionToken.id == token_id,
            MailboxActionToken.operation_id == operation_id,
            MailboxActionToken.consumed_at.is_(None),
        ).values(consumed_at=now, completed_at=now, processing_at=None)
    )
    return bool(result.rowcount)


async def consume_mailbox_action_token(
    session: AsyncSession, *, raw_token: str, purpose: TokenPurpose,
) -> dict | None:
    """Revoke an unexpired, unclaimed token (used when SMTP delivery fails)."""
    if purpose not in {"activation", "password_reset"}:
        raise ValueError("invalid mailbox action")
    now = _utcnow()
    result = await session.execute(
        update(MailboxActionToken).where(
            MailboxActionToken.token_hash == token_digest(raw_token),
            MailboxActionToken.purpose == purpose,
            MailboxActionToken.consumed_at.is_(None),
            MailboxActionToken.processing_at.is_(None),
            MailboxActionToken.expires_at > now,
        ).values(consumed_at=now).returning(
            MailboxActionToken.id, MailboxActionToken.mailbox_id,
            MailboxActionToken.user_id, MailboxActionToken.email,
            MailboxActionToken.purpose,
        )
    )
    row = result.one_or_none()
    if row is None:
        return None
    return {
        "id": row.id, "mailbox_id": row.mailbox_id, "user_id": row.user_id,
        "email": row.email, "purpose": row.purpose,
    }
