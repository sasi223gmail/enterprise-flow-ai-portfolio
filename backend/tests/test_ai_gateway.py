import asyncio
from types import SimpleNamespace

import anyio
import pytest

from enterprise_flow_ai_api.ai.exceptions import (
    AIConfigurationError,
    AIEmptyResponseError,
    AIProviderError,
    AITimeoutError,
)
from enterprise_flow_ai_api.ai.factory import create_ai_gateway
from enterprise_flow_ai_api.ai.models import AIRequest
from enterprise_flow_ai_api.ai.providers.gemini import GeminiAdapter
from enterprise_flow_ai_api.core.config import Settings


class FakeModels:
    def __init__(self, response=None, error=None, delay=0):
        self.response = response
        self.error = error
        self.delay = delay
        self.arguments = None

    async def generate_content(self, **kwargs):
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
        "enterprise_flow_ai_api.ai.providers.gemini.genai.Client",
        lambda api_key: fake_client,
    )
    return fake_client


def test_factory_creates_gemini_adapter(monkeypatch):
    settings = Settings(_env_file=None, gemini_api_key="test-key")

    gateway = create_ai_gateway(settings)

    assert isinstance(gateway, GeminiAdapter)


def test_factory_rejects_missing_api_key():
    settings = Settings(_env_file=None)

    with pytest.raises(AIConfigurationError):
        create_ai_gateway(settings)


def test_factory_rejects_configured_but_unsupported_provider():
    settings = Settings(
        _env_file=None,
        ai_provider="azure_openai",
        azure_openai_endpoint="https://example.openai.azure.com",
        azure_openai_deployment="test-deployment",
        azure_openai_api_key="test-key",
    )

    with pytest.raises(AIConfigurationError, match="not supported"):
        create_ai_gateway(settings)


def test_gemini_adapter_generates_response(monkeypatch):
    settings = Settings(
        _env_file=None,
        gemini_api_key="test-key",
    )
    models = FakeModels(SimpleNamespace(text="  Investigation summary  "))
    fake_client = install_fake_client(monkeypatch, models)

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
    assert models.arguments["config"].system_instruction == (
        "You are a quality assistant."
    )
    assert models.arguments["config"].max_output_tokens == 1024
    # Gemini 3.5 Flash-Lite ignores custom temperature values.
    assert models.arguments["config"].temperature is None
    assert fake_client.api_key == "test-key"


def test_gemini_adapter_rejects_missing_credentials():
    settings = Settings(_env_file=None)

    with pytest.raises(AIConfigurationError, match="credentials"):
        anyio.run(
            GeminiAdapter(settings).generate,
            AIRequest(prompt="Test prompt"),
        )


def test_gemini_adapter_rejects_empty_response(monkeypatch):
    settings = Settings(_env_file=None, gemini_api_key="test-key")
    models = FakeModels(SimpleNamespace(text=""))
    install_fake_client(monkeypatch, models)

    with pytest.raises(AIEmptyResponseError):
        anyio.run(
            GeminiAdapter(settings).generate,
            AIRequest(prompt="Test prompt"),
        )


def test_gemini_adapter_maps_timeout(monkeypatch):
    settings = Settings(
        _env_file=None,
        gemini_api_key="test-key",
        ai_timeout_seconds=0.01,
    )
    models = FakeModels(SimpleNamespace(text="too late"), delay=0.05)
    install_fake_client(monkeypatch, models)

    with pytest.raises(AITimeoutError):
        anyio.run(
            GeminiAdapter(settings).generate,
            AIRequest(prompt="Test prompt"),
        )


def test_gemini_adapter_maps_unexpected_provider_failure(monkeypatch):
    settings = Settings(_env_file=None, gemini_api_key="test-key")
    models = FakeModels(error=RuntimeError("private provider detail"))
    install_fake_client(monkeypatch, models)

    with pytest.raises(AIProviderError, match="unexpected"):
        anyio.run(
            GeminiAdapter(settings).generate,
            AIRequest(prompt="Test prompt"),
        )
