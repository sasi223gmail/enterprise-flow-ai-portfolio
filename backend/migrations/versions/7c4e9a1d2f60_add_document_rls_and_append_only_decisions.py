"""Add database-enforced tenant isolation and immutable retrieval decisions.

Revision ID: 7c4e9a1d2f60
Revises: 4c7d2e9a1b60, 8a1ebe2f3624, 9d2a6f4c8b10
"""

from collections.abc import Sequence

from alembic import op

revision: str = "7c4e9a1d2f60"
down_revision: str | Sequence[str] | None = (
    "4c7d2e9a1b60",
    "8a1ebe2f3624",
    "9d2a6f4c8b10",
)
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_MQT_TENANT_TABLES = (
    ("mqt", "customers"),
    ("mqt", "customer_quality_specifications"),
    ("mqt", "customer_quality_specification_requirements"),
)


def upgrade() -> None:
    """Enable fail-closed organization RLS for the runtime application role."""
    # Discover every current organization-owned document table instead of
    # maintaining a partial list that could omit newly added RAG tables.
    op.execute(
        """
        DO $rls$
        DECLARE
            table_record record;
            policy_name text;
        BEGIN
            FOR table_record IN
                SELECT c.relname
                FROM pg_class AS c
                JOIN pg_namespace AS n ON n.oid = c.relnamespace
                WHERE n.nspname = 'documents'
                  AND c.relkind IN ('r', 'p')
                  AND EXISTS (
                      SELECT 1
                      FROM information_schema.columns AS col
                      WHERE col.table_schema = 'documents'
                        AND col.table_name = c.relname
                        AND col.column_name = 'organization_id'
                  )
            LOOP
                policy_name := left(
                    'rls_' || table_record.relname || '_organization',
                    63
                );
                EXECUTE format(
                    'ALTER TABLE documents.%I ENABLE ROW LEVEL SECURITY',
                    table_record.relname
                );
                EXECUTE format(
                    $policy$
                    CREATE POLICY %I ON documents.%I
                    FOR ALL TO ef_portfolio_app_user
                    USING (
                        organization_id =
                        NULLIF(current_setting('app.organization_id', true), '')::uuid
                    )
                    WITH CHECK (
                        organization_id =
                        NULLIF(current_setting('app.organization_id', true), '')::uuid
                    )
                    $policy$,
                    policy_name,
                    table_record.relname
                );
            END LOOP;
        END;
        $rls$
        """
    )

    for schema, table in _MQT_TENANT_TABLES:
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
        GRANT UPDATE, DELETE, TRUNCATE
        ON documents.document_retrieval_decisions
        TO ef_portfolio_app_user
        """
    )
    for schema, table in reversed(_MQT_TENANT_TABLES):
        op.execute(
            f'DROP POLICY IF EXISTS "rls_{table}_organization" '
            f'ON "{schema}"."{table}"'
        )
        op.execute(
            f'ALTER TABLE "{schema}"."{table}" DISABLE ROW LEVEL SECURITY'
        )

    op.execute(
        """
        DO $rls$
        DECLARE
            table_record record;
            policy_name text;
        BEGIN
            FOR table_record IN
                SELECT c.relname
                FROM pg_class AS c
                JOIN pg_namespace AS n ON n.oid = c.relnamespace
                WHERE n.nspname = 'documents'
                  AND c.relkind IN ('r', 'p')
                  AND EXISTS (
                      SELECT 1
                      FROM information_schema.columns AS col
                      WHERE col.table_schema = 'documents'
                        AND col.table_name = c.relname
                        AND col.column_name = 'organization_id'
                  )
            LOOP
                policy_name := left(
                    'rls_' || table_record.relname || '_organization',
                    63
                );
                EXECUTE format(
                    'DROP POLICY IF EXISTS %I ON documents.%I',
                    policy_name,
                    table_record.relname
                );
                EXECUTE format(
                    'ALTER TABLE documents.%I DISABLE ROW LEVEL SECURITY',
                    table_record.relname
                );
            END LOOP;
        END;
        $rls$
        """
    )
