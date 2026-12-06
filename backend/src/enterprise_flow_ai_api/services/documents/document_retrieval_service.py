"""Authorization-aware retrieval of approved MQT quality-document chunks."""

from __future__ import annotations

import math
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.core.permission_catalog import DOCUMENTS_RAG_RETRIEVE
from enterprise_flow_ai_api.models.documents.document import Document
from enterprise_flow_ai_api.models.documents.document_associations import (
    DocumentProductionBatch,
)
from enterprise_flow_ai_api.models.documents.document_extraction import (
    DocumentExtraction,
)
from enterprise_flow_ai_api.models.documents.document_rag import (
    DocumentChunk,
    DocumentChunkSet,
    DocumentRetrievalDecision,
)
from enterprise_flow_ai_api.models.documents.document_version import DocumentVersion
from enterprise_flow_ai_api.models.mqt import ProductionBatchReference
from enterprise_flow_ai_api.models.mqt.customer_quality_specification import (
    CustomerQualitySpecification,
)
from enterprise_flow_ai_api.services.documents.document_retrieval_governance_service import (
    _require_authorized_human,
)

EMBEDDING_DIMENSIONS = 768
DEFAULT_RETRIEVAL_LIMIT = 8
MAX_RETRIEVAL_LIMIT = 50


class DocumentRetrievalError(ValueError):
    """Base error for approved-document retrieval."""


class DocumentRetrievalInputError(DocumentRetrievalError):
    """The query vector or retrieval limit is invalid."""


@dataclass(frozen=True, slots=True)
class RetrievedDocumentChunk:
    """A retrieved chunk with its immutable source and provenance metadata."""

    chunk: DocumentChunk
    cosine_distance: float
    document_id: UUID
    document_title: str
    document_version_number: int
    chunk_set_id: UUID
    facility_id: UUID | None


def _validate_query(
    query_embedding: list[float] | tuple[float, ...],
    limit: int,
) -> list[float]:
    if len(query_embedding) != EMBEDDING_DIMENSIONS:
        raise DocumentRetrievalInputError(
            f"Query embedding must contain exactly {EMBEDDING_DIMENSIONS} dimensions."
        )

    vector = [float(value) for value in query_embedding]
    if not all(math.isfinite(value) for value in vector):
        raise DocumentRetrievalInputError(
            "Query embedding values must all be finite numbers."
        )

    if not 1 <= limit <= MAX_RETRIEVAL_LIMIT:
        raise DocumentRetrievalInputError(
            f"Retrieval limit must be between 1 and {MAX_RETRIEVAL_LIMIT}."
        )

    return vector


def _validate_additional_coa_chunk_sets(
    db: Session,
    *,
    organization_id: UUID,
    facility_id: UUID | None,
    batch_id: UUID,
    chunk_set_ids: tuple[UUID, ...],
) -> None:
    """Fail closed unless every exception source is an approved COA for this batch."""
    batch_facility_id = db.scalar(
        select(ProductionBatchReference.facility_id).where(
            ProductionBatchReference.organization_id == organization_id,
            ProductionBatchReference.id == batch_id,
        )
    )
    if batch_facility_id is None:
        raise DocumentRetrievalInputError(
            "The authorized production batch is unavailable."
        )
    if facility_id is not None and facility_id != batch_facility_id:
        raise DocumentRetrievalInputError(
            "The authorized production batch is outside the retrieval facility scope."
        )

    latest_sequence = (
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
    has_embedded_chunk = (
        select(DocumentChunk.id)
        .where(
            DocumentChunk.organization_id == DocumentChunkSet.organization_id,
            DocumentChunk.chunk_set_id == DocumentChunkSet.id,
            DocumentChunk.embedding.is_not(None),
        )
        .exists()
    )
    eligible_ids = set(
        db.scalars(
            select(DocumentChunkSet.id)
            .join(
                DocumentProductionBatch,
                and_(
                    DocumentProductionBatch.organization_id
                    == DocumentChunkSet.organization_id,
                    DocumentProductionBatch.document_id
                    == DocumentChunkSet.document_id,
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
                    DocumentVersion.organization_id
                    == DocumentChunkSet.organization_id,
                    DocumentVersion.document_id == DocumentChunkSet.document_id,
                    DocumentVersion.id == DocumentChunkSet.document_version_id,
                ),
            )
            .join(
                DocumentExtraction,
                and_(
                    DocumentExtraction.organization_id
                    == DocumentChunkSet.organization_id,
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
                    DocumentRetrievalDecision.decision_sequence == latest_sequence,
                    DocumentRetrievalDecision.decision_type == "APPROVED",
                ),
            )
            .where(
                DocumentChunkSet.organization_id == organization_id,
                DocumentChunkSet.id.in_(chunk_set_ids),
                DocumentProductionBatch.organization_id == organization_id,
                DocumentProductionBatch.production_batch_reference_id == batch_id,
                DocumentProductionBatch.purpose == "COA",
                DocumentProductionBatch.status == "ACTIVE",
                Document.document_type.in_(("COA", "CERTIFICATE_OF_ANALYSIS")),
                Document.status == "ACTIVE",
                or_(
                    Document.facility_id.is_(None),
                    Document.facility_id == batch_facility_id,
                ),
                DocumentVersion.status == "AVAILABLE",
                DocumentVersion.version_number == latest_available_version,
                DocumentExtraction.status == "SUCCEEDED",
                DocumentChunkSet.scope_code == "MQT_QUALITY",
                DocumentChunkSet.status == "CHUNKED",
                DocumentChunkSet.embedding_status == "EMBEDDED",
                or_(
                    DocumentChunkSet.facility_id.is_(None),
                    DocumentChunkSet.facility_id == batch_facility_id,
                ),
                has_embedded_chunk,
            )
        ).all()
    )
    if eligible_ids != set(chunk_set_ids):
        raise DocumentRetrievalInputError(
            "Every additional retrieval source must be a current, approved, "
            "embedded COA linked to the authorized production batch."
        )


def retrieve_approved_document_chunks(
    db: Session,
    *,
    organization_id: UUID,
    membership_id: UUID,
    facility_id: UUID | None,
    query_embedding: list[float] | tuple[float, ...],
    limit: int = DEFAULT_RETRIEVAL_LIMIT,
    customer_chunk_set_id: UUID | None = None,
    additional_chunk_set_ids: tuple[UUID, ...] = (),
    authorized_batch_id: UUID | None = None,
) -> list[RetrievedDocumentChunk]:
    """Return nearest chunks whose exact source version is currently approved.

    Retrieval is restricted to active documents, available versions, successful
    extractions, completed MQT chunk sets, persisted embeddings, and the latest
    approval decision. The caller owns the transaction; this function never commits.
    """
    vector = _validate_query(query_embedding, limit)

    if additional_chunk_set_ids:
        if authorized_batch_id is None:
            raise DocumentRetrievalInputError(
                "An authorized production batch is required for additional COA sources."
            )
        _validate_additional_coa_chunk_sets(
            db,
            organization_id=organization_id,
            facility_id=facility_id,
            batch_id=authorized_batch_id,
            chunk_set_ids=additional_chunk_set_ids,
        )

    _require_authorized_human(
        db,
        organization_id=organization_id,
        membership_id=membership_id,
        permission_code=DOCUMENTS_RAG_RETRIEVE.code,
        facility_id=facility_id,
    )

    latest_sequence = (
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

    distance = DocumentChunk.embedding.cosine_distance(vector)

    statement = (
        select(
            DocumentChunk,
            distance.label("cosine_distance"),
            Document.title,
            DocumentVersion.version_number,
            DocumentChunkSet.document_id,
            DocumentChunkSet.id,
            DocumentChunkSet.facility_id,
        )
        .join(
            DocumentChunkSet,
            and_(
                DocumentChunkSet.organization_id == DocumentChunk.organization_id,
                DocumentChunkSet.id == DocumentChunk.chunk_set_id,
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
                DocumentRetrievalDecision.decision_sequence == latest_sequence,
                DocumentRetrievalDecision.decision_type == "APPROVED",
            ),
        )
        .where(
            DocumentChunk.organization_id == organization_id,
            DocumentChunk.embedding.is_not(None),
            DocumentChunkSet.scope_code == "MQT_QUALITY",
            DocumentChunkSet.status == "CHUNKED",
            DocumentChunkSet.embedding_status == "EMBEDDED",
            Document.status == "ACTIVE",
            DocumentVersion.status == "AVAILABLE",
            DocumentVersion.version_number == latest_available_version,
            DocumentExtraction.status == "SUCCEEDED",
        )
        .order_by(distance.asc(), DocumentChunk.id.asc())
        .limit(limit)
    )

    # Customer-specific chunk sets are never visible to an unscoped query.
    # A customer-scoped query may see only its selected set plus internal sources.
    customer_spec_chunk_set = select(CustomerQualitySpecification.id).where(
        CustomerQualitySpecification.organization_id == organization_id,
        CustomerQualitySpecification.source_chunk_set_id == DocumentChunkSet.id,
        CustomerQualitySpecification.customer_id.is_not(None),
    ).exists()
    explicitly_scoped_chunk_sets = set(additional_chunk_set_ids)
    if customer_chunk_set_id is not None:
        explicitly_scoped_chunk_sets.add(customer_chunk_set_id)

    if explicitly_scoped_chunk_sets:
        statement = statement.where(or_(
            DocumentChunkSet.id.in_(explicitly_scoped_chunk_sets),
            ~customer_spec_chunk_set,
        ))
    else:
        statement = statement.where(~customer_spec_chunk_set)

    if customer_chunk_set_id is not None:
        statement = statement.order_by(None).order_by(
            (DocumentChunkSet.id == customer_chunk_set_id).desc(),
            distance.asc(),
            DocumentChunk.id.asc(),
        ).limit(MAX_RETRIEVAL_LIMIT)

    if facility_id is not None:
        statement = statement.where(
            or_(
                DocumentChunkSet.facility_id.is_(None),
                DocumentChunkSet.facility_id == facility_id,
            )
        )

    rows = db.execute(statement).all()
    return [
        RetrievedDocumentChunk(
            chunk=row[0],
            cosine_distance=float(row[1]),
            document_title=row[2],
            document_version_number=row[3],
            document_id=row[4],
            chunk_set_id=row[5],
            facility_id=row[6],
        )
        for row in rows
    ]
