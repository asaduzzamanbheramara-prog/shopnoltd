from sqlalchemy.dialects import postgresql

from app.models.models import PaymentMethod, Transaction, TxStatus, TxType


def test_transaction_enums_match_existing_varchar_schema():
    # Existing payment migrations define these columns as VARCHAR.
    # Native PostgreSQL enums would require types that the migrations never create.
    expected = {
        "type": (TxType, 16),
        "method": (PaymentMethod, 16),
        "status": (TxStatus, 24),
    }

    for column_name, (enum_class, expected_length) in expected.items():
        column_type = Transaction.__table__.c[column_name].type
        assert column_type.native_enum is False
        assert column_type.length == expected_length
        assert column_type.compile(dialect=postgresql.dialect()) == f"VARCHAR({expected_length})"
        assert set(column_type.enums) == {member.name for member in enum_class}
        assert max(len(member.value) for member in enum_class) <= expected_length


def test_payment_reconciliation_does_not_foreign_key_external_keycloak_identity():
    # The payment DB stores the verified JWT subject; OAuth mirror users live in
    # a separate database and cannot be referenced by a PostgreSQL FK here.
    from pathlib import Path

    migration = (
        Path(__file__).resolve().parents[3]
        / "k8s/services/postgres/migration/012-payment-schema-reconciliation.sql"
    )
    sql = migration.read_text()
    assert "Keycloak JWT subject (sub)" in sql
    assert "REFERENCES public.users" not in sql
