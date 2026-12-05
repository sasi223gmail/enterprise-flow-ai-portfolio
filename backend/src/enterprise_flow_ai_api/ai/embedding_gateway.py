from typing import Protocol

from enterprise_flow_ai_api.ai.models import (
    EmbeddingRequest,
    EmbeddingResponse,
)


class EmbeddingGateway(Protocol):
    """Provider-neutral interface for text embeddings."""

    async def embed(self, request: EmbeddingRequest) -> EmbeddingResponse:
        """Generate an embedding for the supplied text."""
        ...
