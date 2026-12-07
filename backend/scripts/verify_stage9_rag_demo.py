"""Read-only verification of the synthetic Stage 9 MQT RAG corpus.

Run from backend:
    uv run python scripts/verify_stage9_rag_demo.py

The transaction is read-only and always rolled back.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sqlalchemy import URL, create_engine, select, text
from sqlalchemy.orm import Session

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT / "src"))

from enterprise_flow_ai_api.core.config import get_settings
from enterprise_flow_ai_api.core.permission_catalog import (
    DOCUMENTS_RAG_APPROVE,
    DOCUMENTS_RAG_RETRIEVE,
    DOCUMENTS_RAG_REVOKE,
)
from enterprise_flow_ai_api.models.documents.document import Document
from enterprise_flow_ai_api.models.documents.document_rag import (
    DocumentChunk,
    DocumentChunkSet,
    DocumentRetrievalDecision,
)
from enterprise_flow_ai_api.models.documents.document_version import DocumentVersion
from enterprise_flow_ai_api.models.identity.permission import Permission
from enterprise_flow_ai_api.models.platform.facility import Facility
from enterprise_flow_ai_api.models.platform.organization import Organization

DATASET = "NORTHSTAR_STAGE9_RAG_SYNTHETIC"
EXPECTED = {
    "NS-CHIPS-SPEC-001",
    "NS-CHIPS-COA-001",
    "NS-CHIPS-METHOD-001",
    "NS-CHIPS-INJECTION-001",
    "NS-QMS-ORG-001",
    "NS-QMS-ATL-001",
    "NS-QMS-CHI-001",
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--expect-unapproved",
        action="store_true",
        help="Fail if any governance decision exists; use before first approval.",
    )
    args = parser.parse_args()
    settings = get_settings()
    password = settings.migration_password.get_secret_value()
    if not password:
        raise RuntimeError("EF_MIGRATION_PASSWORD is required.")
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
            user = connection.execute(text("SELECT current_user")).scalar_one()
            if database != settings.database_testdb_name or database == settings.database_name:
                raise RuntimeError("Verifier refused a non-test database.")
            if user != settings.migration_user:
                raise RuntimeError("Verifier refused an unexpected database user.")

            with Session(bind=connection, autoflush=False, expire_on_commit=False) as db:
                organization = db.scalar(select(Organization).where(Organization.code == "NORTHSTAR"))
                if organization is None:
                    raise RuntimeError("Northstar organization not found.")
                facilities = {
                    facility.code: facility
                    for facility in db.scalars(
                        select(Facility).where(
                            Facility.organization_id == organization.id,
                            Facility.status == "ACTIVE",
                        )
                    ).all()
                }
                documents = db.scalars(
                    select(Document).where(
                        Document.organization_id == organization.id,
                        Document.source_system == DATASET,
                    )
                ).all()
                keys = {document.external_reference for document in documents}
                missing_sources = EXPECTED - keys
                unexpected_sources = keys - EXPECTED
                if missing_sources:
                    print(f"Missing synthetic sources: {sorted(missing_sources)}")
                if unexpected_sources:
                    print(f"Unexpected synthetic sources: {sorted(unexpected_sources)}")

                document_ids = {document.id for document in documents}
                versions = db.scalars(
                    select(DocumentVersion).where(
                        DocumentVersion.organization_id == organization.id,
                        DocumentVersion.document_id.in_(document_ids),
                    )
                ).all()
                chunk_sets = db.scalars(
                    select(DocumentChunkSet).where(
                        DocumentChunkSet.organization_id == organization.id,
                        DocumentChunkSet.document_id.in_(document_ids),
                    )
                ).all()
                chunk_set_ids = {chunk_set.id for chunk_set in chunk_sets}
                chunks = db.scalars(
                    select(DocumentChunk).where(
                        DocumentChunk.organization_id == organization.id,
                        DocumentChunk.chunk_set_id.in_(chunk_set_ids),
                    )
                ).all()
                decisions = db.scalars(
                    select(DocumentRetrievalDecision).where(
                        DocumentRetrievalDecision.organization_id == organization.id,
                        DocumentRetrievalDecision.chunk_set_id.in_(chunk_set_ids),
                    )
                ).all()

                active_permission_codes = {
                    permission.code
                    for permission in db.scalars(
                        select(Permission).where(
                            Permission.code.in_(
                                (
                                    DOCUMENTS_RAG_RETRIEVE.code,
                                    DOCUMENTS_RAG_APPROVE.code,
                                    DOCUMENTS_RAG_REVOKE.code,
                                )
                            )
                        )
                    ).all()
                }
                documents_by_reference = {
                    document.external_reference: document for document in documents
                }
                spec_document = documents_by_reference.get("NS-CHIPS-SPEC-001")
                org_policy = documents_by_reference.get("NS-QMS-ORG-001")
                atlanta_policy = documents_by_reference.get("NS-QMS-ATL-001")
                chicago_policy = documents_by_reference.get("NS-QMS-CHI-001")
                miami_coa = documents_by_reference.get("NS-CHIPS-COA-001")
                document_scope_by_reference = {
                    document.external_reference: document.facility_id
                    for document in documents
                }
                chunk_scope_matches_document = all(
                    chunk_set.facility_id
                    == next(
                        document.facility_id
                        for document in documents
                        if document.id == chunk_set.document_id
                    )
                    for chunk_set in chunk_sets
                    if any(document.id == chunk_set.document_id for document in documents)
                )
                spec_versions = sorted(
                    version.version_number
                    for version in versions
                    if spec_document is not None and version.document_id == spec_document.id
                )
                decisions_are_scoped = all(
                    decision.chunk_set_id in chunk_set_ids
                    and decision.decision_type in {"APPROVED", "REVOKED"}
                    for decision in decisions
                )
                checks = {
                    "logical documents": len(documents) == 7 and not missing_sources and not unexpected_sources,
                    "document scope policy": (
                        org_policy is not None
                        and org_policy.facility_id is None
                        and atlanta_policy is not None
                        and facilities.get("ATLANTA") is not None
                        and atlanta_policy.facility_id == facilities["ATLANTA"].id
                        and chicago_policy is not None
                        and facilities.get("CHICAGO") is not None
                        and chicago_policy.facility_id == facilities["CHICAGO"].id
                        and miami_coa is not None
                        and facilities.get("MIAMI") is not None
                        and miami_coa.facility_id == facilities["MIAMI"].id
                        and all(
                            document.facility_id == facilities["MIAMI"].id
                            for document in documents
                            if document.external_reference not in {
                                "NS-QMS-ORG-001", "NS-QMS-ATL-001", "NS-QMS-CHI-001"
                            }
                            and facilities.get("MIAMI") is not None
                        )
                    ),
                    "chunk-set scope matches source document": chunk_scope_matches_document,
                    "available versions": len(versions) == 8 and all(v.status == "AVAILABLE" for v in versions),
                    "specification has superseding revision 2": spec_versions == [1, 2],
                    "completed chunk sets": len(chunk_sets) == 8 and all(s.status == "CHUNKED" for s in chunk_sets),
                    "embedded chunk sets": len(chunk_sets) == 8 and all(
                        s.embedding_status == "EMBEDDED"
                        and s.embedding_dimensions == 768
                        and s.embedding_task_type == "RETRIEVAL_DOCUMENT"
                        for s in chunk_sets
                    ),
                    "chunks": len(chunks) == 8 and all(c.embedding is not None and len(c.embedding) == 768 for c in chunks),
                    "governance decisions reference this corpus": decisions_are_scoped,
                    "RAG permission catalogue is registered and active": active_permission_codes == {
                        DOCUMENTS_RAG_RETRIEVE.code,
                        DOCUMENTS_RAG_APPROVE.code,
                        DOCUMENTS_RAG_REVOKE.code,
                    },
                }
                if args.expect_unapproved:
                    checks["all chunk sets remain unapproved"] = len(decisions) == 0
                for label, passed in checks.items():
                    print(f"{'PASS' if passed else 'FAIL'} {label}")
                print(f"Governance decision events: {len(decisions)}")
                for chunk_set in sorted(
                    chunk_sets,
                    key=lambda item: (str(item.document_id), str(item.id)),
                ):
                    print(
                        "Chunk set: "
                        f"{chunk_set.id} | document={chunk_set.document_id} | "
                        f"version={chunk_set.document_version_id} | "
                        f"facility={chunk_set.facility_id} | "
                        f"embedding={chunk_set.embedding_status}"
                    )
                if not all(checks.values()):
                    return 1
                print(
                    f"Verified {len(documents)} synthetic documents, "
                    f"{len(versions)} versions, and {len(chunks)} embedded chunks "
                    f"in {database} as {user}."
                )
                return 0
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
