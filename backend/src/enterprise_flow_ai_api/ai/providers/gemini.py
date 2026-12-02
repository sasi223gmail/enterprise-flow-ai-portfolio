import asyncio

from google import genai
from google.genai import errors, types

from enterprise_flow_ai_api.ai.exceptions import (
    AIConfigurationError,
    AIEmptyResponseError,
    AIProviderError,
    AITimeoutError,
)
from enterprise_flow_ai_api.ai.models import AIRequest, AIResponse
from enterprise_flow_ai_api.core.config import Settings


class GeminiAdapter:
    """Gemini implementation of the provider-neutral AI gateway."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def generate(self, request: AIRequest) -> AIResponse:
        api_key = self._settings.gemini_api_key.get_secret_value()

        if not api_key:
            raise AIConfigurationError("Gemini API credentials are missing.")

        try:
            client = genai.Client(api_key=api_key)
            config = types.GenerateContentConfig(
                system_instruction=request.system_instruction,
                max_output_tokens=self._settings.ai_max_output_tokens,
            )

            async with client.aio as async_client:
                response = await asyncio.wait_for(
                    async_client.models.generate_content(
                        model=self._settings.ai_model,
                        contents=request.prompt,
                        config=config,
                    ),
                    timeout=self._settings.ai_timeout_seconds,
                )

            text = response.text

            if not text or not text.strip():
                raise AIEmptyResponseError(
                    "The AI provider returned an empty response."
                )

            return AIResponse(
                text=text.strip(),
                provider="gemini",
                model=self._settings.ai_model,
            )

        except TimeoutError as exc:
            raise AITimeoutError(
                "The AI provider request timed out."
            ) from exc

        except errors.APIError as exc:
            raise AIProviderError(
                "The AI provider could not complete the request."
            ) from exc

        except (
            AIEmptyResponseError,
            AIConfigurationError,
            AITimeoutError,
            AIProviderError,
        ):
            raise

        except Exception as exc:
            raise AIProviderError(
                "An unexpected AI provider error occurred."
            ) from exc
