"""Tests for document embedding lifecycle orchestration."""

import asyncio
import hashlib
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from enterprise_flow_ai_api.ai.exceptions import (
    AIProviderError,
    AITimeoutError,
)
from enterprise_flow_ai_api.ai.models import EmbeddingResponse
from enterprise_flow_ai_api.services.documents import (
    document_embedding_service as embedding_service,
)
from enterprise_flow_ai_api.services.documents.document_embedding_service import (
    DocumentEmbeddingConflictError,
    DocumentEmbeddingProviderFailureError,
    DocumentEmbeddingResult,
    DocumentEmbeddingService,
)


@pytest.fixture
def identifiers():
    return {
        "organization_id": uuid4(),
        "chunk_set_id": uuid4(),
    }


@pytest.fixture
def claim_token():
    return uuid4()


@pytest.fixture
def chunks():
    return (
        SimpleNamespace(content="First quality record"),
        SimpleNamespace(content="Second quality record"),
        SimpleNamespace(content="Third quality record"),
    )


@pytest.fixture
def gateway():
    provider = MagicMock()
    provider.embed = AsyncMock()
    provider.embed.return_value = EmbeddingResponse(
        values=tuple(0.25 for _ in range(768)),
        provider="gemini",
        model="gemini-embedding-2",
        dimensions=768,
    )
    return provider


@pytest.fixture
def service(gateway, claim_token, chunks, monkeypatch):
    instance = DocumentEmbeddingService(
        session_factory=MagicMock(),
        gateway=gateway,
    )
    monkeypatch.setattr(instance, "_claim", lambda **kwargs: claim_token)
    monkeypatch.setattr(
        instance, "_load_chunks", MagicMock(return_value=chunks)
    )
    monkeypatch.setattr(instance, "_renew_claim", MagicMock())
    monkeypatch.setattr(
        instance,
        "_complete",
        MagicMock(
            return_value=DocumentEmbeddingResult(
                chunk_set_id=uuid4(),
                status="EMBEDDED",
                attempt_count=1,
                provider="gemini",
                model="gemini-embedding-2",
                dimensions=768,
            )
        ),
    )
    monkeypatch.setattr(instance, "_mark_failed", MagicMock())
    return instance


def test_embeds_chunks_sequentially_and_renews_lease(
    service, gateway, identifiers, chunks, claim_token
):
    result = asyncio.run(service.embed_chunk_set(**identifiers))

    assert result.status == "EMBEDDED"
    assert gateway.embed.await_count == len(chunks)
    assert [
        call.args[0].text for call in gateway.embed.await_args_list
    ] == [chunk.content for chunk in chunks]
    assert all(
        call.args[0].task_type.value == "RETRIEVAL_DOCUMENT"
        for call in gateway.embed.await_args_list
    )
    assert service._renew_claim.call_count == len(chunks) - 1
    service._renew_claim.assert_called_with(
        organization_id=identifiers["organization_id"],
        chunk_set_id=identifiers["chunk_set_id"],
        claim_token=claim_token,
    )
    service._complete.assert_called_once()
    assert len(service._complete.call_args.kwargs["vectors"]) == 3


def test_already_embedded_set_returns_without_provider_call(
    service, gateway, identifiers, monkeypatch
):
    existing = DocumentEmbeddingResult(
        chunk_set_id=identifiers["chunk_set_id"],
        status="EMBEDDED",
        attempt_count=1,
        provider="gemini",
        model="gemini-embedding-2",
        dimensions=768,
    )
    monkeypatch.setattr(service, "_claim", lambda **kwargs: existing)

    result = asyncio.run(service.embed_chunk_set(**identifiers))

    assert result is existing
    gateway.embed.assert_not_awaited()
    service._load_chunks.assert_not_called()


def test_provider_timeout_marks_attempt_failed(
    service, gateway, identifiers
):
    gateway.embed.side_effect = AITimeoutError("sensitive provider detail")

    with pytest.raises(DocumentEmbeddingProviderFailureError):
        asyncio.run(service.embed_chunk_set(**identifiers))

    service._mark_failed.assert_called_once()
    failure = service._mark_failed.call_args.kwargs
    assert failure["error_code"] == "PROVIDER_TIMEOUT"
    assert failure["error_message"] == (
        "The embedding provider request timed out."
    )
    assert "sensitive" not in failure["error_message"]
    service._complete.assert_not_called()


def test_provider_error_marks_attempt_failed(
    service, gateway, identifiers
):
    gateway.embed.side_effect = AIProviderError("private provider response")

    with pytest.raises(DocumentEmbeddingProviderFailureError):
        asyncio.run(service.embed_chunk_set(**identifiers))

    assert service._mark_failed.call_args.kwargs["error_code"] == (
        "PROVIDER_FAILURE"
    )
    service._complete.assert_not_called()


def test_wrong_dimensions_marks_attempt_failed(
    service, gateway, identifiers
):
    gateway.embed.return_value = EmbeddingResponse(
        values=tuple(0.1 for _ in range(767)),
        provider="gemini",
        model="gemini-embedding-2",
        dimensions=767,
    )

    with pytest.raises(DocumentEmbeddingProviderFailureError):
        asyncio.run(service.embed_chunk_set(**identifiers))

    assert service._mark_failed.call_args.kwargs["error_code"] == (
        "INVALID_DIMENSIONS"
    )
    service._complete.assert_not_called()


def test_non_finite_values_mark_attempt_failed(
    service, gateway, identifiers
):
    gateway.embed.return_value = EmbeddingResponse(
        values=(float("inf"),) + tuple(0.1 for _ in range(767)),
        provider="gemini",
        model="gemini-embedding-2",
        dimensions=768,
    )

    with pytest.raises(DocumentEmbeddingProviderFailureError):
        asyncio.run(service.embed_chunk_set(**identifiers))

    assert service._mark_failed.call_args.kwargs["error_code"] == (
        "INVALID_VECTOR"
    )
    service._complete.assert_not_called()


def test_provider_model_must_remain_consistent_within_run(
    service, gateway, identifiers
):
    gateway.embed.side_effect = [
        EmbeddingResponse(
            values=tuple(0.1 for _ in range(768)),
            provider="gemini",
            model="gemini-embedding-2",
            dimensions=768,
        ),
        EmbeddingResponse(
            values=tuple(0.2 for _ in range(768)),
            provider="other",
            model="other-model",
            dimensions=768,
        ),
    ]

    with pytest.raises(DocumentEmbeddingProviderFailureError):
        asyncio.run(service.embed_chunk_set(**identifiers))

    assert service._mark_failed.call_args.kwargs["error_code"] == (
        "INVALID_PROVIDER_RESPONSE"
    )
    service._complete.assert_not_called()


def test_empty_chunk_set_is_rejected(service, identifiers, monkeypatch):
    monkeypatch.setattr(service, "_load_chunks", lambda **kwargs: ())

    with pytest.raises(
        DocumentEmbeddingConflictError,
        match="without persisted chunks",
    ):
        asyncio.run(service.embed_chunk_set(**identifiers))

    service._complete.assert_not_called()


def test_non_positive_lease_duration_is_rejected(gateway):
    with pytest.raises(ValueError, match="must be positive"):
        DocumentEmbeddingService(
            session_factory=MagicMock(),
            gateway=gateway,
            lease_duration=timedelta(seconds=0),
        )


def make_claim_fixture(
    *,
    embedding_status="PENDING",
    lease_expires_at=None,
    existing_vectors=False,
):
    organization_id = uuid4()
    chunk_set_id = uuid4()
    chunk_set = SimpleNamespace(
        id=chunk_set_id,
        organization_id=organization_id,
        status="CHUNKED",
        chunk_count=2,
        embedding_status=embedding_status,
        embedding_attempt_count=2,
        embedding_started_at=None,
        embedding_completed_at=None,
        embedding_error_code=None,
        embedding_error_message=None,
        embedding_claim_token=uuid4() if embedding_status == "PROCESSING" else None,
        embedding_lease_expires_at=lease_expires_at,
        embedding_provider="gemini" if embedding_status == "EMBEDDED" else None,
        embedding_model=(
            "gemini-embedding-2" if embedding_status == "EMBEDDED" else None
        ),
        embedding_dimensions=768 if embedding_status == "EMBEDDED" else None,
    )
    chunks = [
        SimpleNamespace(
            id=uuid4(),
            chunk_ordinal=0,
            content="Persisted chunk one",
            content_sha256=hashlib.sha256(
                b"Persisted chunk one"
            ).hexdigest(),
            embedding=[0.1] * 768 if existing_vectors else None,
        ),
        SimpleNamespace(
            id=uuid4(),
            chunk_ordinal=1,
            content="Persisted chunk two",
            content_sha256=hashlib.sha256(
                b"Persisted chunk two"
            ).hexdigest(),
            embedding=[0.2] * 768 if existing_vectors else None,
        ),
    ]
    session = MagicMock()
    session.scalar.return_value = chunk_set
    session.scalars.return_value.all.return_value = chunks
    factory = MagicMock()
    factory.return_value.__enter__.return_value = session
    return organization_id, chunk_set_id, chunk_set, chunks, session, factory


def test_claim_starts_pending_embedding_attempt(monkeypatch):
    fixture = make_claim_fixture()
    organization_id, chunk_set_id, chunk_set, _, session, factory = fixture
    monkeypatch.setattr(
        embedding_service, "_require_source_eligibility",
        lambda *args, **kwargs: None,
    )
    service_instance = DocumentEmbeddingService(
        session_factory=factory,
        gateway=MagicMock(),
    )

    token = service_instance._claim(
        organization_id=organization_id,
        chunk_set_id=chunk_set_id,
    )

    assert token == chunk_set.embedding_claim_token
    assert chunk_set.embedding_status == "PROCESSING"
    assert chunk_set.embedding_attempt_count == 3
    assert chunk_set.embedding_started_at is not None
    assert chunk_set.embedding_lease_expires_at > chunk_set.embedding_started_at
    session.commit.assert_called_once()


def test_active_embedding_claim_cannot_be_stolen(monkeypatch):
    fixture = make_claim_fixture(
        embedding_status="PROCESSING",
        lease_expires_at=datetime.now(UTC) + timedelta(minutes=2),
    )
    organization_id, chunk_set_id, _, _, session, factory = fixture
    monkeypatch.setattr(
        embedding_service, "_require_source_eligibility",
        lambda *args, **kwargs: None,
    )
    service_instance = DocumentEmbeddingService(
        session_factory=factory,
        gateway=MagicMock(),
    )

    with pytest.raises(
        DocumentEmbeddingConflictError,
        match="(?i)another worker",
    ):
        service_instance._claim(
            organization_id=organization_id,
            chunk_set_id=chunk_set_id,
        )

    session.commit.assert_not_called()


def test_expired_embedding_claim_can_be_reclaimed(monkeypatch):
    fixture = make_claim_fixture(
        embedding_status="PROCESSING",
        lease_expires_at=datetime.now(UTC) - timedelta(seconds=1),
    )
    organization_id, chunk_set_id, chunk_set, _, session, factory = fixture
    old_token = chunk_set.embedding_claim_token
    monkeypatch.setattr(
        embedding_service, "_require_source_eligibility",
        lambda *args, **kwargs: None,
    )
    service_instance = DocumentEmbeddingService(
        session_factory=factory,
        gateway=MagicMock(),
    )

    new_token = service_instance._claim(
        organization_id=organization_id,
        chunk_set_id=chunk_set_id,
    )

    assert new_token != old_token
    assert chunk_set.embedding_claim_token == new_token
    assert chunk_set.embedding_attempt_count == 3
    session.commit.assert_called_once()


def test_embedded_set_is_idempotent_and_requires_all_vectors(monkeypatch):
    fixture = make_claim_fixture(
        embedding_status="EMBEDDED",
        existing_vectors=True,
    )
    organization_id, chunk_set_id, _, _, session, factory = fixture
    monkeypatch.setattr(
        embedding_service, "_require_source_eligibility",
        lambda *args, **kwargs: None,
    )
    service_instance = DocumentEmbeddingService(
        session_factory=factory,
        gateway=MagicMock(),
    )

    result = service_instance._claim(
        organization_id=organization_id,
        chunk_set_id=chunk_set_id,
    )

    assert isinstance(result, DocumentEmbeddingResult)
    assert result.status == "EMBEDDED"
    session.commit.assert_not_called()


def test_partial_vector_state_is_rejected_before_claim(monkeypatch):
    fixture = make_claim_fixture()
    organization_id, chunk_set_id, _, chunks, session, factory = fixture
    chunks[0].embedding = [0.1] * 768
    monkeypatch.setattr(
        embedding_service, "_require_source_eligibility",
        lambda *args, **kwargs: None,
    )
    service_instance = DocumentEmbeddingService(
        session_factory=factory,
        gateway=MagicMock(),
    )

    with pytest.raises(
        DocumentEmbeddingConflictError,
        match="partial vector state",
    ):
        service_instance._claim(
            organization_id=organization_id,
            chunk_set_id=chunk_set_id,
        )

    session.commit.assert_not_called()


def test_stale_worker_token_is_rejected():
    chunk_set = SimpleNamespace(
        embedding_status="PROCESSING",
        embedding_claim_token=uuid4(),
        embedding_lease_expires_at=datetime.now(UTC) + timedelta(minutes=1),
    )

    with pytest.raises(
        DocumentEmbeddingConflictError,
        match="stale",
    ):
        DocumentEmbeddingService._require_owned_live_claim(
            chunk_set,
            uuid4(),
        )


def test_expired_worker_lease_is_rejected():
    chunk_set = SimpleNamespace(
        embedding_status="PROCESSING",
        embedding_claim_token=uuid4(),
        embedding_lease_expires_at=datetime.now(UTC) - timedelta(seconds=1),
    )

    with pytest.raises(
        DocumentEmbeddingConflictError,
        match="stale",
    ):
        DocumentEmbeddingService._require_owned_live_claim(
            chunk_set,
            chunk_set.embedding_claim_token,
        )



def test_chunk_integrity_rejects_content_hash_mismatch():
    chunk_set = SimpleNamespace(chunk_count=1)
    chunk = SimpleNamespace(
        chunk_ordinal=0,
        content="Tampered quality evidence",
        content_sha256="0" * 64,
    )

    with pytest.raises(
        DocumentEmbeddingConflictError,
        match="content-hash integrity",
    ):
        DocumentEmbeddingService._validate_chunk_integrity(
            chunk_set,
            [chunk],
        )
