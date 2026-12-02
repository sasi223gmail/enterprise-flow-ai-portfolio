from enterprise_flow_ai_api.ai.exceptions import AIConfigurationError
from enterprise_flow_ai_api.ai.gateway import AIGateway
from enterprise_flow_ai_api.ai.providers.gemini import GeminiAdapter
from enterprise_flow_ai_api.core.config import Settings, get_settings


def create_ai_gateway(settings: Settings | None = None) -> AIGateway:
    """Create the configured AI provider adapter."""

    configured_settings = settings or get_settings()

    if not configured_settings.ai_is_configured:
        raise AIConfigurationError(
            "The configured AI provider is not ready."
        )

    if configured_settings.ai_provider == "gemini":
        return GeminiAdapter(configured_settings)

    raise AIConfigurationError(
        "The configured AI provider is not supported yet."
    )
