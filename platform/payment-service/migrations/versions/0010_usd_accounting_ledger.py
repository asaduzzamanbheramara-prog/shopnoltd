"""Additive USD accounting snapshot schema; no historical backfill.

Revision ID: 0010_usd_accounting_ledger
Revises: 0009_transaction_status_varchar
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0010_usd_accounting_ledger"
down_revision = "0009_transaction_status_varchar"
branch_labels = None
depends_on = None


def upgrade():
    # Nullable transaction snapshots preserve all existing native-currency rows.
    op.add_column("transactions", sa.Column("usd_amount", sa.Numeric(20, 8), nullable=True), schema="public")
    op.add_column("transactions", sa.Column("fx_rate_to_usd", sa.Numeric(24, 12), nullable=True), schema="public")
    op.add_column("transactions", sa.Column("fx_rate_source", sa.String(64), nullable=True), schema="public")
    op.add_column("transactions", sa.Column("fx_rate_fetched_at", sa.DateTime(timezone=True), nullable=True), schema="public")

    op.create_table(
        "accounting_ledger_entries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("transaction_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("public.transactions.id"), nullable=True),
        sa.Column("entry_type", sa.String(32), nullable=False),
        sa.Column("native_amount", sa.Numeric(20, 8), nullable=False),
        sa.Column("native_currency", sa.String(8), nullable=False),
        sa.Column("usd_amount", sa.Numeric(20, 8), nullable=False),
        sa.Column("fx_rate_to_usd", sa.Numeric(24, 12), nullable=False),
        sa.Column("fx_rate_source", sa.String(64), nullable=False),
        sa.Column("fx_rate_fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("meta", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        schema="public",
    )
    op.create_index(
        "uq_accounting_ledger_tenant_idempotency",
        "accounting_ledger_entries",
        ["tenant_id", "idempotency_key"],
        unique=True,
        schema="public",
    )
    op.create_index(
        "ix_accounting_ledger_tenant_user_created",
        "accounting_ledger_entries",
        ["tenant_id", "user_id", "created_at"],
        schema="public",
    )


def downgrade():
    # Forward-only: accounting records are financial evidence and must not be
    # dropped by an automated downgrade.
    pass
