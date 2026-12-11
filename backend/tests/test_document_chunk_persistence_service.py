"""Tests for atomic document chunk persistence and completion."""

import hashlib
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from enterprise_flow_ai_api.services.documents.document_chunk_set_service import (
    DocumentChunkSetConflictError,
    persist_and_complete_chunk_set,
)
from enterprise_flow_ai_api.services.documents.document_chunker import (
    ChunkingConfig,
    GeneratedChunk,
)


@pytest.fixture
def identifiers():
    return {
        "organization_id": uuid4(),
        "chunk_set_id": uuid4(),
    }


@pytest.fixture
def chunk_set(identifiers):
    return SimpleNamespace(
        organization_id=identifiers["organization_id"],
        document_id=uuid4(),
        document_version_id=uuid4(),
        extraction_id=uuid4(),
        facility_id=None,
        status="PROCESSING",
        chunking_strategy="PAGE_BASED",
        chunking_version="1.0",
        chunk_count=0,
        completed_at=None,
    )


@pytest.fixture
def db(chunk_set):
    return MagicMock()


def make_chunk(ordinal: int, content: str) -> GeneratedChunk:
    return GeneratedChunk(
        chunk_ordinal=ordinal,
        content=content,
        content_sha256=hashlib.sha256(
            content.encode("utf-8")
        ).hexdigest(),
        page_start=1,
        page_end=1,
    )


def test_persist_and_complete_chunk_set(db, chunk_set, identifiers):
    chunks = (
        make_chunk(0, "First quality chunk"),
        make_chunk(1, "Second quality chunk"),
    )
    db.scalar.side_effect = [
        chunk_set,
        object(),
        0,
        len(chunks),
    ]

    result = persist_and_complete_chunk_set(
        db,
        **identifiers,
        chunks=chunks,
    )

    assert result is chunk_set
    assert chunk_set.status == "CHUNKED"
    assert chunk_set.chunk_count == 2
    assert chunk_set.completed_at is not None

    db.add_all.assert_called_once()
    persisted_records = db.add_all.call_args.args[0]

    assert len(persisted_records) == 2
    assert [record.chunk_ordinal for record in persisted_records] == [0, 1]
    assert [record.content for record in persisted_records] == [
        "First quality chunk",
        "Second quality chunk",
    ]
    assert all(
        record.organization_id == identifiers["organization_id"]
        for record in persisted_records
    )
    assert all(
        record.chunk_set_id == identifiers["chunk_set_id"]
        for record in persisted_records
    )
    assert db.flush.call_count == 2


def test_empty_chunks_are_rejected(db, identifiers):
    with pytest.raises(
        DocumentChunkSetConflictError,
        match="without generated chunks",
    ):
        persist_and_complete_chunk_set(
            db,
            **identifiers,
            chunks=(),
        )

    db.scalar.assert_not_called()
    db.add_all.assert_not_called()


def test_non_sequential_ordinals_are_rejected(
    db, identifiers
):
    chunks = (
        make_chunk(0, "First chunk"),
        make_chunk(2, "Third chunk"),
    )

    with pytest.raises(
        DocumentChunkSetConflictError,
        match="sequential",
    ):
        persist_and_complete_chunk_set(
            db,
            **identifiers,
            chunks=chunks,
        )

    db.scalar.assert_not_called()
    db.add_all.assert_not_called()


def test_invalid_content_hash_is_rejected(db, identifiers):
    chunk = GeneratedChunk(
        chunk_ordinal=0,
        content="Quality evidence",
        content_sha256="0" * 64,
        page_start=1,
        page_end=1,
    )

    with pytest.raises(
        DocumentChunkSetConflictError,
        match="invalid content hash",
    ):
        persist_and_complete_chunk_set(
            db,
            **identifiers,
            chunks=(chunk,),
        )

    db.scalar.assert_not_called()
    db.add_all.assert_not_called()


def test_existing_persisted_chunks_are_rejected(
    db, chunk_set, identifiers
):
    chunks = (make_chunk(0, "Quality evidence"),)
    db.scalar.side_effect = [chunk_set, object(), 1]

    with pytest.raises(
        DocumentChunkSetConflictError,
        match="already been persisted",
    ):
        persist_and_complete_chunk_set(
            db,
            **identifiers,
            chunks=chunks,
        )

    db.add_all.assert_not_called()
    db.flush.assert_not_called()


def test_chunking_configuration_must_match_chunk_set(
    db, chunk_set, identifiers
):
    chunks = (make_chunk(0, "Quality evidence"),)
    db.scalar.side_effect = [chunk_set, object()]

    config = ChunkingConfig(
        target_size=2000,
        overlap=200,
        strategy="OTHER_STRATEGY",
        version="1.0",
    )

    with pytest.raises(
        DocumentChunkSetConflictError,
        match="does not match",
    ):
        persist_and_complete_chunk_set(
            db,
            **identifiers,
            chunks=chunks,
            config=config,
        )

    db.add_all.assert_not_called()


def test_chunk_set_must_be_processing(
    db, chunk_set, identifiers
):
    chunk_set.status = "CHUNKED"

    with pytest.raises(
        DocumentChunkSetConflictError,
        match="must be PROCESSING",
    ):
        persist_and_complete_chunk_set(
            db,
            **identifiers,
            chunks=(make_chunk(0, "Quality evidence"),),
        )

    db.add_all.assert_not_called()

def test_persisted_count_mismatch_does_not_complete_chunk_set(
    db, chunk_set, identifiers
):
    chunks = (
        make_chunk(0, "First chunk"),
        make_chunk(1, "Second chunk"),
    )
    db.scalar.side_effect = [
        chunk_set,
        object(),
        0,
        1,
    ]

    with pytest.raises(
        DocumentChunkSetConflictError,
        match="does not match generated",
    ):
        persist_and_complete_chunk_set(
            db,
            **identifiers,
            chunks=chunks,
        )

    assert chunk_set.status == "PROCESSING"
    assert chunk_set.chunk_count == 0
    assert chunk_set.completed_at is None
    db.add_all.assert_called_once()
    db.flush.assert_called_once()
    db.commit.assert_not_called()    
