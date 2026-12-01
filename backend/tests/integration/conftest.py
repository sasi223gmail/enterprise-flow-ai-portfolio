"""Isolated PostgreSQL integration-test fixtures."""

import os
from collections.abc import Generator

import pytest
from sqlalchemy import URL, create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.core.config import get_settings

TEST_DATABASE_NAME = "enterpriseflow_portfolio_test_db"


@pytest.fixture(scope="session")
def postgres_engine() -> Generator[Engine, None, None]:
    """Connect only to the dedicated portfolio integration-test database."""
    if os.getenv("EF_RUN_POSTGRES_INTEGRATION") != "1":
        pytest.skip(
            "Set EF_RUN_POSTGRES_INTEGRATION=1 to run PostgreSQL integration tests."
        )

    settings = get_settings()
    password = settings.migration_password.get_secret_value()

    if not password:
        pytest.fail("Migration database password is not configured.")

    database_url = URL.create(
        drivername="postgresql+psycopg",
        username=settings.migration_user,
        password=password,
        host=settings.database_host,
        port=settings.database_port,
        database=TEST_DATABASE_NAME,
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

        if database_name != TEST_DATABASE_NAME:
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
