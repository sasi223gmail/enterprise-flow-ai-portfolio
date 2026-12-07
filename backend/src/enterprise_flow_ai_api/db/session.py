from sqlalchemy import URL, MetaData, create_engine, event, text
from sqlalchemy.orm import (
    DeclarativeBase,
    sessionmaker,
)
from sqlalchemy.orm import (
    Session as SQLAlchemySession,
)

from enterprise_flow_ai_api.core.config import get_settings

settings = get_settings()

database_url = URL.create(
    drivername="postgresql+psycopg",
    username=settings.database_user,
    password=settings.database_password.get_secret_value(),
    host=settings.database_host,
    port=settings.database_port,
    database=settings.database_name,
)

engine = create_engine(
    database_url,
    pool_pre_ping=True,
    echo=settings.environment == "development",
)


SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
)


@event.listens_for(SQLAlchemySession, "after_begin")
def _apply_transaction_tenant_context(
    session: SQLAlchemySession,
    transaction,
    connection,
) -> None:
    """Reapply the session's tenant context after every transaction boundary."""
    organization_id = session.info.get("organization_id")
    if organization_id is not None:
        connection.execute(
            text(
                "SELECT set_config("
                "'app.organization_id', :organization_id, true)"
            ),
            {"organization_id": str(organization_id)},
        )


class Base(DeclarativeBase):
    """Base class for SQLAlchemy ORM models."""

    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": ("fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s"),
            "pk": "pk_%(table_name)s",
        }
    )


def get_db():
    """Provide a database session and always close it afterward."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
