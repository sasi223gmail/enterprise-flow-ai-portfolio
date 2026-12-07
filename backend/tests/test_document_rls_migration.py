"""Regression tests for the document RLS / append-only migration downgrade."""

import importlib.util
from pathlib import Path


MIGRATION_PATH = (
    Path(__file__).resolve().parents[1]
    / "migrations"
    / "versions"
    / "7c4e9a1d2f60_add_document_rls_and_append_only_decisions.py"
)


def _load_migration():
    spec = importlib.util.spec_from_file_location(
        "document_rls_append_only_migration",
        MIGRATION_PATH,
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_downgrade_restores_all_revoked_retrieval_decision_privileges(
    monkeypatch,
):
    migration = _load_migration()
    statements: list[str] = []
    monkeypatch.setattr(
        migration.op,
        "execute",
        lambda statement: statements.append(str(statement)),
    )

    migration.downgrade()

    normalized = [
        " ".join(statement.split()).upper() for statement in statements
    ]
    restore_grant = (
        "GRANT UPDATE, DELETE, TRUNCATE "
        "ON DOCUMENTS.DOCUMENT_RETRIEVAL_DECISIONS "
        "TO EF_PORTFOLIO_APP_USER"
    )
    assert any(restore_grant in statement for statement in normalized)


def test_downgrade_removes_append_only_and_tenant_rls_controls(monkeypatch):
    migration = _load_migration()
    statements: list[str] = []
    monkeypatch.setattr(
        migration.op,
        "execute",
        lambda statement: statements.append(str(statement)),
    )

    migration.downgrade()

    sql = "\n".join(statements).upper()
    assert (
        "DROP TRIGGER IF EXISTS TRG_DOCUMENT_RETRIEVAL_DECISIONS_APPEND_ONLY"
        in sql
    )
    assert (
        "DROP FUNCTION IF EXISTS DOCUMENTS.REJECT_RETRIEVAL_DECISION_MUTATION()"
        in sql
    )
    assert "DROP POLICY IF EXISTS" in sql
    assert "DISABLE ROW LEVEL SECURITY" in sql
