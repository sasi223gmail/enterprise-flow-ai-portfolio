"""Register a customer specification against an already approved MQT source version.

This command creates specification metadata only. The source document version
and exact chunk set must already be available, embedded, and approved through
the document governance workflow. It never uploads documents or invents limits.

Dry-run:
    uv run python scripts/register_customer_quality_specification.py --help

Apply is restricted to the isolated test database and requires --apply.
"""
from __future__ import annotations

import argparse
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


def validate_scope(scope: str, product_code: str | None) -> None:
    if scope == "PRODUCT" and not product_code:
        raise ValueError("PRODUCT scope requires --product-code.")
    if scope == "GLOBAL" and product_code:
        raise ValueError("GLOBAL scope must not include --product-code.")


def parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Use ISO date format YYYY-MM-DD.") from exc


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--customer-code", required=True)
    parser.add_argument("--scope", choices=("GLOBAL", "PRODUCT"), required=True)
    parser.add_argument("--product-code")
    parser.add_argument("--source-reference", required=True, help="Document external_reference already governed in MQT_QUALITY.")
    parser.add_argument("--specification-number", required=True)
    parser.add_argument("--title")
    parser.add_argument("--revision", required=True)
    parser.add_argument("--effective-from", required=True, type=parse_date)
    parser.add_argument("--effective-to", type=parse_date)
    parser.add_argument("--synthetic-disclaimer")
    parser.add_argument("--apply", action="store_true", help="Persist the approved specification mapping.")
    args = parser.parse_args()
    validate_scope(args.scope, args.product_code)
    if args.effective_to and args.effective_to < args.effective_from:
        parser.error("--effective-to cannot be earlier than --effective-from.")

    settings = get_settings()
    password = settings.migration_password.get_secret_value()
    if not password:
        raise RuntimeError("EF_MIGRATION_PASSWORD is required.")
    url = URL.create(
        "postgresql+psycopg", username=settings.migration_user, password=password,
        host=settings.database_host, port=settings.database_port,
        database=settings.database_testdb_name,
    )
    engine = create_engine(url, pool_pre_ping=True)
    try:
        with engine.begin() as connection:
            if not args.apply:
                connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            database = connection.execute(text("SELECT current_database()")).scalar_one()
            user = connection.execute(text("SELECT current_user")).scalar_one()
            if database != settings.database_testdb_name or database == settings.database_name:
                raise RuntimeError("Refusing to register a specification outside the isolated test database.")
            if user != settings.migration_user:
                raise RuntimeError("Refusing unexpected database user.")
            with Session(bind=connection) as db:
                organization = db.scalar(select(Organization).where(Organization.code == "NORTHSTAR"))
                if organization is None:
                    raise RuntimeError("NORTHSTAR organization not found.")
                customer = db.scalar(select(Customer).where(
                    Customer.organization_id == organization.id,
                    Customer.customer_code == args.customer_code,
                    Customer.status == "ACTIVE",
                ))
                if customer is None:
                    raise RuntimeError(f"Active customer {args.customer_code} was not found.")
                product = None
                if args.scope == "PRODUCT":
                    product = db.scalar(select(ProductReference).where(
                        ProductReference.organization_id == organization.id,
                        ProductReference.product_code == args.product_code,
                        ProductReference.status == "ACTIVE",
                    ))
                    if product is None:
                        raise RuntimeError(f"Active product {args.product_code} was not found.")

                document = db.scalar(select(Document).where(
                    Document.organization_id == organization.id,
                    Document.external_reference == args.source_reference,
                    Document.status == "ACTIVE",
                ))
                if document is None:
                    raise RuntimeError(f"Active source document {args.source_reference} was not found.")
                version = db.scalar(select(DocumentVersion).where(
                    DocumentVersion.organization_id == organization.id,
                    DocumentVersion.document_id == document.id,
                    DocumentVersion.status == "AVAILABLE",
                ).order_by(DocumentVersion.version_number.desc()).limit(1))
                if version is None:
                    raise RuntimeError("No available source document version was found.")

                chunk_sets = db.scalars(select(DocumentChunkSet).where(
                    DocumentChunkSet.organization_id == organization.id,
                    DocumentChunkSet.document_id == document.id,
                    DocumentChunkSet.document_version_id == version.id,
                    DocumentChunkSet.scope_code == "MQT_QUALITY",
                    DocumentChunkSet.status == "CHUNKED",
                    DocumentChunkSet.embedding_status == "EMBEDDED",
                )).all()
                approved = []
                for chunk_set in chunk_sets:
                    latest = db.scalar(select(DocumentRetrievalDecision).where(
                        DocumentRetrievalDecision.organization_id == organization.id,
                        DocumentRetrievalDecision.chunk_set_id == chunk_set.id,
                    ).order_by(DocumentRetrievalDecision.decision_sequence.desc()).limit(1))
                    if latest is not None and latest.decision_type == "APPROVED":
                        approved.append(chunk_set)
                if len(approved) != 1:
                    raise RuntimeError(
                        "Exactly one currently approved embedded chunk set is required "
                        f"for {args.source_reference} version {version.version_number}; found {len(approved)}."
                    )
                chunk_set = approved[0]
                existing = db.scalar(select(CustomerQualitySpecification).where(
                    CustomerQualitySpecification.organization_id == organization.id,
                    CustomerQualitySpecification.specification_number == args.specification_number,
                    CustomerQualitySpecification.revision == args.revision,
                ))
                if existing is not None:
                    if existing.source_chunk_set_id == chunk_set.id and existing.customer_id == customer.id:
                        print(f"UNCHANGED {args.specification_number} revision {args.revision}")
                        return 0
                    raise RuntimeError("Specification number/revision already exists with different ownership or source.")
                print(f"{'WOULD REGISTER' if not args.apply else 'REGISTER'} {args.customer_code} | {args.scope} | {args.product_code or 'ALL PRODUCTS'}")
                print(f"Source: {document.title} | version {version.version_number} | approved chunk set {chunk_set.id}")
                print(f"Effective: {args.effective_from} through {args.effective_to or 'open-ended'}")
                print("No specification requirement values are inserted by this command.")
                if args.apply:
                    db.add(CustomerQualitySpecification(
                        organization_id=organization.id,
                        customer_id=customer.id,
                        is_northstar_default=False,
                        product_reference_id=product.id if product else None,
                        scope_code=args.scope,
                        specification_number=args.specification_number,
                        title=args.title or document.title,
                        revision=args.revision,
                        status="APPROVED",
                        effective_from=args.effective_from,
                        effective_to=args.effective_to,
                        source_document_id=document.id,
                        source_chunk_set_id=chunk_set.id,
                        source_document_version=version.version_number,
                        synthetic_disclaimer=args.synthetic_disclaimer,
                    ))
                    db.flush()
                    db.commit()
                    print("Specification mapping committed.")
                else:
                    print("DRY RUN: no writes performed.")
        return 0
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
