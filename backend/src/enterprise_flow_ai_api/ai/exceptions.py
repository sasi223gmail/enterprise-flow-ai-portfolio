class AIError(Exception):
    """Base exception for AI gateway failures."""


class AIConfigurationError(AIError):
    """AI provider configuration is missing or unsupported."""


class AIProviderError(AIError):
    """The configured AI provider failed to generate a response."""


class AITimeoutError(AIError):
    """The AI provider exceeded the configured timeout."""


class AIEmptyResponseError(AIError):
    """The AI provider returned no usable text."""

class AIEmbeddingError(AIError):
    """The embedding provider returned an unusable result."""


class AIEmbeddingDimensionError(AIEmbeddingError):
    """The embedding dimension differs from the configured dimension."""
