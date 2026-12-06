"""Dry-run-first seed for synthetic customer identities and Northstar fallback mapping.

Run from backend:
    uv run python scripts/seed_customer_master.py
    uv run python scripts/seed_customer_master.py --apply

Writes are restricted to the configured isolated test database. No customer
specification limits, customer documents, approvals, or embeddings are created.
The Northstar fallback mapping points only to the existing approved internal
NS-CHIPS specification document/chunk set.
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from pathlib import Path

from sqlalchemy import URL, create_engine, select, text
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from enterprise_flow_ai_api.core.config import get_settings
from enterprise_flow_ai_api.models.documents.document import Document
from enterprise_flow_ai_api.models.documents.document_rag import (
    DocumentChunkSet,
    DocumentRetrievalDecision,
)
from enterprise_flow_ai_api.models.documents.document_version import DocumentVersion
from enterprise_flow_ai_api.models.mqt.customer_quality_specification import (
    Customer,
    CustomerQualitySpecification,
)
from enterprise_flow_ai_api.models.mqt.mqt_references import ProductReference
from enterprise_flow_ai_api.models.platform.organization import Organization

SYNTHETIC_CUSTOMERS = ("Mars", "The Hershey Company", "Ferrero", "Mondelez International")
NORTHSTAR_SOURCE_REFERENCE = "NS-CHIPS-SPEC-001"
NORTHSTAR_SPEC_EFFECTIVE_FROM = date(2026, 1, 1)


def customer_code(name: str, sequence: int = 1) -> str:
    """Use first four alphanumeric name characters plus a two-digit sequence."""
    prefix = "".join(re.findall(r"[A-Za-z0-9]", name)).upper()[:4]
    if len(prefix) != 4 or not 1 <= sequence <= 99:
        raise ValueError("Customer name must yield four characters and sequence must be 01-99.")
    return f"{prefix}{sequence:02d}"


def find_approved_northstar_source(db: Session, organization_id):
    document = db.scalar(select(Document).where(
        Document.organization_id == organization_id,
        Document.external_reference == NORTHSTAR_SOURCE_REFERENCE,
        Document.status == "ACTIVE",
    ))
    if document is None:
        raise RuntimeError(f"Northstar source document {NORTHSTAR_SOURCE_REFERENCE} was not found.")
    version = db.scalar(select(DocumentVersion).where(
        DocumentVersion.organization_id == organization_id,
        DocumentVersion.document_id == document.id,
        DocumentVersion.status == "AVAILABLE",
    ).order_by(DocumentVersion.version_number.desc()).limit(1))
    if version is None:
        raise RuntimeError("No available Northstar specification version was found.")
    chunk_sets = db.scalars(select(DocumentChunkSet).where(
        DocumentChunkSet.organization_id == organization_id,
        DocumentChunkSet.document_id == document.id,
        DocumentChunkSet.document_version_id == version.id,
        DocumentChunkSet.scope_code == "MQT_QUALITY",
        DocumentChunkSet.status == "CHUNKED",
        DocumentChunkSet.embedding_status == "EMBEDDED",
    )).all()
    for chunk_set in chunk_sets:
        decision = db.scalar(select(DocumentRetrievalDecision).where(
            DocumentRetrievalDecision.organization_id == organization_id,
            DocumentRetrievalDecision.chunk_set_id == chunk_set.id,
        ).order_by(DocumentRetrievalDecision.decision_sequence.desc()).limit(1))
        if decision is not None and decision.decision_type == "APPROVED":
            return document, version, chunk_set
    raise RuntimeError("No currently approved and embedded Northstar specification chunk set was found.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Persist synthetic customer master and Northstar fallback mapping.")
    args = parser.parse_args()
    settings = get_settings()
    database = settings.database_testdb_name
    password = settings.migration_password.get_secret_value()
    if not password:
        raise RuntimeError("EF_MIGRATION_PASSWORD is required.")
    url = URL.create("postgresql+psycopg", username=settings.migration_user, password=password,
                     host=settings.database_host, port=settings.database_port, database=database)
    engine = create_engine(url, pool_pre_ping=True)
    try:
        with engine.begin() as connection:
            if not args.apply:
                connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            current = connection.execute(text("SELECT current_database()")).scalar_one()
            user = connection.execute(text("SELECT current_user")).scalar_one()
            if current != settings.database_testdb_name or current == settings.database_name:
                raise RuntimeError("Refusing to seed a non-test database.")
            if user != settings.migration_user:
                raise RuntimeError("Refusing unexpected database user.")
            with Session(bind=connection) as db:
                organization = db.scalar(select(Organization).where(Organization.code == "NORTHSTAR"))
                if organization is None:
                    raise RuntimeError("NORTHSTAR organization not found.")
                for name in SYNTHETIC_CUSTOMERS:
                    code = customer_code(name)
                    existing = db.scalar(select(Customer).where(
                        Customer.organization_id == organization.id,
                        Customer.customer_code == code,
                    ))
                    if existing is not None and (existing.display_name != name or not existing.is_synthetic):
                        raise RuntimeError(f"Existing customer {code} does not match the synthetic seed.")
                    print(f"{'UNCHANGED' if existing else 'WOULD CREATE' if not args.apply else 'CREATE'} {code} | {name}")
                    if args.apply and existing is None:
                        db.add(Customer(organization_id=organization.id, customer_code=code,
                                        display_name=name, is_synthetic=True, status="ACTIVE"))
                document, version, chunk_set = find_approved_northstar_source(db, organization.id)
                product = db.scalar(select(ProductReference).where(
                    ProductReference.organization_id == organization.id,
                    ProductReference.product_code == "NS-CHIPS",
                    ProductReference.status == "ACTIVE",
                ))
                if product is None:
                    raise RuntimeError("Northstar product NS-CHIPS was not found.")
                existing_default = db.scalar(select(CustomerQualitySpecification).where(
                    CustomerQualitySpecification.organization_id == organization.id,
                    CustomerQualitySpecification.customer_id.is_(None),
                    CustomerQualitySpecification.is_northstar_default.is_(True),
                    CustomerQualitySpecification.scope_code == "PRODUCT",
                    CustomerQualitySpecification.product_reference_id == product.id,
                    CustomerQualitySpecification.status == "APPROVED",
                ))
                if existing_default is None:
                    print(f"{'WOULD CREATE' if not args.apply else 'CREATE'} NORTHSTAR PRODUCT DEFAULT | {product.product_code} | {document.title} | version={version.version_number}")
                    if args.apply:
                        db.add(CustomerQualitySpecification(
                            organization_id=organization.id, customer_id=None,
                            is_northstar_default=True, product_reference_id=product.id,
                            scope_code="PRODUCT", specification_number=NORTHSTAR_SOURCE_REFERENCE,
                            title=document.title, revision=str(version.version_number), status="APPROVED",
                            effective_from=NORTHSTAR_SPEC_EFFECTIVE_FROM, effective_to=None,
                            source_document_id=document.id, source_chunk_set_id=chunk_set.id,
                            source_document_version=version.version_number,
                            synthetic_disclaimer="Northstar internal default specification; not a customer-specific specification.",
                        ))
                else:
                    print(f"UNCHANGED NORTHSTAR PRODUCT DEFAULT | {product.product_code} | {existing_default.specification_number}")
                if args.apply:
                    db.flush()
                    db.commit()
                    print("Seed committed.")
                else:
                    print("DRY RUN: no writes performed.")
        print("No customer-specific limits, documents, approvals, or embeddings were seeded.")
        return 0
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
