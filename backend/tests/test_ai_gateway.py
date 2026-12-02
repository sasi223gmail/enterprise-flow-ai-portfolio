from types import SimpleNamespace

import anyio
import pytest

from enterprise_flow_ai_api.ai.exceptions import (
    AIConfigurationError,
    AIEmptyResponseError,
)
from enterprise_flow_ai_api.ai.factory import create_ai_gateway
from enterprise_flow_ai_api.ai.models import AIRequest
from enterprise_flow_ai_api.ai.providers.gemini import GeminiAdapter
from enterprise_flow_ai_api.core.config import Settings


class FakeModels:
    def __init__(self, response):
        self.response = response
        self.arguments = None

    async def generate_content(self, **kwargs):
        self.arguments = kwargs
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


def test_factory_creates_gemini_adapter(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    settings = Settings(_env_file=None)
    gateway = create_ai_gateway(settings)

    assert isinstance(gateway, GeminiAdapter)


def test_factory_rejects_missing_api_key():
    settings = Settings(_env_file=None)

    with pytest.raises(AIConfigurationError):
        create_ai_gateway(settings)


def test_gemini_adapter_generates_response(monkeypatch):
    settings = Settings(
        _env_file=None,
        gemini_api_key="test-key",
    )

    models = FakeModels(SimpleNamespace(text="  Investigation summary  "))
    fake_client = FakeClient("test-key", models)

    monkeypatch.setattr(
        "enterprise_flow_ai_api.ai.providers.gemini.genai.Client",
        lambda api_key: fake_client,
    )

    adapter = GeminiAdapter(settings)

    response = anyio.run(
        adapter.generate,
        AIRequest(
            prompt="Summarize this quality sample.",
            system_instruction="You are a quality assistant.",
        ),
    )

    assert response.text == "Investigation summary"
    assert response.provider == "gemini"
    assert response.model == settings.ai_model
    assert models.arguments["model"] == settings.ai_model
    assert models.arguments["contents"] == "Summarize this quality sample."
    assert models.arguments["config"].max_output_tokens == 1024
    assert fake_client.api_key == "test-key"


def test_gemini_adapter_rejects_empty_response(monkeypatch):
    settings = Settings(
        _env_file=None,
        gemini_api_key="test-key",
    )

    models = FakeModels(SimpleNamespace(text=""))
    fake_client = FakeClient("test-key", models)

    monkeypatch.setattr(
        "enterprise_flow_ai_api.ai.providers.gemini.genai.Client",
        lambda api_key: fake_client,
    )

    adapter = GeminiAdapter(settings)

    with pytest.raises(AIEmptyResponseError):
        anyio.run(
            adapter.generate,
            AIRequest(prompt="Test prompt"),
        )
