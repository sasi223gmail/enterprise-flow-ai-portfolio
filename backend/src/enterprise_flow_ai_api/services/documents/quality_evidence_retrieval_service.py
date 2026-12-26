"""Approved, tenant/facility-scoped retrieval for MQT quality evidence."""

from __future__ import annotations

import math
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.ai.embedding_factory import create_embedding_gateway
from enterprise_flow_ai_api.ai.embedding_gateway import EmbeddingGateway
from enterprise_flow_ai_api.ai.models import (
    EmbeddingRequest,
    EmbeddingTaskType,
)
from enterprise_flow_ai_api.models.documents.document import Document
from enterprise_flow_ai_api.models.documents.document_extraction import (
    DocumentExtraction,
)
from enterprise_flow_ai_api.models.documents.document_rag import (
    DocumentChunk,
    DocumentChunkSet,
    DocumentRetrievalDecision,
)
from enterprise_flow_ai_api.models.documents.document_version import (
    DocumentVersion,
)


class QualityEvidenceRetrievalError(ValueError):
    """Base error for approved quality-evidence retrieval."""


class QualityEvidenceEmbeddingError(QualityEvidenceRetrievalError):
    """The query embedding is invalid or unavailable."""


@dataclass(frozen=True, slots=True)
class RetrievedQualityEvidence:
    """A retrieved chunk with exact document-version provenance."""

    source_id: str
    document_id: UUID
    document_version_id: UUID
    chunk_set_id: UUID
    chunk_id: UUID
    document_title: str
    version_number: int
    chunk_ordinal: int
    page_start: int | None
    page_end: int | None
    section_path: str | None
    content: str
    distance: float


async def search_approved_quality_evidence(
    db: Session,
    *,
    organization_id: UUID,
    facility_id: UUID,
    query: str,
    limit: int = 5,
    embedding_gateway: EmbeddingGateway | None = None,
) -> tuple[RetrievedQualityEvidence, ...]:
    """Search only currently approved, embedded MQT chunks in the caller scope.

    The caller must first authorize the sample and derive facility_id from its
    persisted batch record. The model/user cannot supply authorization scope.
    """
    normalized_query = query.strip()
    if not normalized_query or len(normalized_query) > 1200:
        raise QualityEvidenceRetrievalError(
            "The quality evidence query must contain 1–1200 characters."
        )
    if limit < 1 or limit > 8:
        raise QualityEvidenceRetrievalError(
            "The quality evidence result limit must be between 1 and 8."
        )

    gateway = embedding_gateway or create_embedding_gateway()
    embedding = await gateway.embed(
        EmbeddingRequest(
            text=normalized_query,
            task_type=EmbeddingTaskType.RETRIEVAL_QUERY,
        )
    )
    if (
        embedding.dimensions != 768
        or len(embedding.values) != 768
        or not all(math.isfinite(value) for value in embedding.values)
        or not embedding.provider.strip()
        or not embedding.model.strip()
    ):
        raise QualityEvidenceEmbeddingError(
            "The query embedding must contain exactly 768 dimensions."
        )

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
    distance = DocumentChunk.embedding.cosine_distance(
        list(embedding.values)
    ).label("distance")

    statement = (
        select(
            DocumentChunk,
            DocumentChunkSet,
            Document,
            DocumentVersion,
            distance,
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
                DocumentRetrievalDecision.decision_sequence
                == latest_decision_sequence,
                DocumentRetrievalDecision.decision_type == "APPROVED",
            ),
        )
        .where(
            DocumentChunk.organization_id == organization_id,
            DocumentChunk.embedding.is_not(None),
            DocumentChunkSet.scope_code == "MQT_QUALITY",
            DocumentChunkSet.status == "CHUNKED",
            DocumentChunkSet.embedding_status == "EMBEDDED",
            DocumentChunkSet.embedding_dimensions == 768,
            DocumentChunkSet.embedding_task_type == "RETRIEVAL_DOCUMENT",
            DocumentChunkSet.embedding_provider == embedding.provider,
            DocumentChunkSet.embedding_model == embedding.model,
            Document.status == "ACTIVE",
            DocumentVersion.status == "AVAILABLE",
            DocumentExtraction.status == "SUCCEEDED",
            Document.facility_id.is_not_distinct_from(DocumentChunkSet.facility_id),
            or_(
                DocumentChunkSet.facility_id.is_(None),
                DocumentChunkSet.facility_id == facility_id,
            ),
        )
        .order_by(distance.asc())
        .limit(limit)
    )

    rows = db.execute(statement).all()
    results: list[RetrievedQualityEvidence] = []
    for index, row in enumerate(rows, start=1):
        chunk, chunk_set, document, version, score = row
        results.append(
            RetrievedQualityEvidence(
                source_id=f"D{index}",
                document_id=document.id,
                document_version_id=version.id,
                chunk_set_id=chunk_set.id,
                chunk_id=chunk.id,
                document_title=document.title,
                version_number=version.version_number,
                chunk_ordinal=chunk.chunk_ordinal,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                section_path=chunk.section_path,
                content=chunk.content[:12000],
                distance=float(score),
            )
        )

    return tuple(results)
