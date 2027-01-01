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

    # Enforce append-only behavior in PostgreSQL as well as in application code.
    # Ordinary UPDATE, DELETE and TRUNCATE statements must not rewrite evidence.
    op.get_bind().exec_driver_sql("""
        CREATE FUNCTION public.shopnoltd_reject_accounting_ledger_mutation()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $
        BEGIN
            RAISE EXCEPTION 'accounting ledger entries are append-only'
                USING ERRCODE = '55000';
        END;
        $
    """)
    op.execute("""
        CREATE TRIGGER trg_accounting_ledger_no_row_mutation
        BEFORE UPDATE OR DELETE ON public.accounting_ledger_entries
        FOR EACH ROW
        EXECUTE FUNCTION public.shopnoltd_reject_accounting_ledger_mutation()
    """)
    op.execute("""
        CREATE TRIGGER trg_accounting_ledger_no_truncate
        BEFORE TRUNCATE ON public.accounting_ledger_entries
        FOR EACH STATEMENT
        EXECUTE FUNCTION public.shopnoltd_reject_accounting_ledger_mutation()
    """)


def downgrade():
    # Permit schema-test rollback only while no accounting evidence exists.
    # Once populated, fail closed rather than deleting financial records.
    bind = op.get_bind()
    if bind.execute(
        sa.text("SELECT EXISTS (SELECT 1 FROM public.accounting_ledger_entries LIMIT 1)")
    ).scalar():
        raise RuntimeError(
            "cannot downgrade USD accounting schema while ledger entries exist"
        )
    op.drop_table("accounting_ledger_entries", schema="public")
    op.execute("DROP FUNCTION public.shopnoltd_reject_accounting_ledger_mutation()")
    op.drop_column("transactions", "fx_rate_fetched_at", schema="public")
    op.drop_column("transactions", "fx_rate_source", schema="public")
    op.drop_column("transactions", "fx_rate_to_usd", schema="public")
    op.drop_column("transactions", "usd_amount", schema="public")
