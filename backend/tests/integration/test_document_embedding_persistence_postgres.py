"""PostgreSQL integration tests for atomic document embedding persistence."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import uuid4

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.models.documents import (
    Document,
    DocumentChunk,
    DocumentChunkSet,
    DocumentExtraction,
    DocumentVersion,
)
from enterprise_flow_ai_api.models.platform.organization import Organization
from enterprise_flow_ai_api.services.documents.document_embedding_persistence_service import (
    persist_document_chunk_embeddings,
)


def _create_processing_chunk_set(session: Session) -> tuple[DocumentChunkSet, tuple[DocumentChunk, ...]]:
    """Create the minimum valid, tenant-scoped document/RAG record graph."""
    now = datetime.now(UTC)
    organization = Organization(
        code=f"EMB-IT-{uuid4().hex[:16]}",
        name="Embedding Persistence Integration Test",
        status="ACTIVE",
    )
    session.add(organization)
    session.flush()

    document = Document(
        organization_id=organization.id,
        document_type="QUALITY_DOCUMENT",
        title="Embedding persistence integration fixture",
        status="ACTIVE",
    )
    session.add(document)
    session.flush()

    version = DocumentVersion(
        organization_id=organization.id,
        document_id=document.id,
        version_number=1,
        storage_provider="INTEGRATION_TEST",
        storage_key=f"embedding-test/{uuid4().hex}",
        original_filename="quality-record.pdf",
        media_type="application/pdf",
        size_bytes=128,
        sha256=sha256(uuid4().bytes).hexdigest(),
        status="AVAILABLE",
    )
    session.add(version)
    session.flush()

    extraction = DocumentExtraction(
        organization_id=organization.id,
        document_id=document.id,
        document_version_id=version.id,
        extraction_profile="MQT_QUALITY_TEST",
        attempt_number=1,
        idempotency_key=f"embedding-extraction-{uuid4()}",
        request_fingerprint=sha256(uuid4().bytes).hexdigest(),
        status="SUCCEEDED",
        provider="INTEGRATION_TEST",
        model_name="mock-extractor",
        result_data={"text": "Quality test evidence"},
        completed_at=now,
    )
    session.add(extraction)
    session.flush()

    claim_token = uuid4()
    chunk_set = DocumentChunkSet(
        organization_id=organization.id,
        document_id=document.id,
        document_version_id=version.id,
        extraction_id=extraction.id,
        scope_code="MQT_QUALITY",
        status="CHUNKED",
        chunking_strategy="INTEGRATION_TEST",
        chunking_version="1",
        chunk_count=2,
        idempotency_key=f"embedding-chunk-set-{uuid4()}",
        request_fingerprint=sha256(uuid4().bytes).hexdigest(),
        completed_at=now,
        embedding_status="PROCESSING",
        embedding_started_at=now,
        embedding_attempt_count=1,
        embedding_claim_token=claim_token,
        embedding_lease_expires_at=now + timedelta(minutes=5),
    )
    session.add(chunk_set)
    session.flush()

    contents = ("Quality inspection result: PASS", "Batch release evidence verified")
    chunks = tuple(
        DocumentChunk(
            organization_id=organization.id,
            chunk_set_id=chunk_set.id,
            chunk_ordinal=ordinal,
            content=content,
            content_sha256=sha256(content.encode("utf-8")).hexdigest(),
            page_start=ordinal + 1,
            page_end=ordinal + 1,
            section_path=f"Quality/{ordinal + 1}",
        )
        for ordinal, content in enumerate(contents)
    )
    session.add_all(chunks)
    session.flush()

    # Keep the claim token available to the test without adding a model field.
    chunk_set._integration_claim_token = claim_token
    return chunk_set, chunks


def test_postgres_persists_complete_embedding_set_atomically(
    db_session: Session,
) -> None:
    chunk_set, chunks = _create_processing_chunk_set(db_session)
    claim_token = chunk_set._integration_claim_token
    vectors = (
        tuple(0.1 for _ in range(768)),
        tuple(0.2 for _ in range(768)),
    )

    result = persist_document_chunk_embeddings(
        db_session,
        organization_id=chunk_set.organization_id,
        chunk_set_id=chunk_set.id,
        claim_token=claim_token,
        vectors=vectors,
        provider="gemini",
        model="gemini-embedding-2",
    )

    assert result.embedding_status == "EMBEDDED"
    assert result.embedding_provider == "gemini"
    assert result.embedding_model == "gemini-embedding-2"
    assert result.embedding_dimensions == 768
    assert result.embedding_task_type == "RETRIEVAL_DOCUMENT"
    assert result.embedding_completed_at is not None
    assert result.embedding_claim_token is None
    assert result.embedding_lease_expires_at is None
    assert db_session.in_transaction()

    db_session.flush()
    db_session.expire_all()

    persisted_chunks = db_session.scalars(
        select(DocumentChunk)
        .where(
            DocumentChunk.organization_id == chunk_set.organization_id,
            DocumentChunk.chunk_set_id == chunk_set.id,
        )
        .order_by(DocumentChunk.chunk_ordinal)
    ).all()

    assert len(persisted_chunks) == 2
    assert [chunk.chunk_ordinal for chunk in persisted_chunks] == [0, 1]
    assert [len(chunk.embedding) for chunk in persisted_chunks] == [768, 768]
    assert persisted_chunks[0].embedding == list(vectors[0])
    assert persisted_chunks[1].embedding == list(vectors[1])

    vector_dimensions = db_session.execute(
        text(
            """
            SELECT vector_dims(embedding)
            FROM documents.document_chunks
            WHERE organization_id = :organization_id
              AND chunk_set_id = :chunk_set_id
            ORDER BY chunk_ordinal
            """
        ),
        {
            "organization_id": str(chunk_set.organization_id),
            "chunk_set_id": str(chunk_set.id),
        },
    ).scalars().all()
    assert vector_dimensions == [768, 768]

    chunk_set_id = chunk_set.id
    organization_id = chunk_set.organization_id

    # The persistence service must not commit; the fixture owns rollback.
    db_session.rollback()

    assert db_session.scalar(
        select(DocumentChunkSet).where(
            DocumentChunkSet.organization_id == organization_id,
            DocumentChunkSet.id == chunk_set_id,
        )
    ) is None
