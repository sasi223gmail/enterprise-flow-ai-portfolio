import asyncio
import math

from google import genai
from google.genai import errors, types

from enterprise_flow_ai_api.ai.exceptions import (
    AIConfigurationError,
    AIEmbeddingDimensionError,
    AIEmbeddingError,
    AIEmptyResponseError,
    AIProviderError,
    AITimeoutError,
)
from enterprise_flow_ai_api.ai.models import (
    EmbeddingRequest,
    EmbeddingResponse,
)
from enterprise_flow_ai_api.core.config import Settings


class GeminiEmbeddingAdapter:
    """Gemini implementation of the provider-neutral embedding gateway."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def embed(self, request: EmbeddingRequest) -> EmbeddingResponse:
        api_key = self._settings.gemini_api_key.get_secret_value()

        if not api_key:
            raise AIConfigurationError("Gemini API credentials are missing.")

        text = request.text.strip()

        if not text:
            raise AIEmptyResponseError("Embedding input cannot be empty.")

        try:
            client = genai.Client(api_key=api_key)

            config = types.EmbedContentConfig(
                task_type=request.task_type.value,
                output_dimensionality=self._settings.ai_embedding_dimensions,
            )

            async with client.aio as async_client:
                response = await asyncio.wait_for(
                    async_client.models.embed_content(
                        model=self._settings.ai_embedding_model,
                        contents=text,
                        config=config,
                    ),
                    timeout=self._settings.ai_timeout_seconds,
                )

            embeddings = response.embeddings or []

            if len(embeddings) != 1:
                raise AIEmbeddingError(
                    "The embedding provider returned an unexpected result count."
                )

            raw_values = embeddings[0].values

            if not raw_values:
                raise AIEmbeddingError(
                    "The embedding provider returned no vector values."
                )

            if len(raw_values) != self._settings.ai_embedding_dimensions:
                raise AIEmbeddingDimensionError(
                    "The embedding provider returned an unexpected vector dimension."
                )

            values = tuple(float(value) for value in raw_values)

            if not all(math.isfinite(value) for value in values):
                raise AIEmbeddingError(
                    "The embedding provider returned invalid numeric values."
                )

            return EmbeddingResponse(
                values=values,
                provider="gemini",
                model=self._settings.ai_embedding_model,
                dimensions=len(values),
            )

        except TimeoutError as exc:
            raise AITimeoutError(
                "The embedding provider request timed out."
            ) from exc

        except errors.APIError as exc:
            raise AIProviderError(
                "The embedding provider could not complete the request."
            ) from exc

        except (
            AIConfigurationError,
            AIEmptyResponseError,
            AIEmbeddingError,
            AITimeoutError,
            AIProviderError,
        ):
            raise

        except Exception as exc:
            raise AIProviderError(
                "An unexpected embedding provider error occurred."
            ) from exc
