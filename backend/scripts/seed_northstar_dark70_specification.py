"""Seed and register an explicitly synthetic NS-DARK-70 quality specification.

Two-phase governance:
  1. --seed-source --apply creates an embedded source document/chunk set only.
  2. A human document governor approves that exact chunk set in the application.
  3. --register --apply registers the approved specification and four normalized
     requirements. It refuses to register until the exact source is approved.

Dry runs do not connect to the database. Writes are restricted to the configured
application test database (database_testdb_name) and require an explicit environment
opt-in. Standard application database credentials are used. No approvals, role
grants, deletes, or migrations occur.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import sys
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import URL, create_engine, select, text
from sqlalchemy.orm import Session

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT / "src"))

from enterprise_flow_ai_api.ai.embedding_factory import create_embedding_gateway
from enterprise_flow_ai_api.ai.models import EmbeddingRequest, EmbeddingTaskType
from enterprise_flow_ai_api.core.config import get_settings
from enterprise_flow_ai_api.db.tenant_context import set_organization_context
from enterprise_flow_ai_api.models.documents.document import Document
from enterprise_flow_ai_api.models.documents.document_extraction import (
    DocumentExtraction,
)
from enterprise_flow_ai_api.models.documents.document_rag import (
    DocumentChunk,
    DocumentChunkSet,
    DocumentRetrievalDecision,
)
from enterprise_flow_ai_api.models.documents.document_version import DocumentVersion
from enterprise_flow_ai_api.models.identity.organization_membership import (
    OrganizationMembership,
)
from enterprise_flow_ai_api.models.mqt.customer_quality_specification import (
    CustomerQualitySpecification,
    CustomerQualitySpecificationRequirement,
)
from enterprise_flow_ai_api.models.mqt.mqt_references import ProductReference
from enterprise_flow_ai_api.models.platform.facility import Facility
from enterprise_flow_ai_api.models.platform.organization import Organization

ORG_CODE = "NORTHSTAR"
FACILITY_CODE = "MIAMI"
DATASET = "NORTHSTAR_DARK70_SPEC_SYNTHETIC"
SOURCE_KEY = "NS-DARK-70-SPEC-001"
SPEC_NUMBER = SOURCE_KEY
REVISION = "1"
EFFECTIVE_FROM = date(2025, 11, 1)
DISCLAIMER = (
    "Fabricated Northstar AI portfolio demonstration data. These limits are "
    "synthetic examples only and are not approved customer, regulatory, or "
    "production manufacturing specifications."
)
NAMESPACE = uuid5(NAMESPACE_URL, f"enterprise-flow-ai:{DATASET}:v1")
TITLE = "Northstar Dark Chocolate 70% — Synthetic Quality Specification"
SECTION = "4.2 Finished-product acceptance criteria"
PAGE = 4
TEXT = (
    f"{TITLE}. Document {SPEC_NUMBER}, revision {REVISION}, effective "
    f"{EFFECTIVE_FROM.isoformat()}. PRODUCT CODE: NS-DARK-70. "
    "This is an explicitly synthetic internal Northstar demonstration "
    "specification and is not a customer-specific, regulatory, or production "
    "manufacturing specification. Finished-product acceptance criteria: "
    "Moisture (MOISTURE_PCT) must be between 0.0 and 2.5 PCT inclusive; "
    "Particle Size (PARTICLE_SIZE) must be between 15 and 35 UM inclusive; "
    "Viscosity (VISCOSITY) must be between 1200 and 1800 CP inclusive; "
    "Color Value (COLOR_VALUE) must be between 40 and 60 PT inclusive. "
    "Results outside these synthetic ranges require a documented quality "
    "nonconformance and human review. Use only for the Northstar AI portfolio "
    "synthetic test dataset. "
    + DISCLAIMER
)
REQUIREMENTS = (
    ("MOISTURE_PCT", "Moisture", "0.0", "2.5", "PCT", "LAB-MOISTURE_PCT"),
    ("PARTICLE_SIZE", "Particle Size", "15", "35", "UM", "LAB-PARTICLE_SIZE"),
    ("VISCOSITY", "Viscosity", "1200", "1800", "CP", "LAB-VISCOSITY"),
    ("COLOR_VALUE", "Color Value", "40", "60", "PT", "LAB-COLOR_VALUE"),
)


def stable_id(label: str):
    return uuid5(NAMESPACE, label)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def database_target():
    settings = get_settings()
    password = settings.database_password.get_secret_value()
    if not password:
        raise RuntimeError("EF_APP_PASSWORD is required.")
    expected_database = settings.database_testdb_name.strip()
    if not expected_database:
        raise RuntimeError("DATABASE_TESTDB_NAME must be configured.")
    if expected_database == settings.database_name:
        raise RuntimeError(
            "Refusing to use the development database: DATABASE_TESTDB_NAME "
            "must differ from DATABASE_NAME."
        )
    url = URL.create(
        "postgresql+psycopg",
        username=settings.database_user,
        password=password,
        host=settings.database_host,
        port=settings.database_port,
        database=expected_database,
    )
    engine = create_engine(url, pool_pre_ping=True)
    try:
        with engine.connect() as connection:
            actual_db = connection.execute(text("SELECT current_database()")).scalar_one()
            actual_user = connection.execute(text("SELECT current_user")).scalar_one()
            read_only = connection.execute(text("SHOW transaction_read_only")).scalar_one()
    finally:
        engine.dispose()
    if actual_db != expected_database:
        raise RuntimeError(
            f"Refusing database {actual_db!r}; expected test database {expected_database!r}."
        )
    if actual_user != settings.database_user:
        raise RuntimeError("Refusing unexpected database user.")
    if read_only != "off":
        raise RuntimeError("Configured test database is read-only.")
    return url, actual_db, actual_user

async def embed_source() -> tuple[tuple[float, ...], str, str]:
    gateway = create_embedding_gateway()
    result = await gateway.embed(
        EmbeddingRequest(
            text=TEXT,
            task_type=EmbeddingTaskType.RETRIEVAL_DOCUMENT,
        )
    )
    if result.dimensions != 768 or len(result.values) != 768:
        raise RuntimeError("Expected a 768-dimensional Gemini document embedding.")
    return result.values, result.provider, result.model


def get_context(db: Session):
    organization = db.scalar(select(Organization).where(Organization.code == ORG_CODE))
    if organization is None:
        raise RuntimeError("NORTHSTAR organization not found.")
    product = db.scalar(select(ProductReference).where(
        ProductReference.organization_id == organization.id,
        ProductReference.product_code == "NS-DARK-70",
        ProductReference.status == "ACTIVE",
    ))
    if product is None:
        raise RuntimeError("Active product NS-DARK-70 not found.")
    facility = db.scalar(select(Facility).where(
        Facility.organization_id == organization.id,
        Facility.code == FACILITY_CODE,
        Facility.status == "ACTIVE",
    ))
    if facility is None:
        raise RuntimeError("Active MIAMI facility not found.")
    membership = db.scalar(select(OrganizationMembership).where(
        OrganizationMembership.organization_id == organization.id,
        OrganizationMembership.status == "ACTIVE",
        OrganizationMembership.user_id.is_not(None),
        OrganizationMembership.service_principal_id.is_(None),
    ).order_by(OrganizationMembership.created_at.asc()))
    if membership is None:
        raise RuntimeError("An active human NORTHSTAR membership is required.")
    return organization, product, facility, membership


def seed_source(db: Session, organization, facility, membership) -> None:
    document_id = stable_id(f"document:{SOURCE_KEY}")
    version_id = stable_id(f"version:{SOURCE_KEY}:1")
    extraction_id = stable_id(f"extraction:{SOURCE_KEY}:1")
    chunk_set_id = stable_id(f"chunk-set:{SOURCE_KEY}:1")
    chunk_id = stable_id(f"chunk:{SOURCE_KEY}:1")

    document = db.get(Document, document_id)
    version = db.get(DocumentVersion, version_id)
    chunk_set = db.get(DocumentChunkSet, chunk_set_id)
    extraction = db.get(DocumentExtraction, extraction_id)
    chunk = db.get(DocumentChunk, chunk_id)
    if version is not None:
        if not all((document, chunk_set, extraction, chunk)):
            raise RuntimeError("Partial synthetic source exists; refusing automatic repair.")
        if (
            document.organization_id != organization.id
            or document.facility_id != facility.id
            or document.source_system != DATASET
            or document.external_reference != SOURCE_KEY
            or document.title != TITLE
            or version.document_id != document.id
            or version.version_number != 1
            or version.sha256 != digest(TEXT)
            or chunk_set.document_version_id != version.id
            or chunk_set.extraction_id != extraction.id
            or chunk_set.status != "CHUNKED"
            or chunk_set.embedding_status != "EMBEDDED"
            or extraction.document_version_id != version.id
            or chunk.chunk_set_id != chunk_set.id
            or chunk.content_sha256 != digest(TEXT)
        ):
            raise RuntimeError("Existing synthetic source has unexpected content, ownership, or lineage.")
        print(f"UNCHANGED source document {SOURCE_KEY} v1; chunk set {chunk_set.id}")
        print("Existing source integrity verified; approval state is not changed.")
        return
    if document is not None:
        raise RuntimeError("Logical source document exists without the expected version; refusing overwrite.")

    vector, provider, model = asyncio.run(embed_source())
    now = datetime.now(UTC)
    fingerprint = digest(json.dumps({"key": SOURCE_KEY, "text": TEXT}, sort_keys=True))

    document = Document(
        id=document_id,
        organization_id=organization.id,
        facility_id=facility.id,
        document_type="QUALITY_SPECIFICATION",
        title=TITLE,
        description=DISCLAIMER,
        source_system=DATASET,
        external_reference=SOURCE_KEY,
        status="ACTIVE",
        created_by_membership_id=membership.id,
    )
    db.add(document)
    db.flush()

    version = DocumentVersion(
        id=version_id,
        organization_id=organization.id,
        document_id=document.id,
        version_number=1,
        storage_provider="synthetic",
        storage_key=f"{DATASET}/{SOURCE_KEY}/v1.txt",
        original_filename=f"{SOURCE_KEY}-v1.txt",
        media_type="text/plain",
        size_bytes=len(TEXT.encode("utf-8")),
        sha256=digest(TEXT),
        status="AVAILABLE",
        uploaded_by_membership_id=membership.id,
        status_changed_at=now,
    )
    db.add(version)
    db.flush()

    extraction = DocumentExtraction(
        id=extraction_id,
        organization_id=organization.id,
        document_id=document.id,
        document_version_id=version.id,
        extraction_profile="SYNTHETIC_TEXT_V1",
        attempt_number=1,
        idempotency_key=f"{DATASET}:{SOURCE_KEY}:extract:v1",
        request_fingerprint=fingerprint,
        status="SUCCEEDED",
        claim_generation=0,
        requested_by_membership_id=membership.id,
        provider="synthetic",
        model_name="inline-synthetic-text",
        result_data={"text": TEXT, "synthetic": True},
        validation_data={"accepted": True, "synthetic": True},
        extracted_text_storage_key=f"{DATASET}/{SOURCE_KEY}/v1.txt",
        started_at=now,
        completed_at=now,
        status_changed_at=now,
    )
    db.add(extraction)
    db.flush()

    chunk_set = DocumentChunkSet(
        id=chunk_set_id,
        organization_id=organization.id,
        document_id=document.id,
        facility_id=facility.id,
        document_version_id=version.id,
        extraction_id=extraction.id,
        scope_code="MQT_QUALITY",
        status="CHUNKED",
        chunking_strategy="SYNTHETIC_SECTION_CHUNKER",
        chunking_version="1.0",
        embedding_provider=provider,
        embedding_model=model,
        embedding_dimensions=768,
        embedding_task_type="RETRIEVAL_DOCUMENT",
        embedding_status="EMBEDDED",
        embedding_started_at=now,
        embedding_completed_at=now,
        embedding_attempt_count=1,
        chunk_count=1,
        idempotency_key=f"{DATASET}:{SOURCE_KEY}:chunks:v1",
        request_fingerprint=fingerprint,
        processing_metadata={"synthetic": True, "source_key": SOURCE_KEY},
        completed_at=now,
    )
    db.add(chunk_set)
    db.flush()

    db.add(DocumentChunk(
        id=chunk_id,
        organization_id=organization.id,
        chunk_set_id=chunk_set.id,
        chunk_ordinal=0,
        content=TEXT,
        content_sha256=digest(TEXT),
        page_start=PAGE,
        page_end=PAGE,
        section_path=SECTION,
        source_metadata={
            "synthetic": True,
            "dataset": DATASET,
            "source_key": SOURCE_KEY,
            "original_filename": f"{SOURCE_KEY}-v1.txt",
        },
        embedding=list(vector),
    ))
    db.flush()
    print(f"CREATED source document {SOURCE_KEY} v1")
    print(f"Created embedded chunk set {chunk_set.id}")
    print("Chunk set remains unapproved; a human document governor must approve it.")


def approved_chunk_set(db: Session, organization):
    document = db.scalar(select(Document).where(
        Document.organization_id == organization.id,
        Document.source_system == DATASET,
        Document.external_reference == SOURCE_KEY,
        Document.status == "ACTIVE",
    ))
    if document is None:
        raise RuntimeError("Synthetic source document is missing; run --seed-source first.")
    version = db.scalar(select(DocumentVersion).where(
        DocumentVersion.organization_id == organization.id,
        DocumentVersion.document_id == document.id,
        DocumentVersion.version_number == 1,
        DocumentVersion.status == "AVAILABLE",
    ))
    if version is None:
        raise RuntimeError("Available source version 1 is missing.")
    chunk_sets = db.scalars(select(DocumentChunkSet).where(
        DocumentChunkSet.organization_id == organization.id,
        DocumentChunkSet.document_id == document.id,
        DocumentChunkSet.document_version_id == version.id,
        DocumentChunkSet.scope_code == "MQT_QUALITY",
        DocumentChunkSet.status == "CHUNKED",
        DocumentChunkSet.embedding_status == "EMBEDDED",
    )).all()
    approved = []
    for candidate in chunk_sets:
        decision = db.scalar(select(DocumentRetrievalDecision).where(
            DocumentRetrievalDecision.organization_id == organization.id,
            DocumentRetrievalDecision.chunk_set_id == candidate.id,
        ).order_by(DocumentRetrievalDecision.decision_sequence.desc()).limit(1))
        if decision is not None and decision.decision_type == "APPROVED":
            approved.append(candidate)
    if len(approved) != 1:
        raise RuntimeError(
            "The exact NS-DARK-70 v1 chunk set must be approved by a human document "
            f"governor before registration; currently found {len(approved)} approved sets."
        )
    return document, version, approved[0]


def register_specification(db: Session, organization, product) -> None:
    document, version, chunk_set = approved_chunk_set(db, organization)
    existing = db.scalar(select(CustomerQualitySpecification).where(
        CustomerQualitySpecification.organization_id == organization.id,
        CustomerQualitySpecification.specification_number == SPEC_NUMBER,
        CustomerQualitySpecification.revision == REVISION,
    ))
    if existing is not None:
        if (
            existing.customer_id is not None
            or not existing.is_northstar_default
            or existing.product_reference_id != product.id
            or existing.source_document_id != document.id
            or existing.source_chunk_set_id != chunk_set.id
            or existing.status != "APPROVED"
        ):
            raise RuntimeError("Specification number/revision already exists with different data.")
        actual = db.scalars(select(CustomerQualitySpecificationRequirement).where(
            CustomerQualitySpecificationRequirement.organization_id == organization.id,
            CustomerQualitySpecificationRequirement.specification_id == existing.id,
        )).all()
        actual_by_code = {row.requirement_code: row for row in actual}
        expected_by_code = {row[0]: row for row in REQUIREMENTS}
        if set(actual_by_code) != set(expected_by_code):
            raise RuntimeError("Existing specification requirement codes differ; refusing mutation.")
        for code, (_, _, minimum, maximum, unit, method) in expected_by_code.items():
            row = actual_by_code[code]
            if (
                row.minimum_value != Decimal(minimum)
                or row.maximum_value != Decimal(maximum)
                or row.unit_of_measure_code != unit
                or row.test_method_code != method
                or not (row.source_snapshot or {}).get("synthetic")
            ):
                raise RuntimeError(f"Existing requirement {code} differs from this synthetic seed.")
        print(f"UNCHANGED {SPEC_NUMBER} revision {REVISION}; {len(actual)} verified requirements")
        return

    spec = CustomerQualitySpecification(
        id=stable_id(f"specification:{SPEC_NUMBER}:{REVISION}"),
        organization_id=organization.id,
        customer_id=None,
        is_northstar_default=True,
        product_reference_id=product.id,
        scope_code="PRODUCT",
        specification_number=SPEC_NUMBER,
        title=TITLE,
        revision=REVISION,
        status="APPROVED",
        effective_from=EFFECTIVE_FROM,
        effective_to=None,
        source_document_id=document.id,
        source_chunk_set_id=chunk_set.id,
        source_document_version=version.version_number,
        source_page_start=PAGE,
        source_page_end=PAGE,
        source_section_path=SECTION,
        synthetic_disclaimer=DISCLAIMER,
    )
    db.add(spec)
    db.flush()

    for code, name, minimum, maximum, unit, method in REQUIREMENTS:
        db.add(CustomerQualitySpecificationRequirement(
            id=stable_id(f"requirement:{SPEC_NUMBER}:{REVISION}:{code}"),
            organization_id=organization.id,
            specification_id=spec.id,
            requirement_code=code,
            requirement_name=name,
            minimum_value=Decimal(minimum),
            maximum_value=Decimal(maximum),
            unit_of_measure_code=unit,
            test_method_code=method,
            source_page=PAGE,
            source_section=SECTION,
            source_snapshot={
                "synthetic": True,
                "dataset": DATASET,
                "measurement_code": code,
                "acceptance_type": "NUMERIC_RANGE",
                "inclusive": True,
                "minimum": minimum,
                "maximum": maximum,
                "unit_of_measure_code": unit,
                "disclaimer": DISCLAIMER,
            },
        ))
    db.flush()
    print(f"REGISTERED {SPEC_NUMBER} revision {REVISION} for NS-DARK-70")
    print(f"Source: approved {SOURCE_KEY} v{version.version_number}, chunk set {chunk_set.id}")
    print(f"Structured requirements inserted: {len(REQUIREMENTS)}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--seed-source", action="store_true")
    action.add_argument("--register", action="store_true")
    parser.add_argument("--apply", action="store_true", help="Commit to the configured application test database.")
    args = parser.parse_args()

    settings = get_settings()
    if not settings.database_testdb_name.strip():
        raise RuntimeError("DATABASE_TESTDB_NAME must be configured.")
    if settings.database_testdb_name == settings.database_name:
        raise RuntimeError("DATABASE_TESTDB_NAME must differ from DATABASE_NAME.")
    print(f"Target: configured application test database ({settings.database_testdb_name})")
    print(f"Product: NS-DARK-70; specification: {SPEC_NUMBER} revision {REVISION}")
    print("Synthetic requirements: " + ", ".join(item[0] for item in REQUIREMENTS))
    if not args.apply:
        print("DRY RUN — no database connection, embedding call, or mutation performed.")
        print("For writes, set EF_ALLOW_NORTHSTAR_SYNTHETIC_SPEC_MUTATIONS=1 and pass --apply.")
        return 0
    if os.getenv("EF_ALLOW_NORTHSTAR_SYNTHETIC_SPEC_MUTATIONS") != "1":
        raise RuntimeError("Explicit opt-in required: EF_ALLOW_NORTHSTAR_SYNTHETIC_SPEC_MUTATIONS=1.")

    url, database, user = database_target()
    engine = create_engine(url, pool_pre_ping=True)
    try:
        with Session(engine, autoflush=False, expire_on_commit=False) as db:
            organization, product, facility, membership = get_context(db)
            set_organization_context(db, organization.id)
            if args.seed_source:
                seed_source(db, organization, facility, membership)
            else:
                register_specification(db, organization, product)
            db.commit()
            print(f"COMMITTED to {database} as {user}.")
    except Exception:
        engine.dispose()
        raise
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
