"""Read-only verification of batch-scoped MQT COA evidence registration."""
from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy import URL, create_engine, func, select, text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from enterprise_flow_ai_api.core.config import get_settings
from enterprise_flow_ai_api.models.documents import DocumentProductionBatch


def main() -> int:
    settings = get_settings()
    password = settings.migration_password.get_secret_value()
    if not settings.migration_user or not password:
        raise RuntimeError("Migration database access is not configured.")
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
            connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            database = connection.execute(text("SELECT current_database()")).scalar_one()
            if database != settings.database_testdb_name or database == settings.database_name:
                raise RuntimeError("Refusing to verify a database outside the isolated test database.")
            count = connection.scalar(
                select(func.count()).select_from(DocumentProductionBatch).where(
                    DocumentProductionBatch.status == "ACTIVE",
                    DocumentProductionBatch.purpose == "COA",
                )
            )
            print(f"Database: {database}")
            print(f"Active batch-linked COA associations: {count}")
            print("This check verifies association metadata only; assistant retrieval separately revalidates document version, extraction, embeddings, latest approval, organization and facility.")
        return 0
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
