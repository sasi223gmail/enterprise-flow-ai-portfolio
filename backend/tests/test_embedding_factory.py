"""Tests for configurable embedding provider selection."""

import pytest

from enterprise_flow_ai_api.ai.embedding_factory import (
    create_embedding_gateway,
)
from enterprise_flow_ai_api.ai.exceptions import AIConfigurationError
from enterprise_flow_ai_api.ai.providers.gemini_embeddings import (
    GeminiEmbeddingAdapter,
)
from enterprise_flow_ai_api.core.config import Settings


def test_factory_creates_configured_gemini_embedding_adapter():
    settings = Settings(
        _env_file=None,
        ai_embedding_provider="gemini",
        ai_embedding_model="gemini-embedding-2",
        ai_embedding_dimensions=768,
        gemini_api_key="test-key",
    )

    gateway = create_embedding_gateway(settings)

    assert isinstance(gateway, GeminiEmbeddingAdapter)


def test_factory_rejects_missing_gemini_credentials():
    settings = Settings(
        _env_file=None,
        ai_embedding_provider="gemini",
    )

    with pytest.raises(
        AIConfigurationError,
        match="credentials",
    ):
        create_embedding_gateway(settings)


def test_factory_rejects_unsupported_embedding_provider():
    settings = Settings(
        _env_file=None,
        ai_embedding_provider="unsupported_provider",
    )

    with pytest.raises(
        AIConfigurationError,
        match="not supported",
    ):
        create_embedding_gateway(settings)


def test_embedding_provider_is_independent_of_text_provider():
    settings = Settings(
        _env_file=None,
        ai_provider="azure_openai",
        ai_embedding_provider="gemini",
        gemini_api_key="test-key",
    )

    gateway = create_embedding_gateway(settings)

    assert isinstance(gateway, GeminiEmbeddingAdapter)
