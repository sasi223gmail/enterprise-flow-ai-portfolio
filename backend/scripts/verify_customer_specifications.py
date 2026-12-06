"""Read-only verification of the synthetic customer master and Northstar fallback."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sqlalchemy import URL, create_engine, func, select, text
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.core.config import get_settings
from enterprise_flow_ai_api.models.documents.document_rag import (
    DocumentChunkSet,
    DocumentRetrievalDecision,
)
from enterprise_flow_ai_api.models.mqt.customer_quality_specification import (
    Customer,
    CustomerQualitySpecification,
)
from enterprise_flow_ai_api.models.mqt.mqt_references import ProductReference
from enterprise_flow_ai_api.models.platform.organization import Organization

EXPECTED = {"MARS01": "Mars", "THEH01": "The Hershey Company", "FERR01": "Ferrero", "MOND01": "Mondelez International"}

def main() -> int:
    settings = get_settings()
    password = settings.migration_password.get_secret_value()
    if not password:
        raise RuntimeError("EF_MIGRATION_PASSWORD is required.")
    url = URL.create("postgresql+psycopg", username=settings.migration_user, password=password,
        host=settings.database_host, port=settings.database_port, database=settings.database_testdb_name)
    engine = create_engine(url, pool_pre_ping=True)
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            dbname = connection.execute(text("SELECT current_database()")).scalar_one()
            if dbname != settings.database_testdb_name or dbname == settings.database_name:
                raise RuntimeError("Verifier refused a non-test database.")
            if connection.execute(text("SELECT current_user")).scalar_one() != settings.migration_user:
                raise RuntimeError("Verifier refused an unexpected database user.")
            with Session(bind=connection) as db:
                org = db.scalar(select(Organization).where(Organization.code == "NORTHSTAR"))
                if org is None:
                    raise RuntimeError("NORTHSTAR organization missing.")
                customers = db.scalars(select(Customer).where(Customer.organization_id == org.id)).all()
                actual = {row.customer_code: row.display_name for row in customers}
                checks = {
                    "four synthetic customers": actual == EXPECTED,
                    "customer IDs match naming convention": all(row.is_synthetic for row in customers),
                }
                product = db.scalar(select(ProductReference).where(ProductReference.organization_id == org.id, ProductReference.product_code == "NS-CHIPS"))
                defaults = db.scalars(select(CustomerQualitySpecification).where(
                    CustomerQualitySpecification.organization_id == org.id,
                    CustomerQualitySpecification.customer_id.is_(None),
                    CustomerQualitySpecification.is_northstar_default.is_(True),
                    CustomerQualitySpecification.product_reference_id == product.id if product else False,
                    CustomerQualitySpecification.status == "APPROVED",
                )).all()
                checks["Northstar NS-CHIPS fallback exists"] = len(defaults) == 1
                if defaults:
                    spec = defaults[0]
                    latest = db.scalar(select(DocumentRetrievalDecision).where(
                        DocumentRetrievalDecision.organization_id == org.id,
                        DocumentRetrievalDecision.chunk_set_id == spec.source_chunk_set_id,
                    ).order_by(DocumentRetrievalDecision.decision_sequence.desc()).limit(1))
                    chunkset = db.scalar(select(DocumentChunkSet).where(DocumentChunkSet.organization_id == org.id, DocumentChunkSet.id == spec.source_chunk_set_id))
                    checks["Northstar source remains approved and embedded"] = bool(latest and latest.decision_type == "APPROVED" and chunkset and chunkset.embedding_status == "EMBEDDED")
                checks["no customer specification limits were seeded"] = db.scalar(select(func.count()).select_from(CustomerQualitySpecification).where(CustomerQualitySpecification.organization_id == org.id, CustomerQualitySpecification.customer_id.is_not(None))) == 0
                for label, passed in checks.items():
                    print(f"{'PASS' if passed else 'FAIL'} {label}")
                return 0 if all(checks.values()) else 1
    finally:
        engine.dispose()

if __name__ == "__main__":
    raise SystemExit(main())
