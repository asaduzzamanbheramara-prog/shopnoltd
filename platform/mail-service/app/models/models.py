import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Integer, String

from app.core.db import Base


class Domain(Base):
    __tablename__ = "domains"
    id = Column(String(64), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id = Column(String(64), nullable=False, index=True)
    owner_user_id = Column(String(128), nullable=True, index=True)
    name = Column(String(128), unique=True, nullable=False)
    active = Column(Boolean, default=True)
    verification_token = Column(String(128), nullable=True)
    verification_status = Column(String(24), nullable=False, default="legacy_unverified")
    verified_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class Mailbox(Base):
    __tablename__ = "mailboxes"
    id = Column(String(64), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id = Column(String(64), nullable=False, index=True)
    owner_user_id = Column(String(128), nullable=True, index=True)
    domain_id = Column(String(64), nullable=False, index=True)
    local_part = Column(String(64), nullable=False)
    full_address = Column(String(256), unique=True, nullable=False)
    quota_mb = Column(Integer, default=1024)
    active = Column(Boolean, default=False)
    provisioning_status = Column(String(32), nullable=False, default="activation_pending")
    created_at = Column(DateTime, default=datetime.utcnow)


class Message(Base):
    __tablename__ = "mail_messages"
    id = Column(String(64), primary_key=True, default=lambda: str(uuid.uuid4()))
    mailbox_id = Column(String(64), nullable=False, index=True)
    from_addr = Column(String(256), nullable=False)
    to_addrs = Column(String, default=list)
    subject = Column(String(512))
    body = Column(String)
    folder = Column(String(32), default="INBOX")
    read = Column(Boolean, default=False)
    received_at = Column(DateTime, default=datetime.utcnow, index=True)


class MailboxActionToken(Base):
    """Single-use activation/reset token; only a SHA-256 digest is persisted."""

    __tablename__ = "mailbox_action_tokens"
    id = Column(String(64), primary_key=True, default=lambda: str(uuid.uuid4()))
    mailbox_id = Column(String(64), nullable=False, index=True)
    user_id = Column(String(128), nullable=False, index=True)
    email = Column(String(256), nullable=False)
    purpose = Column(String(24), nullable=False, index=True)
    token_hash = Column(String(64), unique=True, nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)
    consumed_at = Column(DateTime(timezone=True), nullable=True)
    processing_at = Column(DateTime(timezone=True), nullable=True, index=True)
    operation_id = Column(String(64), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
