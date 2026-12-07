"""Isolated PostgreSQL integration-test fixtures."""

import os
from collections.abc import Generator

import pytest
from sqlalchemy import URL, create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.core.config import get_settings


@pytest.fixture(scope="session")
def postgres_engine() -> Generator[Engine, None, None]:
    """Connect only to the dedicated portfolio integration-test database."""
    if os.getenv("EF_RUN_POSTGRES_INTEGRATION") != "1":
        pytest.skip(
            "Set EF_RUN_POSTGRES_INTEGRATION=1 to run PostgreSQL integration tests."
        )

    settings = get_settings()
    if settings.database_testdb_name == settings.database_name:
        pytest.fail("Integration-test database must differ from the application database.")
    password = settings.migration_password.get_secret_value()

    if not password:
        pytest.fail("Migration database password is not configured.")

    database_url = URL.create(
        drivername="postgresql+psycopg",
        username=settings.migration_user,
        password=password,
        host=settings.database_host,
        port=settings.database_port,
        database=settings.database_testdb_name,
    )

    engine = create_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
    )

    try:
        with engine.connect() as connection:
            database_name = connection.execute(
                text("SELECT current_database()")
            ).scalar_one()
            database_user = connection.execute(text("SELECT current_user")).scalar_one()

        if database_name != settings.database_testdb_name:
            pytest.fail(
                "Integration tests refused to run against unexpected "
                f"database: {database_name}"
            )

        if database_user != settings.migration_user:
            pytest.fail(
                "Integration tests must use the configured migration database account."
            )

        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def db_session(postgres_engine: Engine) -> Generator[Session, None, None]:
    """Run each integration test inside a rollback-only transaction."""
    connection = postgres_engine.connect()
    transaction = connection.begin()
    session = Session(
        bind=connection,
        autoflush=False,
        expire_on_commit=False,
    )

    try:
        yield session
    finally:
        session.close()
        if transaction.is_active:
            transaction.rollback()
        connection.close()

@pytest.fixture(scope="session")
def app_postgres_engine() -> Generator[Engine, None, None]:
    """Connect with the runtime role to exercise database-enforced RLS."""
    if os.getenv("EF_RUN_POSTGRES_INTEGRATION") != "1":
        pytest.skip(
            "Set EF_RUN_POSTGRES_INTEGRATION=1 to run PostgreSQL integration tests."
        )

    settings = get_settings()
    if settings.database_testdb_name == settings.database_name:
        pytest.fail("Integration-test database must differ from the application database.")
    password = settings.database_password.get_secret_value()
    if not password:
        pytest.fail("Application database password is not configured.")

    database_url = URL.create(
        drivername="postgresql+psycopg",
        username=settings.database_user,
        password=password,
        host=settings.database_host,
        port=settings.database_port,
        database=settings.database_testdb_name,
    )
    engine = create_engine(database_url, pool_pre_ping=True)
    try:
        with engine.connect() as connection:
            database_name = connection.execute(
                text("SELECT current_database()")
            ).scalar_one()
            database_user = connection.execute(
                text("SELECT current_user")
            ).scalar_one()
        if database_name != settings.database_testdb_name:
            pytest.fail(
                "RLS integration tests refused unexpected database: "
                f"{database_name}"
            )
        if database_user != settings.database_user:
            pytest.fail("RLS tests must use the configured application role.")
        yield engine
    finally:
        engine.dispose()
