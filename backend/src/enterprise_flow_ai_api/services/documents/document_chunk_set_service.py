"""Lifecycle operations for document chunk sets.

The caller owns the SQLAlchemy transaction. Operations lock the chunk set,
validate its current state, and flush changes without committing.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.models.documents.document import Document
from enterprise_flow_ai_api.models.documents.document_extraction import (
    DocumentExtraction,
)
from enterprise_flow_ai_api.models.documents.document_rag import (
    DocumentChunk,
    DocumentChunkSet,
)
from enterprise_flow_ai_api.models.documents.document_version import (
    DocumentVersion,
)


class DocumentChunkSetError(ValueError):
    """Base error for document chunk-set lifecycle operations."""


class DocumentChunkSetNotFoundError(DocumentChunkSetError):
    """The tenant-scoped chunk set does not exist."""


class DocumentChunkSetConflictError(DocumentChunkSetError):
    """The requested lifecycle transition is not valid."""


def _get_locked_chunk_set(
    db: Session,
    *,
    organization_id: UUID,
    chunk_set_id: UUID,
) -> DocumentChunkSet:
    chunk_set = db.scalar(
        select(DocumentChunkSet)
        .where(
            DocumentChunkSet.organization_id == organization_id,
            DocumentChunkSet.id == chunk_set_id,
        )
        .with_for_update()
    )

    if chunk_set is None:
        raise DocumentChunkSetNotFoundError(
            "The document chunk set was not found."
        )

    return chunk_set


def _require_status(
    chunk_set: DocumentChunkSet,
    *,
    expected_status: str,
) -> None:
    if chunk_set.status != expected_status:
        raise DocumentChunkSetConflictError(
            f"Chunk set must be {expected_status}; "
            f"current status is {chunk_set.status}."
        )


def _require_source_eligibility(
    db: Session,
    *,
    chunk_set: DocumentChunkSet,
) -> None:
    """Lock and validate the exact source document, version, and extraction."""
    eligible_version = db.scalar(
        select(DocumentVersion)
        .join(
            Document,
            (Document.organization_id == DocumentVersion.organization_id)
            & (Document.id == DocumentVersion.document_id),
        )
        .join(
            DocumentExtraction,
            (
                DocumentExtraction.organization_id
                == DocumentVersion.organization_id
            )
            & (DocumentExtraction.document_id == DocumentVersion.document_id)
            & (
                DocumentExtraction.document_version_id
                == DocumentVersion.id
            ),
        )
        .where(
            Document.organization_id == chunk_set.organization_id,
            Document.id == chunk_set.document_id,
            Document.status == "ACTIVE",
            DocumentVersion.organization_id == chunk_set.organization_id,
            DocumentVersion.id == chunk_set.document_version_id,
            DocumentVersion.status == "AVAILABLE",
            DocumentExtraction.organization_id == chunk_set.organization_id,
            DocumentExtraction.id == chunk_set.extraction_id,
            DocumentExtraction.status == "SUCCEEDED",
            Document.facility_id == chunk_set.facility_id,
        )
        .with_for_update()
    )

    if eligible_version is None:
        raise DocumentChunkSetConflictError(
            "The source document, version, or extraction is not eligible "
            "for chunk processing."
        )


def start_chunk_set_processing(
    db: Session,
    *,
    organization_id: UUID,
    chunk_set_id: UUID,
) -> DocumentChunkSet:
    """Start processing only when the exact source is eligible."""
    chunk_set = _get_locked_chunk_set(
        db,
        organization_id=organization_id,
        chunk_set_id=chunk_set_id,
    )
    _require_status(chunk_set, expected_status="PENDING")
    _require_source_eligibility(db, chunk_set=chunk_set)

    chunk_set.status = "PROCESSING"
    db.flush()
    return chunk_set


def complete_chunk_set(
    db: Session,
    *,
    organization_id: UUID,
    chunk_set_id: UUID,
) -> DocumentChunkSet:
    """Complete processing only when at least one chunk is persisted."""
    chunk_set = _get_locked_chunk_set(
        db,
        organization_id=organization_id,
        chunk_set_id=chunk_set_id,
    )
    _require_status(chunk_set, expected_status="PROCESSING")

    persisted_chunk_count = db.scalar(
        select(func.count(DocumentChunk.id)).where(
            DocumentChunk.organization_id == organization_id,
            DocumentChunk.chunk_set_id == chunk_set_id,
        )
    )

    if not persisted_chunk_count:
        raise DocumentChunkSetConflictError(
            "A chunk set cannot be completed without persisted chunks."
        )

    chunk_set.chunk_count = persisted_chunk_count
    chunk_set.status = "CHUNKED"
    chunk_set.completed_at = datetime.now(UTC)

    db.flush()
    return chunk_set


def fail_chunk_set(
    db: Session,
    *,
    organization_id: UUID,
    chunk_set_id: UUID,
    error_code: str,
    error_message: str | None = None,
) -> DocumentChunkSet:
    """Mark a processing chunk set as failed."""
    if not error_code.strip():
        raise DocumentChunkSetConflictError(
            "A non-empty error code is required."
        )

    chunk_set = _get_locked_chunk_set(
        db,
        organization_id=organization_id,
        chunk_set_id=chunk_set_id,
    )
    _require_status(chunk_set, expected_status="PROCESSING")

    chunk_set.status = "FAILED"
    chunk_set.error_code = error_code
    chunk_set.error_message = error_message
    chunk_set.completed_at = datetime.now(UTC)

    db.flush()
    return chunk_set


def cancel_chunk_set(
    db: Session,
    *,
    organization_id: UUID,
    chunk_set_id: UUID,
) -> DocumentChunkSet:
    """Cancel a pending or processing chunk set."""
    chunk_set = _get_locked_chunk_set(
        db,
        organization_id=organization_id,
        chunk_set_id=chunk_set_id,
    )

    if chunk_set.status not in {"PENDING", "PROCESSING"}:
        raise DocumentChunkSetConflictError(
            "Only pending or processing chunk sets can be cancelled."
        )

    chunk_set.status = "CANCELLED"
    chunk_set.completed_at = datetime.now(UTC)

    db.flush()
    return chunk_set
