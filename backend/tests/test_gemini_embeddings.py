import asyncio
from types import SimpleNamespace

import anyio
import pytest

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
    EmbeddingTaskType,
)
from enterprise_flow_ai_api.ai.providers.gemini_embeddings import (
    GeminiEmbeddingAdapter,
)
from enterprise_flow_ai_api.core.config import Settings


class FakeEmbeddingModels:
    def __init__(self, response=None, error=None, delay=0):
        self.response = response
        self.error = error
        self.delay = delay
        self.arguments = None

    async def embed_content(self, **kwargs):
        self.arguments = kwargs

        if self.delay:
            await asyncio.sleep(self.delay)

        if self.error:
            raise self.error

        return self.response


class FakeAsyncClient:
    def __init__(self, models):
        self.models = models

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        return None


class FakeClient:
    def __init__(self, api_key, models):
        self.api_key = api_key
        self.aio = FakeAsyncClient(models)


def install_fake_client(monkeypatch, models):
    fake_client = FakeClient("test-key", models)

    monkeypatch.setattr(
        "enterprise_flow_ai_api.ai.providers.gemini_embeddings.genai.Client",
        lambda api_key: fake_client,
    )

    return fake_client


def embedding_response(dimensions=768):
    return SimpleNamespace(
        embeddings=[
            SimpleNamespace(values=[0.1] * dimensions),
        ]
    )


def test_gemini_embedding_adapter_generates_document_embedding(monkeypatch):
    settings = Settings(_env_file=None, gemini_api_key="test-key")
    models = FakeEmbeddingModels(embedding_response())
    fake_client = install_fake_client(monkeypatch, models)

    adapter = GeminiEmbeddingAdapter(settings)

    response = anyio.run(
        adapter.embed,
        EmbeddingRequest(
            text="MQT quality specification",
            task_type=EmbeddingTaskType.RETRIEVAL_DOCUMENT,
        ),
    )

    assert response.provider == "gemini"
    assert response.model == "gemini-embedding-2"
    assert response.dimensions == 768
    assert len(response.values) == 768
    assert response.values == (0.1,) * 768
    assert fake_client.api_key == "test-key"

    assert models.arguments["model"] == "gemini-embedding-2"
    assert models.arguments["contents"] == "MQT quality specification"
    assert models.arguments["config"].task_type == "RETRIEVAL_DOCUMENT"
    assert models.arguments["config"].output_dimensionality == 768


def test_gemini_embedding_adapter_supports_query_task(monkeypatch):
    settings = Settings(_env_file=None, gemini_api_key="test-key")
    models = FakeEmbeddingModels(embedding_response())
    install_fake_client(monkeypatch, models)

    anyio.run(
        GeminiEmbeddingAdapter(settings).embed,
        EmbeddingRequest(
            text="Find the batch release criteria",
            task_type=EmbeddingTaskType.RETRIEVAL_QUERY,
        ),
    )

    assert models.arguments["config"].task_type == "RETRIEVAL_QUERY"


def test_gemini_embedding_adapter_rejects_missing_credentials():
    settings = Settings(_env_file=None)

    with pytest.raises(AIConfigurationError, match="credentials"):
        anyio.run(
            GeminiEmbeddingAdapter(settings).embed,
            EmbeddingRequest(
                text="Test document",
                task_type=EmbeddingTaskType.RETRIEVAL_DOCUMENT,
            ),
        )


def test_gemini_embedding_adapter_rejects_empty_input():
    settings = Settings(_env_file=None, gemini_api_key="test-key")

    with pytest.raises(AIEmptyResponseError):
        anyio.run(
            GeminiEmbeddingAdapter(settings).embed,
            EmbeddingRequest(
                text="   ",
                task_type=EmbeddingTaskType.RETRIEVAL_DOCUMENT,
            ),
        )


def test_gemini_embedding_adapter_rejects_wrong_dimension(monkeypatch):
    settings = Settings(_env_file=None, gemini_api_key="test-key")
    models = FakeEmbeddingModels(embedding_response(dimensions=512))
    install_fake_client(monkeypatch, models)

    with pytest.raises(AIEmbeddingDimensionError):
        anyio.run(
            GeminiEmbeddingAdapter(settings).embed,
            EmbeddingRequest(
                text="Test document",
                task_type=EmbeddingTaskType.RETRIEVAL_DOCUMENT,
            ),
        )


def test_gemini_embedding_adapter_rejects_missing_vector(monkeypatch):
    settings = Settings(_env_file=None, gemini_api_key="test-key")
    models = FakeEmbeddingModels(
        SimpleNamespace(embeddings=[SimpleNamespace(values=[])])
    )
    install_fake_client(monkeypatch, models)

    with pytest.raises(AIEmbeddingError):
        anyio.run(
            GeminiEmbeddingAdapter(settings).embed,
            EmbeddingRequest(
                text="Test document",
                task_type=EmbeddingTaskType.RETRIEVAL_DOCUMENT,
            ),
        )


def test_gemini_embedding_adapter_rejects_non_finite_values(monkeypatch):
    settings = Settings(_env_file=None, gemini_api_key="test-key")
    models = FakeEmbeddingModels(
        SimpleNamespace(
            embeddings=[SimpleNamespace(values=[float("nan")] * 768)]
        )
    )
    install_fake_client(monkeypatch, models)

    with pytest.raises(AIEmbeddingError, match="numeric"):
        anyio.run(
            GeminiEmbeddingAdapter(settings).embed,
            EmbeddingRequest(
                text="Test document",
                task_type=EmbeddingTaskType.RETRIEVAL_DOCUMENT,
            ),
        )


def test_gemini_embedding_adapter_rejects_unexpected_result_count(monkeypatch):
    settings = Settings(_env_file=None, gemini_api_key="test-key")
    models = FakeEmbeddingModels(SimpleNamespace(embeddings=[]))
    install_fake_client(monkeypatch, models)

    with pytest.raises(AIEmbeddingError, match="result count"):
        anyio.run(
            GeminiEmbeddingAdapter(settings).embed,
            EmbeddingRequest(
                text="Test document",
                task_type=EmbeddingTaskType.RETRIEVAL_DOCUMENT,
            ),
        )


def test_gemini_embedding_adapter_maps_timeout(monkeypatch):
    settings = Settings(
        _env_file=None,
        gemini_api_key="test-key",
        ai_timeout_seconds=1,
    )
    models = FakeEmbeddingModels(embedding_response(), delay=1.1)
    install_fake_client(monkeypatch, models)

    with pytest.raises(AITimeoutError):
        anyio.run(
            GeminiEmbeddingAdapter(settings).embed,
            EmbeddingRequest(
                text="Test document",
                task_type=EmbeddingTaskType.RETRIEVAL_DOCUMENT,
            ),
        )


def test_gemini_embedding_adapter_maps_unexpected_provider_failure(monkeypatch):
    settings = Settings(_env_file=None, gemini_api_key="test-key")
    models = FakeEmbeddingModels(error=RuntimeError("private provider detail"))
    install_fake_client(monkeypatch, models)

    with pytest.raises(AIProviderError, match="unexpected"):
        anyio.run(
            GeminiEmbeddingAdapter(settings).embed,
            EmbeddingRequest(
                text="Test document",
                task_type=EmbeddingTaskType.RETRIEVAL_DOCUMENT,
            ),
        )
