from typing import Protocol

from enterprise_flow_ai_api.ai.models import AIRequest, AIResponse


class AIGateway(Protocol):
    """Provider-neutral interface for text generation."""

    async def generate(self, request: AIRequest) -> AIResponse:
        """Generate a text response from an AI provider."""
        ...
