import uuid
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Index, Integer, String

from app.core.db import Base


class Domain(Base):
    __tablename__ = "domains"
    id = Column(String(64), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id = Column(String(64), nullable=False, index=True)
    name = Column(String(128), unique=True, nullable=False)
    owner_user_id = Column(String(128), nullable=True, index=True)
    is_free = Column(Boolean, nullable=False, default=False)
    active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    __table_args__ = (
        Index(
            "uq_domains_one_free_per_user",
            "owner_user_id",
            unique=True,
            postgresql_where=(owner_user_id.is_not(None) & is_free.is_(True)),
        ),
    )


class Mailbox(Base):
    __tablename__ = "mailboxes"
    id = Column(String(64), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id = Column(String(64), nullable=False, index=True)
    owner_user_id = Column(String(128), nullable=True, index=True)
    is_free = Column(Boolean, nullable=False, default=False)
    domain_id = Column(String(64), nullable=False, index=True)
    local_part = Column(String(64), nullable=False)
    full_address = Column(String(256), unique=True, nullable=False)
    quota_mb = Column(Integer, default=1024)
    active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    __table_args__ = (
        Index(
            "uq_mailboxes_one_free_per_user",
            "owner_user_id",
            unique=True,
            postgresql_where=(owner_user_id.is_not(None) & is_free.is_(True)),
        ),
    )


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
