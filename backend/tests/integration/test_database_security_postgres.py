"""Database-layer tenant isolation and append-only governance tests."""

from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.engine import Engine

from enterprise_flow_ai_api.core.config import get_settings


def test_runtime_role_rls_is_fail_closed_and_tenant_scoped(
    app_postgres_engine: Engine,
) -> None:
    """The runtime role sees rows only for its transaction-local tenant."""
    with app_postgres_engine.begin() as connection:
        organization_id = connection.execute(
            text(
                "SELECT id FROM platform.organizations "
                "WHERE code = 'NORTHSTAR' AND status = 'ACTIVE' LIMIT 1"
            )
        ).scalar_one_or_none()
        if organization_id is None:
            pytest.skip("The isolated test database has no active NORTHSTAR org.")

        connection.execute(
            text(
                "SELECT set_config('app.organization_id', :tenant_id, true)"
            ),
            {"tenant_id": str(organization_id)},
        )
        document_id = uuid4()
        connection.execute(
            text(
                """
                INSERT INTO documents.documents
                    (id, organization_id, document_type, title,
                     external_reference, status)
                VALUES
                    (:id, :organization_id, 'SECURITY_TEST',
                     'RLS integration fixture', :external_reference, 'ACTIVE')
                """
            ),
            {
                "id": document_id,
                "organization_id": organization_id,
                "external_reference": f"RLS-TEST-{document_id}",
            },
        )

        # Missing context must fail closed even though the row exists.
        connection.execute(
            text("SELECT set_config('app.organization_id', '', true)")
        )
        assert connection.execute(
            text(
                "SELECT count(*) FROM documents.documents WHERE id = :id"
            ),
            {"id": document_id},
        ).scalar_one() == 0

        # A different tenant cannot see the row.
        connection.execute(
            text(
                "SELECT set_config('app.organization_id', :tenant_id, true)"
            ),
            {"tenant_id": str(uuid4())},
        )
        assert connection.execute(
            text(
                "SELECT count(*) FROM documents.documents WHERE id = :id"
            ),
            {"id": document_id},
        ).scalar_one() == 0

        # The owning tenant can see it.
        connection.execute(
            text(
                "SELECT set_config('app.organization_id', :tenant_id, true)"
            ),
            {"tenant_id": str(organization_id)},
        )
        assert connection.execute(
            text(
                "SELECT count(*) FROM documents.documents WHERE id = :id"
            ),
            {"id": document_id},
        ).scalar_one() == 1


def test_runtime_role_cannot_update_or_delete_retrieval_decisions(
    app_postgres_engine: Engine,
) -> None:
    """The runtime role has no mutation grants on decision history."""
    with app_postgres_engine.connect() as connection:
        privileges = connection.execute(
            text(
                """
                SELECT privilege_type
                FROM information_schema.role_table_grants
                WHERE table_schema = 'documents'
                  AND table_name = 'document_retrieval_decisions'
                  AND grantee = current_user
                """
            )
        ).scalars().all()

    assert "SELECT" in privileges
    assert "INSERT" in privileges
    assert "UPDATE" not in privileges
    assert "DELETE" not in privileges
    assert "TRUNCATE" not in privileges


def test_runtime_role_is_not_a_database_owner_or_rls_bypass(
    app_postgres_engine: Engine,
) -> None:
    """The runtime login is a constrained application role, not an admin."""
    settings = get_settings()
    with app_postgres_engine.connect() as connection:
        role = connection.execute(
            text(
                """
                SELECT rolsuper, rolcreatedb, rolcreaterole, rolbypassrls
                FROM pg_roles
                WHERE rolname = current_user
                """
            )
        ).one()

        can_assume_migration_role = connection.execute(
            text("SELECT pg_has_role(current_user, :migration_role, 'MEMBER')"),
            {"migration_role": settings.migration_user},
        ).scalar_one()

        owned_document_tables = connection.execute(
            text(
                """
                SELECT count(*)
                FROM pg_class AS c
                JOIN pg_namespace AS n ON n.oid = c.relnamespace
                WHERE n.nspname = 'documents'
                  AND c.relkind IN ('r', 'p')
                  AND c.relowner = (SELECT oid FROM pg_roles WHERE rolname = current_user)
                """
            )
        ).scalar_one()

    assert role == (False, False, False, False)
    assert owned_document_tables == 0
    assert can_assume_migration_role is False
