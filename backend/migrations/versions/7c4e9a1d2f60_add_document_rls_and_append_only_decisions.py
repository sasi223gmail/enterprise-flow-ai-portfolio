"""Add database-enforced tenant isolation and immutable retrieval decisions.

Revision ID: 7c4e9a1d2f60
Revises: 4c7d2e9a1b60
"""

from collections.abc import Sequence

from alembic import op

revision: str = "7c4e9a1d2f60"
down_revision: str | Sequence[str] | None = (
    "4c7d2e9a1b60",
    "8a1ebe2f3624",
)
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TENANT_TABLES = (
    ("documents", "documents"),
    ("documents", "document_versions"),
    ("documents", "document_extractions"),
    ("documents", "document_chunk_sets"),
    ("documents", "document_chunks"),
    ("documents", "document_retrieval_decisions"),
    ("mqt", "customers"),
    ("mqt", "customer_quality_specifications"),
    ("mqt", "customer_quality_specification_requirements"),
)


def upgrade() -> None:
    """Enable fail-closed organization RLS for the runtime application role."""
    for schema, table in _TENANT_TABLES:
        policy_name = f"rls_{table}_organization"
        op.execute(
            f'ALTER TABLE "{schema}"."{table}" ENABLE ROW LEVEL SECURITY'
        )
        op.execute(
            f"""
            CREATE POLICY "{policy_name}"
            ON "{schema}"."{table}"
            FOR ALL
            TO ef_portfolio_app_user
            USING (
                organization_id =
                NULLIF(current_setting('app.organization_id', true), '')::uuid
            )
            WITH CHECK (
                organization_id =
                NULLIF(current_setting('app.organization_id', true), '')::uuid
            )
            """
        )

    op.execute(
        """
        CREATE FUNCTION documents.reject_retrieval_decision_mutation()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RAISE EXCEPTION
                'document retrieval decisions are append-only; append a new decision'
                USING ERRCODE = '55000';
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_document_retrieval_decisions_append_only
        BEFORE UPDATE OR DELETE ON documents.document_retrieval_decisions
        FOR EACH ROW
        EXECUTE FUNCTION documents.reject_retrieval_decision_mutation()
        """
    )
    op.execute(
        """
        REVOKE UPDATE, DELETE, TRUNCATE
        ON documents.document_retrieval_decisions
        FROM ef_portfolio_app_user
        """
    )
    op.execute(
        """
        GRANT SELECT, INSERT
        ON documents.document_retrieval_decisions
        TO ef_portfolio_app_user
        """
    )


def downgrade() -> None:
    """Remove the controls introduced by this migration."""
    op.execute(
        "DROP TRIGGER IF EXISTS trg_document_retrieval_decisions_append_only "
        "ON documents.document_retrieval_decisions"
    )
    op.execute(
        "DROP FUNCTION IF EXISTS documents.reject_retrieval_decision_mutation()"
    )
    op.execute(
        """
        GRANT UPDATE, DELETE
        ON documents.document_retrieval_decisions
        TO ef_portfolio_app_user
        """
    )
    for schema, table in reversed(_TENANT_TABLES):
        op.execute(
            f'DROP POLICY IF EXISTS "rls_{table}_organization" '
            f'ON "{schema}"."{table}"'
        )
        op.execute(
            f'ALTER TABLE "{schema}"."{table}" DISABLE ROW LEVEL SECURITY'
        )
