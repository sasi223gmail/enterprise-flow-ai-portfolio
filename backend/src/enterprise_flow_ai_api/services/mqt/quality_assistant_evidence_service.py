"""Read-only, database-backed evidence assembly for the MQT Quality Assistant."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.models.documents import (
    Document,
    DocumentChunkSet,
    DocumentExtraction,
    DocumentProductionBatch,
    DocumentRetrievalDecision,
    DocumentVersion,
)
from enterprise_flow_ai_api.models.mqt import (
    ProductionBatchReference,
    ProductReference,
    QualityInspection,
)
from enterprise_flow_ai_api.models.platform.business_object_reference import (
    BusinessObjectReference,
)
from enterprise_flow_ai_api.models.platform.facility import Facility
from enterprise_flow_ai_api.services.mqt.quality_ai_summary_service import (
    _build_evidence,
)
from enterprise_flow_ai_api.services.mqt.quality_inspection_service import (
    QualityInspectionConflictError,
    QualityInspectionNotFoundError,
    get_quality_sample_investigation,
)


@dataclass(frozen=True, slots=True)
class QualityAssistantEvidenceContext:
    """Verified operational evidence and batch-scoped governed COA sources."""

    batch_id: UUID | None
    batch_number: str | None
    facility_id: UUID | None
    evidence: dict[str, Any]
    coa_chunk_set_ids: tuple[UUID, ...]


def _approved_coa_chunk_sets(
    db: Session,
    *,
    organization_id: UUID,
    batch: ProductionBatchReference,
) -> tuple[UUID, ...]:
    """Return only current, approved, embedded COA chunk sets for this batch."""
    latest_decision_sequence = (
        select(func.max(DocumentRetrievalDecision.decision_sequence))
        .where(
            DocumentRetrievalDecision.organization_id
            == DocumentChunkSet.organization_id,
            DocumentRetrievalDecision.chunk_set_id == DocumentChunkSet.id,
        )
        .correlate(DocumentChunkSet)
        .scalar_subquery()
    )
    latest_available_version = (
        select(func.max(DocumentVersion.version_number))
        .where(
            DocumentVersion.organization_id == DocumentChunkSet.organization_id,
            DocumentVersion.document_id == DocumentChunkSet.document_id,
            DocumentVersion.status == "AVAILABLE",
        )
        .correlate(DocumentChunkSet)
        .scalar_subquery()
    )
    statement = (
        select(DocumentChunkSet.id)
        .join(
            DocumentProductionBatch,
            and_(
                DocumentProductionBatch.organization_id
                == DocumentChunkSet.organization_id,
                DocumentProductionBatch.document_id == DocumentChunkSet.document_id,
                or_(
                    DocumentProductionBatch.document_version_id.is_(None),
                    DocumentProductionBatch.document_version_id
                    == DocumentChunkSet.document_version_id,
                ),
            ),
        )
        .join(
            Document,
            and_(
                Document.organization_id == DocumentChunkSet.organization_id,
                Document.id == DocumentChunkSet.document_id,
            ),
        )
        .join(
            DocumentVersion,
            and_(
                DocumentVersion.organization_id == DocumentChunkSet.organization_id,
                DocumentVersion.document_id == DocumentChunkSet.document_id,
                DocumentVersion.id == DocumentChunkSet.document_version_id,
            ),
        )
        .join(
            DocumentExtraction,
            and_(
                DocumentExtraction.organization_id == DocumentChunkSet.organization_id,
                DocumentExtraction.document_id == DocumentChunkSet.document_id,
                DocumentExtraction.document_version_id
                == DocumentChunkSet.document_version_id,
                DocumentExtraction.id == DocumentChunkSet.extraction_id,
            ),
        )
        .join(
            DocumentRetrievalDecision,
            and_(
                DocumentRetrievalDecision.organization_id
                == DocumentChunkSet.organization_id,
                DocumentRetrievalDecision.chunk_set_id == DocumentChunkSet.id,
                DocumentRetrievalDecision.decision_sequence
                == latest_decision_sequence,
                DocumentRetrievalDecision.decision_type == "APPROVED",
            ),
        )
        .where(
            DocumentProductionBatch.organization_id == organization_id,
            DocumentProductionBatch.production_batch_reference_id == batch.id,
            DocumentProductionBatch.purpose == "COA",
            DocumentProductionBatch.status == "ACTIVE",
            Document.document_type.in_(("COA", "CERTIFICATE_OF_ANALYSIS")),
            Document.status == "ACTIVE",
            or_(Document.facility_id.is_(None), Document.facility_id == batch.facility_id),
            DocumentVersion.status == "AVAILABLE",
            DocumentVersion.version_number == latest_available_version,
            DocumentExtraction.status == "SUCCEEDED",
            DocumentChunkSet.scope_code == "MQT_QUALITY",
            DocumentChunkSet.status == "CHUNKED",
            DocumentChunkSet.embedding_status == "EMBEDDED",
            or_(
                DocumentChunkSet.facility_id.is_(None),
                DocumentChunkSet.facility_id == batch.facility_id,
            ),
        )
        .order_by(DocumentChunkSet.id)
    )
    return tuple(db.scalars(statement).all())


def _batch_operational_evidence(
    db: Session,
    *,
    organization_id: UUID,
    batch: ProductionBatchReference,
) -> dict[str, Any]:
    product = db.scalar(
        select(ProductReference).where(
            ProductReference.organization_id == organization_id,
            ProductReference.id == batch.product_reference_id,
        )
    )
    facility = db.scalar(
        select(Facility).where(
            Facility.organization_id == organization_id,
            Facility.id == batch.facility_id,
        )
    )
    if product is None or facility is None:
        raise QualityInspectionNotFoundError("Production batch was not found.")

    inspections = db.scalars(
        select(QualityInspection)
        .where(
            QualityInspection.organization_id == organization_id,
            QualityInspection.production_batch_reference_id == batch.id,
        )
        .order_by(QualityInspection.sample_sequence)
    ).all()

    sample_evidence: list[dict[str, Any]] = []
    for inspection in inspections:
        reference = db.scalar(
            select(BusinessObjectReference).where(
                BusinessObjectReference.organization_id == organization_id,
                BusinessObjectReference.id == inspection.business_object_reference_id,
                BusinessObjectReference.object_type_code == "QUALITY_INSPECTION",
            )
        )
        if reference is None:
            continue
        investigation = get_quality_sample_investigation(
            db,
            organization_id=organization_id,
            sample_number=reference.external_record_id,
        )
        sample_evidence.append(_build_evidence(investigation))

    return {
        "evidence_scope": "BATCH_OPERATIONAL_DATABASE",
        "batch": {
            "batch_number": batch.batch_number,
            "status": batch.status,
            "production_started_at": batch.production_started_at,
            "production_completed_at": batch.production_completed_at,
            "product_code": product.product_code,
            "product_name": product.product_name,
            "product_type_code": product.product_type_code,
            "facility_code": facility.code,
            "facility_name": facility.name,
            "formula_version_code": batch.formula_version_code,
            "formula_snapshot": batch.formula_snapshot,
            "packaging_configuration_code": batch.packaging_configuration_code,
            "packaging_configuration_snapshot": batch.packaging_configuration_snapshot,
            "produced_quantity": batch.produced_quantity,
            "unit_of_measure_code": batch.unit_of_measure_code,
            "source_snapshot": batch.source_snapshot,
        },
        "sample_count": len(sample_evidence),
        "samples": sample_evidence,
        "status_interpretation": (
            "Production batch status, sample inspection PASS/FAIL, quality hold "
            "status, disposition approval, and final quality release are distinct "
            "business states. Do not infer one from another."
        ),
    }


def extract_quality_context_identifiers(question: str) -> tuple[str | None, str | None]:
    """Extract unambiguous sample and batch identifiers from a natural-language question."""
    sample_numbers = {
        value.upper()
        for value in re.findall(
            r"\bSMP-BAT-\d{4}-\d{6}-\d{3}\b",
            question,
            re.IGNORECASE,
        )
    }
    batch_numbers = {
        value.upper()
        for value in re.findall(
            r"(?<!SMP-)\bBAT-\d{4}-\d{6}\b",
            question,
            re.IGNORECASE,
        )
    }
    if len(sample_numbers) > 1 or len(batch_numbers) > 1:
        raise ValueError("Ask about one sample and one batch at a time.")
    sample_number = next(iter(sample_numbers), None)
    batch_number = next(iter(batch_numbers), None)
    sample_number = sample_number.upper() if sample_number else None
    batch_number = batch_number.upper() if batch_number else None
    return sample_number, batch_number

def build_quality_assistant_evidence_context(
    db: Session,
    *,
    organization_id: UUID,
    sample_number: str | None = None,
    batch_number: str | None = None,
) -> QualityAssistantEvidenceContext:
    """Build operational evidence from MQT tables; never synthesize records."""
    if not sample_number and not batch_number:
        raise ValueError("Supply a sample number or batch number.")

    if sample_number:
        investigation = get_quality_sample_investigation(
            db,
            organization_id=organization_id,
            sample_number=sample_number,
        )
        batch = investigation.batch
        if batch_number and batch.batch_number != batch_number:
            raise QualityInspectionConflictError(
                "The supplied sample does not belong to the supplied batch."
            )
        if batch_number:
            evidence = _batch_operational_evidence(
                db,
                organization_id=organization_id,
                batch=batch,
            )
            evidence["focused_sample_number"] = sample_number
        else:
            evidence = _build_evidence(investigation)
            evidence["evidence_scope"] = "SAMPLE_OPERATIONAL_DATABASE"
            evidence["status_interpretation"] = (
                "Production batch status, sample inspection PASS/FAIL, quality hold "
                "status, disposition approval, and final quality release are distinct "
                "business states. Do not infer one from another."
            )
    else:
        batch = db.scalar(
            select(ProductionBatchReference).where(
                ProductionBatchReference.organization_id == organization_id,
                ProductionBatchReference.batch_number == batch_number,
            )
        )
        if batch is None:
            raise QualityInspectionNotFoundError("Production batch was not found.")
        evidence = _batch_operational_evidence(
            db,
            organization_id=organization_id,
            batch=batch,
        )

    coa_chunk_set_ids = _approved_coa_chunk_sets(
        db,
        organization_id=organization_id,
        batch=batch,
    )
    evidence["coa_evidence"] = {
        "eligible_approved_embedded_chunk_set_count": len(coa_chunk_set_ids),
        "availability": (
            "APPROVED_COA_SOURCE_AVAILABLE"
            if coa_chunk_set_ids
            else "NO_APPROVED_COA_SOURCE_AVAILABLE"
        ),
        "note": (
            "Only COA versions linked to this batch and currently approved, "
            "successfully extracted, embedded, and facility-authorized are "
            "eligible for document retrieval."
        ),
    }
    return QualityAssistantEvidenceContext(
        batch_id=batch.id,
        batch_number=batch.batch_number,
        facility_id=batch.facility_id,
        evidence=evidence,
        coa_chunk_set_ids=coa_chunk_set_ids,
    )
