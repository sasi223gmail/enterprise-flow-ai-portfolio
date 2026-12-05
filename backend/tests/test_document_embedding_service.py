"""Tests for document embedding lifecycle orchestration."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from enterprise_flow_ai_api.ai.exceptions import (
    AIEmbeddingDimensionError,
    AIProviderError,
    AITimeoutError,
)
from enterprise_flow_ai_api.ai.models import EmbeddingResponse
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
        instance, "_load_chunks", lambda **kwargs: chunks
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


@pytest.mark.asyncio
async def test_embeds_chunks_sequentially_and_renews_lease(
    service, gateway, identifiers, chunks, claim_token
):
    result = await service.embed_chunk_set(**identifiers)

    assert result.status == "EMBEDDED"
    assert gateway.embed.await_count == len(chunks)
    assert [
        call.args[0].text for call in gateway.embed.await_args_list
    ] == [chunk.content for chunk in chunks]
    assert all(
        call.args[0].task_type.value == "RETRIEVAL_DOCUMENT"
        for call in gateway.embed.await_args_list
    )
    service._renew_claim.assert_called_once_with(
        organization_id=identifiers["organization_id"],
        chunk_set_id=identifiers["chunk_set_id"],
        claim_token=claim_token,
    )
    service._complete.assert_called_once()
    assert len(service._complete.call_args.kwargs["vectors"]) == 3


@pytest.mark.asyncio
async def test_already_embedded_set_returns_without_provider_call(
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

    result = await service.embed_chunk_set(**identifiers)

    assert result is existing
    gateway.embed.assert_not_awaited()
    service._load_chunks.assert_not_called()


@pytest.mark.asyncio
async def test_provider_timeout_marks_attempt_failed(
    service, gateway, identifiers
):
    gateway.embed.side_effect = AITimeoutError("sensitive provider detail")

    with pytest.raises(DocumentEmbeddingProviderFailureError):
        await service.embed_chunk_set(**identifiers)

    service._mark_failed.assert_called_once()
    failure = service._mark_failed.call_args.kwargs
    assert failure["error_code"] == "PROVIDER_TIMEOUT"
    assert failure["error_message"] == (
        "The embedding provider request timed out."
    )
    assert "sensitive" not in failure["error_message"]
    service._complete.assert_not_called()


@pytest.mark.asyncio
async def test_provider_error_marks_attempt_failed(
    service, gateway, identifiers
):
    gateway.embed.side_effect = AIProviderError("private provider response")

    with pytest.raises(DocumentEmbeddingProviderFailureError):
        await service.embed_chunk_set(**identifiers)

    assert service._mark_failed.call_args.kwargs["error_code"] == (
        "PROVIDER_FAILURE"
    )
    service._complete.assert_not_called()


@pytest.mark.asyncio
async def test_wrong_dimensions_marks_attempt_failed(
    service, gateway, identifiers
):
    gateway.embed.return_value = EmbeddingResponse(
        values=tuple(0.1 for _ in range(767)),
        provider="gemini",
        model="gemini-embedding-2",
        dimensions=767,
    )

    with pytest.raises(DocumentEmbeddingProviderFailureError):
        await service.embed_chunk_set(**identifiers)

    assert service._mark_failed.call_args.kwargs["error_code"] == (
        "INVALID_DIMENSIONS"
    )
    service._complete.assert_not_called()


@pytest.mark.asyncio
async def test_non_finite_values_mark_attempt_failed(
    service, gateway, identifiers
):
    gateway.embed.return_value = EmbeddingResponse(
        values=(float("inf"),) + tuple(0.1 for _ in range(767)),
        provider="gemini",
        model="gemini-embedding-2",
        dimensions=768,
    )

    with pytest.raises(DocumentEmbeddingProviderFailureError):
        await service.embed_chunk_set(**identifiers)

    assert service._mark_failed.call_args.kwargs["error_code"] == (
        "INVALID_VECTOR"
    )
    service._complete.assert_not_called()


@pytest.mark.asyncio
async def test_provider_model_must_remain_consistent_within_run(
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
        await service.embed_chunk_set(**identifiers)

    assert service._mark_failed.call_args.kwargs["error_code"] == (
        "INVALID_PROVIDER_RESPONSE"
    )
    service._complete.assert_not_called()


@pytest.mark.asyncio
async def test_empty_chunk_set_is_rejected(service, identifiers, monkeypatch):
    monkeypatch.setattr(service, "_load_chunks", lambda **kwargs: ())

    with pytest.raises(
        DocumentEmbeddingConflictError,
        match="without persisted chunks",
    ):
        await service.embed_chunk_set(**identifiers)

    service._complete.assert_not_called()


def test_non_positive_lease_duration_is_rejected(gateway):
    with pytest.raises(ValueError, match="must be positive"):
        DocumentEmbeddingService(
            session_factory=MagicMock(),
            gateway=gateway,
            lease_duration=timedelta(seconds=0),
        )
