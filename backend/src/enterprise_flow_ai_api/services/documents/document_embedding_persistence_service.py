"""Atomic persistence for a complete document chunk-set embedding run."""

from __future__ import annotations

import math
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.db.tenant_context import set_organization_context
from enterprise_flow_ai_api.models.documents.document_rag import (
    DocumentChunk,
    DocumentChunkSet,
)


class DocumentEmbeddingPersistenceError(ValueError):
    """Base error for embedding persistence."""


class DocumentEmbeddingPersistenceNotFoundError(
    DocumentEmbeddingPersistenceError
):
    """The tenant-scoped chunk set does not exist."""


class DocumentEmbeddingPersistenceConflictError(
    DocumentEmbeddingPersistenceError
):
    """The embedding set cannot be persisted in its current state."""


def persist_document_chunk_embeddings(
    db: Session,
    *,
    organization_id: UUID,
    chunk_set_id: UUID,
    claim_token: UUID,
    vectors: tuple[tuple[float, ...], ...],
    provider: str,
    model: str,
    dimensions: int = 768,
    task_type: str = "RETRIEVAL_DOCUMENT",
    now: datetime | None = None,
) -> DocumentChunkSet:
    """Persist every vector and complete the embedding lifecycle atomically.

    This function flushes but never commits. The caller owns the transaction.
    """
    if (
        not isinstance(provider, str)
        or not isinstance(model, str)
        or not provider.strip()
        or not model.strip()
        or len(provider.strip()) > 100
        or len(model.strip()) > 150
    ):
        raise DocumentEmbeddingPersistenceConflictError(
            "Valid embedding provider and model metadata are required."
        )
    if dimensions != 768 or task_type != "RETRIEVAL_DOCUMENT":
        raise DocumentEmbeddingPersistenceConflictError(
            "Only 768-dimensional document retrieval embeddings are supported."
        )

    set_organization_context(db, organization_id)

    chunk_set = db.scalar(
        select(DocumentChunkSet)
        .where(
            DocumentChunkSet.organization_id == organization_id,
            DocumentChunkSet.id == chunk_set_id,
        )
        .with_for_update()
    )
    if chunk_set is None:
        raise DocumentEmbeddingPersistenceNotFoundError(
            "The document chunk set was not found."
        )

    current_time = now or datetime.now(UTC)
    if chunk_set.status != "CHUNKED":
        raise DocumentEmbeddingPersistenceConflictError(
            "Only a completed chunk set can be embedded."
        )
    if chunk_set.embedding_status != "PROCESSING":
        raise DocumentEmbeddingPersistenceConflictError(
            "The embedding lifecycle must be PROCESSING."
        )
    if chunk_set.embedding_claim_token != claim_token:
        raise DocumentEmbeddingPersistenceConflictError(
            "The embedding claim is no longer owned by this worker."
        )
    if (
        chunk_set.embedding_lease_expires_at is None
        or chunk_set.embedding_lease_expires_at <= current_time
    ):
        raise DocumentEmbeddingPersistenceConflictError(
            "The embedding claim lease has expired."
        )

    chunks = list(
        db.scalars(
            select(DocumentChunk)
            .where(
                DocumentChunk.organization_id == organization_id,
                DocumentChunk.chunk_set_id == chunk_set_id,
            )
            .order_by(DocumentChunk.chunk_ordinal)
            .with_for_update()
        ).all()
    )

    if (
        not chunks
        or len(chunks) != chunk_set.chunk_count
        or len(vectors) != len(chunks)
    ):
        raise DocumentEmbeddingPersistenceConflictError(
            "The vector count must match the complete persisted chunk set."
        )

    if [chunk.chunk_ordinal for chunk in chunks] != list(range(len(chunks))):
        raise DocumentEmbeddingPersistenceConflictError(
            "Persisted chunk ordinals are not sequential."
        )

    validated_vectors: list[list[float]] = []
    for vector in vectors:
        if len(vector) != 768:
            raise DocumentEmbeddingPersistenceConflictError(
                "Every embedding vector must contain exactly 768 values."
            )
        try:
            values = [float(value) for value in vector]
        except (TypeError, ValueError, OverflowError) as exc:
            raise DocumentEmbeddingPersistenceConflictError(
                "Embedding vectors must contain numeric values."
            ) from exc
        if not all(math.isfinite(value) for value in values):
            raise DocumentEmbeddingPersistenceConflictError(
                "Embedding vectors must contain only finite values."
            )
        validated_vectors.append(values)

    if any(chunk.embedding is not None for chunk in chunks):
        raise DocumentEmbeddingPersistenceConflictError(
            "Unexpected existing vectors prevent embedding persistence."
        )

    for chunk, vector in zip(chunks, validated_vectors, strict=True):
        chunk.embedding = vector

    chunk_set.embedding_provider = provider.strip()
    chunk_set.embedding_model = model.strip()
    chunk_set.embedding_dimensions = dimensions
    chunk_set.embedding_task_type = task_type
    chunk_set.embedding_status = "EMBEDDED"
    chunk_set.embedding_completed_at = current_time
    chunk_set.embedding_error_code = None
    chunk_set.embedding_error_message = None
    chunk_set.embedding_claim_token = None
    chunk_set.embedding_lease_expires_at = None

    db.flush()
    return chunk_set
