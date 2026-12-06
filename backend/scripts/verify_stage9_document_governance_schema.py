"""Read-only verification of the Stage 9 document/RAG schema in the test DB."""

from sqlalchemy import URL, create_engine, inspect, text

from enterprise_flow_ai_api.core.config import get_settings


REQUIRED_DOCUMENT_TABLES = {
    "documents",
    "document_versions",
    "document_extractions",
    "document_chunk_sets",
    "document_chunks",
    "document_retrieval_decisions",
}


def main() -> int:
    """Verify required existing tables and pgvector without changing the DB."""
    settings = get_settings()
    database_url = URL.create(
        drivername="postgresql+psycopg",
        username=settings.database_user,
        password=settings.database_password.get_secret_value(),
        host=settings.database_host,
        port=settings.database_port,
        database=settings.database_testdb_name,
    )
    engine = create_engine(database_url, pool_pre_ping=True)

    try:
        with engine.connect() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            inspector = inspect(connection)
            existing_tables = set(inspector.get_table_names(schema="documents"))
            missing_tables = sorted(REQUIRED_DOCUMENT_TABLES - existing_tables)
            vector_extension = connection.scalar(
                text(
                    "SELECT EXISTS ("
                    "SELECT 1 FROM pg_extension WHERE extname = 'vector'"
                    ")"
                )
            )

            print(f"Database target: {settings.database_testdb_name}")
            print("Transaction mode: READ ONLY")
            print(
                "Document tables: "
                + ("PASS" if not missing_tables else "FAIL")
            )
            if missing_tables:
                print("Missing tables: " + ", ".join(missing_tables))
            print(
                "pgvector extension: "
                + ("PASS" if vector_extension else "FAIL")
            )

            return 0 if not missing_tables and vector_extension else 1
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
