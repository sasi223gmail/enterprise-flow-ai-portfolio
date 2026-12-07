"""Audit and optionally harden the Stage 9/10 PostgreSQL runtime roles.

The script is read-only by default and refuses non-test databases. It never
prints passwords or other connection secrets. Apply mode only tightens the
retrieval-decision grants; it does not create roles or change ownership.
"""

from __future__ import annotations

import argparse
import sys

from sqlalchemy import URL, create_engine, text

from enterprise_flow_ai_api.core.config import get_settings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--database",
        choices=("test",),
        default="test",
        help="Only the isolated portfolio test database is supported.",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Revoke UPDATE/DELETE/TRUNCATE on retrieval decisions from app role.",
    )
    args = parser.parse_args()

    settings = get_settings()
    if settings.database_user == settings.migration_user:
        parser.error("Application and migration database roles must be distinct.")
    if settings.database_testdb_name == settings.database_name:
        parser.error("The configured test database must differ from the application database.")
    if not settings.migration_password.get_secret_value():
        parser.error("The migration database password is not configured.")

    database_url = URL.create(
        drivername="postgresql+psycopg",
        username=settings.migration_user,
        password=settings.migration_password.get_secret_value(),
        host=settings.database_host,
        port=settings.database_port,
        database=settings.database_testdb_name,
    )
    engine = create_engine(database_url, pool_pre_ping=True)

    try:
        with engine.begin() as connection:
            database_name = connection.execute(
                text("SELECT current_database()")
            ).scalar_one()
            if database_name != settings.database_testdb_name:
                raise RuntimeError(
                    f"Refusing unexpected database: {database_name}"
                )

            role_rows = connection.execute(
                text(
                    """
                    SELECT rolname, rolsuper, rolcreatedb, rolcreaterole,
                           rolreplication, rolbypassrls
                    FROM pg_roles
                    WHERE rolname IN (:app_role, :migration_role)
                    ORDER BY rolname
                    """
                ),
                {
                    "app_role": settings.database_user,
                    "migration_role": settings.migration_user,
                },
            ).mappings().all()

            memberships = connection.execute(
                text(
                    """
                    SELECT parent.rolname AS granted_role,
                           member.rolname AS member_role,
                           m.admin_option
                    FROM pg_auth_members AS m
                    JOIN pg_roles AS parent ON parent.oid = m.roleid
                    JOIN pg_roles AS member ON member.oid = m.member
                    WHERE parent.rolname IN (:app_role, :migration_role)
                       OR member.rolname IN (:app_role, :migration_role)
                    ORDER BY 1, 2
                    """
                ),
                {
                    "app_role": settings.database_user,
                    "migration_role": settings.migration_user,
                },
            ).mappings().all()

            decision_grants = connection.execute(
                text(
                    """
                    SELECT privilege_type
                    FROM information_schema.role_table_grants
                    WHERE table_schema = 'documents'
                      AND table_name = 'document_retrieval_decisions'
                      AND grantee = :app_role
                    ORDER BY privilege_type
                    """
                ),
                {"app_role": settings.database_user},
            ).scalars().all()

            owners = connection.execute(
                text(
                    """
                    SELECT n.nspname AS schema_name, c.relname AS table_name,
                           r.rolname AS owner_name
                    FROM pg_class AS c
                    JOIN pg_namespace AS n ON n.oid = c.relnamespace
                    JOIN pg_roles AS r ON r.oid = c.relowner
                    WHERE n.nspname = 'documents'
                      AND c.relkind IN ('r', 'p')
                    ORDER BY c.relname
                    """
                )
            ).mappings().all()

            print(f"Database: {database_name}")
            print(f"Application role: {settings.database_user}")
            print(f"Migration role: {settings.migration_user}")
            print("Role attributes:")
            for row in role_rows:
                print(dict(row))
            print("Role memberships:")
            for row in memberships:
                print(dict(row))
            print("Retrieval-decision application grants:")
            print(sorted(decision_grants))
            print("Document table owners:")
            for row in owners:
                print(dict(row))

            if args.apply:
                connection.execute(
                    text(
                        "REVOKE UPDATE, DELETE, TRUNCATE "
                        "ON documents.document_retrieval_decisions "
                        "FROM ef_portfolio_app_user"
                    )
                )
                connection.execute(
                    text(
                        "GRANT SELECT, INSERT "
                        "ON documents.document_retrieval_decisions "
                        "TO ef_portfolio_app_user"
                    )
                )
                print("Applied retrieval-decision privilege hardening.")

            if args.apply:
                print(
                    "Review role attributes and ownership above manually; "
                    "this script intentionally does not change role attributes."
                )
    finally:
        engine.dispose()

    return 0


if __name__ == "__main__":
    sys.exit(main())
