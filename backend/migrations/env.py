"""Alembic environment for the isolated EnterpriseFlow AI Portfolio database."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import URL, create_engine, pool

from enterprise_flow_ai_api import models
from enterprise_flow_ai_api.core.config import get_settings

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = models.Base.metadata
settings = get_settings()

APPLICATION_SCHEMAS = frozenset(
    {
        "identity",
        "platform",
        "documents",
        "workflow",
        "o2c",
        "s2p",
        "mqt",
        "audit",
    }
)


def include_name(name: str | None, type_: str, parent_names: dict) -> bool:
    """Limit Alembic schema discovery to the approved application schemas."""
    if type_ == "schema":
        return name in APPLICATION_SCHEMAS
    return True


def get_migration_database_url(database_name: str | None = None) -> URL:
    """Build the migration URL using the dedicated migration account."""
    password = settings.migration_password.get_secret_value()

    if not settings.migration_user or not password:
        raise RuntimeError(
            "MIGRATION_USER and EF_MIGRATION_PASSWORD must be configured."
        )

    return URL.create(
        drivername="postgresql+psycopg",
        username=settings.migration_user,
        password=password,
        host=settings.database_host,
        port=settings.database_port,
        database=database_name or settings.database_name,
    )


def get_target_database_name() -> str:
    """Select the application or test database explicitly."""
    target = context.get_x_argument(as_dictionary=True).get("database", "application")

    if target == "application":
        return settings.database_name

    if target == "test":
        return settings.database_testdb_name

    raise RuntimeError(
        "Invalid migration target. Use -x database=application or -x database=test."
    )


def configure_context(**kwargs: object) -> None:
    """Apply shared metadata and schema-discovery settings."""
    context.configure(
        target_metadata=target_metadata,
        include_schemas=True,
        include_name=include_name,
        compare_type=True,
        version_table_schema="public",
        **kwargs,
    )


def run_migrations_offline() -> None:
    """Render migration SQL without opening a database connection."""
    configure_context(
        url=get_migration_database_url(get_target_database_name()),
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations using the dedicated migration account."""
    connectable = create_engine(
        get_migration_database_url(get_target_database_name()),
        poolclass=pool.NullPool,
    )

    try:
        with connectable.connect() as connection:
            configure_context(connection=connection)

            with context.begin_transaction():
                context.run_migrations()
    finally:
        connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
