"""Tests for atomic persistence of complete document embedding sets."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from enterprise_flow_ai_api.services.documents.document_embedding_persistence_service import (
    DocumentEmbeddingPersistenceConflictError,
    persist_document_chunk_embeddings,
)


@pytest.fixture
def identifiers():
    return {
        "organization_id": uuid4(),
        "chunk_set_id": uuid4(),
        "claim_token": uuid4(),
    }


@pytest.fixture
def chunk_set(identifiers):
    return SimpleNamespace(
        id=identifiers["chunk_set_id"],
        organization_id=identifiers["organization_id"],
        status="CHUNKED",
        chunk_count=2,
        embedding_status="PROCESSING",
        embedding_claim_token=identifiers["claim_token"],
        embedding_lease_expires_at=datetime.now(UTC) + timedelta(minutes=5),
        embedding_provider=None,
        embedding_model=None,
        embedding_dimensions=None,
        embedding_task_type=None,
        embedding_completed_at=None,
        embedding_error_code=None,
        embedding_error_message=None,
    )


@pytest.fixture
def chunks(identifiers):
    return [
        SimpleNamespace(
            id=uuid4(),
            chunk_ordinal=0,
            embedding=None,
        ),
        SimpleNamespace(
            id=uuid4(),
            chunk_ordinal=1,
            embedding=None,
        ),
    ]


@pytest.fixture
def db(chunk_set, chunks):
    session = MagicMock()
    session.scalar.return_value = chunk_set
    session.scalars.return_value.all.return_value = chunks
    return session


def vectors():
    return (
        tuple(0.1 for _ in range(768)),
        tuple(0.2 for _ in range(768)),
    )


def test_persists_all_vectors_and_completes_embedding_set(
    db, chunk_set, chunks, identifiers
):
    result = persist_document_chunk_embeddings(
        db,
        **identifiers,
        vectors=vectors(),
        provider="gemini",
        model="gemini-embedding-2",
    )

    assert result is chunk_set
    assert all(chunk.embedding is not None for chunk in chunks)
    assert len(chunks[0].embedding) == 768
    assert chunk_set.embedding_status == "EMBEDDED"
    assert chunk_set.embedding_provider == "gemini"
    assert chunk_set.embedding_model == "gemini-embedding-2"
    assert chunk_set.embedding_dimensions == 768
    assert chunk_set.embedding_task_type == "RETRIEVAL_DOCUMENT"
    assert chunk_set.embedding_completed_at is not None
    assert chunk_set.embedding_claim_token is None
    assert chunk_set.embedding_lease_expires_at is None
    db.flush.assert_called_once()
    db.commit.assert_not_called()


def test_rejects_vector_count_mismatch(db, identifiers):
    with pytest.raises(
        DocumentEmbeddingPersistenceConflictError,
        match="vector count",
    ):
        persist_document_chunk_embeddings(
            db,
            **identifiers,
            vectors=(tuple(0.1 for _ in range(768)),),
            provider="gemini",
            model="gemini-embedding-2",
        )

    db.flush.assert_not_called()


def test_rejects_wrong_vector_dimensions(db, identifiers):
    with pytest.raises(
        DocumentEmbeddingPersistenceConflictError,
        match="exactly 768",
    ):
        persist_document_chunk_embeddings(
            db,
            **identifiers,
            vectors=(
                tuple(0.1 for _ in range(767)),
                tuple(0.2 for _ in range(768)),
            ),
            provider="gemini",
            model="gemini-embedding-2",
        )

    db.flush.assert_not_called()


def test_rejects_non_finite_vector_values(db, identifiers):
    invalid = list(vectors())
    invalid[0] = (float("nan"),) + tuple(0.1 for _ in range(767))

    with pytest.raises(
        DocumentEmbeddingPersistenceConflictError,
        match="finite",
    ):
        persist_document_chunk_embeddings(
            db,
            **identifiers,
            vectors=tuple(invalid),
            provider="gemini",
            model="gemini-embedding-2",
        )

    db.flush.assert_not_called()


def test_rejects_non_numeric_vector_values(db, identifiers):
    invalid = list(vectors())
    invalid[0] = ("not-a-number",) + tuple(0.1 for _ in range(767))

    with pytest.raises(
        DocumentEmbeddingPersistenceConflictError,
        match="numeric",
    ):
        persist_document_chunk_embeddings(
            db,
            **identifiers,
            vectors=tuple(invalid),
            provider="gemini",
            model="gemini-embedding-2",
        )

    db.flush.assert_not_called()


def test_rejects_unexpected_existing_vector(
    db, chunks, identifiers
):
    chunks[0].embedding = [0.1] * 768

    with pytest.raises(
        DocumentEmbeddingPersistenceConflictError,
        match="existing vectors",
    ):
        persist_document_chunk_embeddings(
            db,
            **identifiers,
            vectors=vectors(),
            provider="gemini",
            model="gemini-embedding-2",
        )

    db.flush.assert_not_called()


def test_rejects_stale_claim_token(db, chunk_set, identifiers):
    chunk_set.embedding_claim_token = uuid4()

    with pytest.raises(
        DocumentEmbeddingPersistenceConflictError,
        match="no longer owned",
    ):
        persist_document_chunk_embeddings(
            db,
            **identifiers,
            vectors=vectors(),
            provider="gemini",
            model="gemini-embedding-2",
        )

    db.flush.assert_not_called()


def test_rejects_expired_claim_lease(db, chunk_set, identifiers):
    chunk_set.embedding_lease_expires_at = datetime.now(UTC) - timedelta(
        seconds=1
    )

    with pytest.raises(
        DocumentEmbeddingPersistenceConflictError,
        match="expired",
    ):
        persist_document_chunk_embeddings(
            db,
            **identifiers,
            vectors=vectors(),
            provider="gemini",
            model="gemini-embedding-2",
        )

    db.flush.assert_not_called()


def test_rejects_incomplete_embedding_metadata(db, identifiers):
    with pytest.raises(
        DocumentEmbeddingPersistenceConflictError,
        match="provider and model",
    ):
        persist_document_chunk_embeddings(
            db,
            **identifiers,
            vectors=vectors(),
            provider=" ",
            model="gemini-embedding-2",
        )

    db.scalar.assert_not_called()


def test_rejects_non_document_embedding_task_type(db, identifiers):
    with pytest.raises(
        DocumentEmbeddingPersistenceConflictError,
        match="document retrieval",
    ):
        persist_document_chunk_embeddings(
            db,
            **identifiers,
            vectors=vectors(),
            provider="gemini",
            model="gemini-embedding-2",
            task_type="RETRIEVAL_QUERY",
        )

    db.scalar.assert_not_called()
