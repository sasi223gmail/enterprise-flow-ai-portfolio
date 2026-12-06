"""Register an already-governed COA document version against a production batch.

The command never creates or uploads a COA. The source must already be active,
available, successfully extracted, chunked, embedded, and explicitly approved.

Dry-run is the default. Writes are restricted to the isolated test database.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sqlalchemy import URL, create_engine, select, text
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from enterprise_flow_ai_api.core.config import get_settings
from enterprise_flow_ai_api.models.documents import (
    Document,
    DocumentChunkSet,
    DocumentExtraction,
    DocumentProductionBatch,
    DocumentRetrievalDecision,
    DocumentVersion,
)
from enterprise_flow_ai_api.models.mqt import ProductionBatchReference
from enterprise_flow_ai_api.models.platform.organization import Organization


COA_DOCUMENT_TYPES = frozenset({"COA", "CERTIFICATE_OF_ANALYSIS"})


def validate_coa_document_type(document_type: str) -> None:
    if document_type.upper() not in COA_DOCUMENT_TYPES:
        raise ValueError("The selected document must have type COA or CERTIFICATE_OF_ANALYSIS.")


def validate_facility_scope(document_facility_id, batch_facility_id) -> None:
    if document_facility_id is not None and document_facility_id != batch_facility_id:
        raise ValueError("COA document facility does not match the production batch facility.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch-number", required=True)
    parser.add_argument("--document-reference", required=True)
    parser.add_argument("--version-number", type=int)
    parser.add_argument("--apply", action="store_true", help="Persist the COA-to-batch association.")
    args = parser.parse_args()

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
        with engine.begin() as connection:
            if not args.apply:
                connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            database = connection.execute(text("SELECT current_database()")).scalar_one()
            user = connection.execute(text("SELECT current_user")).scalar_one()
            if database != settings.database_testdb_name or database == settings.database_name:
                raise RuntimeError("Refusing to register a COA outside the isolated test database.")
            if user != settings.migration_user:
                raise RuntimeError("Refusing unexpected database user.")

            with Session(bind=connection) as db:
                organization = db.scalar(
                    select(Organization).where(Organization.code == "NORTHSTAR")
                )
                if organization is None:
                    raise RuntimeError("NORTHSTAR organization was not found.")
                batch = db.scalar(select(ProductionBatchReference).where(
                    ProductionBatchReference.organization_id == organization.id,
                    ProductionBatchReference.batch_number == args.batch_number,
                ))
                if batch is None:
                    raise RuntimeError(f"Batch {args.batch_number} was not found.")

                document = db.scalar(select(Document).where(
                    Document.organization_id == batch.organization_id,
                    Document.external_reference == args.document_reference,
                    Document.status == "ACTIVE",
                ))
                if document is None:
                    raise RuntimeError(f"Active document {args.document_reference} was not found.")
                validate_coa_document_type(document.document_type)
                validate_facility_scope(document.facility_id, batch.facility_id)

                version_statement = select(DocumentVersion).where(
                    DocumentVersion.organization_id == batch.organization_id,
                    DocumentVersion.document_id == document.id,
                    DocumentVersion.status == "AVAILABLE",
                )
                if args.version_number is not None:
                    version_statement = version_statement.where(
                        DocumentVersion.version_number == args.version_number,
                    )
                version = db.scalar(
                    version_statement.order_by(DocumentVersion.version_number.desc()).limit(1)
                )
                if version is None:
                    raise RuntimeError("No matching available COA document version was found.")

                chunk_sets = db.scalars(select(DocumentChunkSet).where(
                    DocumentChunkSet.organization_id == batch.organization_id,
                    DocumentChunkSet.document_id == document.id,
                    DocumentChunkSet.document_version_id == version.id,
                    DocumentChunkSet.scope_code == "MQT_QUALITY",
                    DocumentChunkSet.status == "CHUNKED",
                    DocumentChunkSet.embedding_status == "EMBEDDED",
                    (DocumentChunkSet.facility_id.is_(None))
                    | (DocumentChunkSet.facility_id == batch.facility_id),
                )).all()
                approved = []
                for chunk_set in chunk_sets:
                    latest = db.scalar(select(DocumentRetrievalDecision).where(
                        DocumentRetrievalDecision.organization_id == batch.organization_id,
                        DocumentRetrievalDecision.chunk_set_id == chunk_set.id,
                    ).order_by(DocumentRetrievalDecision.decision_sequence.desc()).limit(1))
                    extraction = db.scalar(select(DocumentExtraction).where(
                        DocumentExtraction.organization_id == batch.organization_id,
                        DocumentExtraction.id == chunk_set.extraction_id,
                        DocumentExtraction.status == "SUCCEEDED",
                    ))
                    if latest is not None and latest.decision_type == "APPROVED" and extraction is not None:
                        approved.append(chunk_set)
                if len(approved) != 1:
                    raise RuntimeError(
                        "Exactly one currently approved, extracted and embedded MQT_QUALITY "
                        f"chunk set is required; found {len(approved)}."
                    )

                existing = db.scalar(select(DocumentProductionBatch).where(
                    DocumentProductionBatch.organization_id == batch.organization_id,
                    DocumentProductionBatch.document_id == document.id,
                    DocumentProductionBatch.document_version_id == version.id,
                    DocumentProductionBatch.production_batch_reference_id == batch.id,
                    DocumentProductionBatch.purpose == "COA",
                    DocumentProductionBatch.status == "ACTIVE",
                ))
                if existing is not None:
                    print(f"UNCHANGED {args.document_reference} v{version.version_number} -> {args.batch_number}")
                    return 0

                print(f"{'WOULD REGISTER' if not args.apply else 'REGISTER'} COA {document.title}")
                print(f"Batch: {batch.batch_number} | facility: {batch.facility_id}")
                print(f"Document: {document.external_reference} | version: {version.version_number}")
                print(f"Approved embedded chunk set: {approved[0].id}")
                if args.apply:
                    db.add(DocumentProductionBatch(
                        organization_id=batch.organization_id,
                        document_id=document.id,
                        document_version_id=version.id,
                        production_batch_reference_id=batch.id,
                        purpose="COA",
                        status="ACTIVE",
                    ))
                    db.flush()
                    db.commit()
                    print("COA-to-batch association committed.")
                else:
                    print("DRY RUN: no writes performed.")
        return 0
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
