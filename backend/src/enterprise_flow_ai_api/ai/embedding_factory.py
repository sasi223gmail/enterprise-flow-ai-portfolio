"""Factory for configurable embedding provider adapters."""

from collections.abc import Callable

from enterprise_flow_ai_api.ai.embedding_gateway import EmbeddingGateway
from enterprise_flow_ai_api.ai.exceptions import AIConfigurationError
from enterprise_flow_ai_api.ai.providers.gemini_embeddings import (
    GeminiEmbeddingAdapter,
)
from enterprise_flow_ai_api.core.config import Settings, get_settings

EmbeddingAdapterFactory = Callable[[Settings], EmbeddingGateway]


EMBEDDING_PROVIDER_FACTORIES: dict[str, EmbeddingAdapterFactory] = {
    "gemini": GeminiEmbeddingAdapter,
}


def create_embedding_gateway(
    settings: Settings | None = None,
) -> EmbeddingGateway:
    """Create the configured embedding provider adapter."""

    configured_settings = settings or get_settings()
    provider = configured_settings.ai_embedding_provider.strip().lower()

    adapter_factory = EMBEDDING_PROVIDER_FACTORIES.get(provider)

    if adapter_factory is None:
        raise AIConfigurationError(
            f"The configured embedding provider '{provider}' is not supported."
        )

    if provider == "gemini" and not (
        configured_settings.gemini_api_key.get_secret_value()
    ):
        raise AIConfigurationError(
            "Gemini embedding credentials are missing."
        )

    return adapter_factory(configured_settings)
