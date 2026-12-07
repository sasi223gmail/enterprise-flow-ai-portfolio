"""PostgreSQL round-trip tests for the document RLS migration.

These tests run only against the explicitly configured integration-test database.
All DDL is executed in a transaction that is rolled back at the end.
"""

import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import text
from sqlalchemy.engine import Engine


MIGRATION_PATH = (
    Path(__file__).resolve().parents[2]
    / "migrations"
    / "versions"
    / "7c4e9a1d2f60_add_document_rls_and_append_only_decisions.py"
)


def _load_migration():
    spec = importlib.util.spec_from_file_location(
        "document_rls_append_only_migration_integration",
        MIGRATION_PATH,
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _assert_security_state(connection, *, enabled: bool) -> None:
    for schema, table in (
        ("documents", "documents"),
        ("documents", "document_retrieval_decisions"),
        ("mqt", "customers"),
        ("mqt", "customer_quality_specifications"),
        ("mqt", "customer_quality_specification_requirements"),
    ):
        rls_enabled = connection.execute(
            text(
                """
                SELECT c.relrowsecurity
                FROM pg_class AS c
                JOIN pg_namespace AS n ON n.oid = c.relnamespace
                WHERE n.nspname = :schema AND c.relname = :table
                """
            ),
            {"schema": schema, "table": table},
        ).scalar_one()
        assert rls_enabled is enabled, f"Unexpected RLS state for {schema}.{table}"

        policy_count = connection.execute(
            text(
                """
                SELECT count(*)
                FROM pg_policies
                WHERE schemaname = :schema AND tablename = :table
                  AND policyname = :policy
                """
            ),
            {
                "schema": schema,
                "table": table,
                "policy": f"rls_{table}_organization",
            },
        ).scalar_one()
        assert (policy_count == 1) is enabled, (
            f"Unexpected tenant policy state for {schema}.{table}"
        )

    trigger_exists = connection.execute(
        text(
            """
            SELECT EXISTS (
                SELECT 1
                FROM pg_trigger
                WHERE tgrelid = 'documents.document_retrieval_decisions'::regclass
                  AND tgname = 'trg_document_retrieval_decisions_append_only'
                  AND NOT tgisinternal
            )
            """
        )
    ).scalar_one()
    assert trigger_exists is enabled

    for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE"):
        granted = connection.execute(
            text(
                "SELECT has_table_privilege("
                "'ef_portfolio_app_user', "
                "'documents.document_retrieval_decisions', :privilege)"
            ),
            {"privilege": privilege},
        ).scalar_one()
        expected = privilege in ("SELECT", "INSERT") if enabled else True
        assert granted is expected, (
            f"Unexpected {privilege} grant while security enabled={enabled}"
        )


def test_document_rls_migration_downgrade_and_upgrade_round_trip(
    postgres_engine: Engine,
) -> None:
    """Downgrade removes controls; upgrade restores them, without persisting DDL."""
    migration = _load_migration()
    connection = postgres_engine.connect()
    transaction = connection.begin()
    try:
        with Operations.context(MigrationContext.configure(connection)):
            migration.downgrade()
            _assert_security_state(connection, enabled=False)

            migration.upgrade()
            _assert_security_state(connection, enabled=True)
    finally:
        if transaction.is_active:
            transaction.rollback()
        connection.close()
