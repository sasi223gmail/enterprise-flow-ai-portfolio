"""Apply Alembic migrations to the isolated Stage 9 PostgreSQL test database.

Dry-run by default. A real migration requires both --apply and
EF_ALLOW_STAGE9_TEST_DB_MUTATIONS=1. The target is always the configured
database_testdb_name and migration_user; application databases are rejected.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import URL, create_engine, text

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT / "src"))

from enterprise_flow_ai_api.core.config import get_settings


def validate_test_database() -> tuple[str, str, str, str]:
    settings = get_settings()
    password = settings.migration_password.get_secret_value()
    if not password:
        raise RuntimeError("EF_MIGRATION_PASSWORD is required.")

    url = URL.create(
        "postgresql+psycopg",
        username=settings.migration_user,
        password=password,
        host=settings.database_host,
        port=settings.database_port,
        database=settings.database_testdb_name,
    )
    engine = create_engine(url, pool_pre_ping=True)
    try:
        with engine.connect() as connection:
            database_name = connection.execute(
                text("SELECT current_database()")
            ).scalar_one()
            database_user = connection.execute(
                text("SELECT current_user")
            ).scalar_one()
            read_only = connection.execute(
                text("SHOW transaction_read_only")
            ).scalar_one()
            server_version = connection.execute(
                text("SHOW server_version")
            ).scalar_one()
            vector_version = connection.execute(
                text(
                    "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
                )
            ).scalar_one_or_none()
    finally:
        engine.dispose()

    if database_name != settings.database_testdb_name:
        raise RuntimeError(
            f"Refusing unexpected database {database_name!r}; expected "
            f"{settings.database_testdb_name!r}."
        )
    if database_name == settings.database_name:
        raise RuntimeError("Refusing to run Stage 9 mutations on the application database.")
    if database_user != settings.migration_user:
        raise RuntimeError(
            f"Refusing database user {database_user!r}; expected migration user."
        )
    if read_only != "off":
        raise RuntimeError("The configured test database is read-only.")
    if vector_version is None:
        raise RuntimeError(
            "pgvector extension is missing from the test database; "
            "installing extensions is outside this script's scope."
        )
    return database_name, database_user, server_version, vector_version


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply migrations. Without this flag, only print the plan.",
    )
    args = parser.parse_args()

    settings = get_settings()
    print("Stage 9 test database migration plan")
    print(f"Host: {settings.database_host}:{settings.database_port}")
    print(f"Database: {settings.database_testdb_name}")
    print(f"Migration user: {settings.migration_user}")
    print("Operation: alembic upgrade head (test target only)")
    print("No database is dropped, truncated, or reset.")

    if not args.apply:
        print("DRY RUN — no connection or mutation performed.")
        print("To apply: set EF_ALLOW_STAGE9_TEST_DB_MUTATIONS=1 and pass --apply.")
        return 0

    if os.getenv("EF_ALLOW_STAGE9_TEST_DB_MUTATIONS") != "1":
        raise RuntimeError(
            "Explicit opt-in required: EF_ALLOW_STAGE9_TEST_DB_MUTATIONS=1."
        )

    database_name, database_user, server_version, vector_version = (
        validate_test_database()
    )
    print(f"Validated target: {database_name} as {database_user}")
    print(f"PostgreSQL: {server_version}; pgvector: {vector_version}")

    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_ROOT / "migrations"))
    config.cmd_opts = argparse.Namespace(x=["database=test"])
    command.upgrade(config, "head")
    print("Stage 9 test database migrations completed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
