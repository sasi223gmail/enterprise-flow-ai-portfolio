import pytest
from pydantic import ValidationError

from enterprise_flow_ai_api.core.config import Settings, get_settings


def test_default_settings(monkeypatch) -> None:
    # CI may provide a database password for integration tests; isolate this
    # test so it continues to verify application defaults independently.
    monkeypatch.delenv("EF_APP_PASSWORD", raising=False)
    settings = Settings(_env_file=None)

    assert settings.app_name == "EnterpriseFlow AI API"
    assert settings.app_version == "0.1.0"
    assert settings.environment == "development"
    assert settings.api_v1_prefix == "/api/v1"
    assert settings.database_password.get_secret_value() == ""
    assert settings.entra_tenant_id == ""
    assert settings.entra_client_id == ""
    assert settings.entra_client_secret.get_secret_value() == ""
    assert settings.entra_redirect_uri == "http://localhost:8000/api/v1/auth/callback"
    assert settings.entra_scopes == "openid profile email"
    assert settings.entra_authority == ""
    assert settings.entra_is_configured is False
    assert settings.frontend_app_url == "/"


def test_get_settings_returns_cached_instance() -> None:
    first = get_settings()
    second = get_settings()

    assert first is second


def test_entra_settings_load_from_environment(monkeypatch) -> None:
    monkeypatch.setenv("ENTRA_TENANT_ID", "test-tenant-id")
    monkeypatch.setenv("ENTRA_CLIENT_ID", "test-client-id")
    monkeypatch.setenv("ENTRA_CLIENT_SECRET", "test-secret")

    settings = Settings(_env_file=None)

    assert settings.entra_tenant_id == "test-tenant-id"
    assert settings.entra_client_id == "test-client-id"
    assert settings.entra_client_secret.get_secret_value() == "test-secret"
    assert (
        settings.entra_authority
        == "https://login.microsoftonline.com/test-tenant-id/v2.0"
    )
    assert settings.entra_is_configured is True


def test_entra_client_secret_is_masked_in_repr(monkeypatch) -> None:
    monkeypatch.setenv("ENTRA_TENANT_ID", "test-tenant-id")
    monkeypatch.setenv("ENTRA_CLIENT_ID", "test-client-id")
    monkeypatch.setenv("ENTRA_CLIENT_SECRET", "do-not-display-this")

    settings = Settings(_env_file=None)

    assert "do-not-display-this" not in repr(settings)


def test_default_session_lifetime_settings() -> None:
    settings = Settings(_env_file=None)

    assert settings.session_idle_timeout_minutes == 15
    assert settings.session_absolute_timeout_hours == 8


def test_session_lifetime_settings_load_from_environment(monkeypatch) -> None:
    monkeypatch.setenv("SESSION_IDLE_TIMEOUT_MINUTES", "20")
    monkeypatch.setenv("SESSION_ABSOLUTE_TIMEOUT_HOURS", "10")

    settings = Settings(_env_file=None)

    assert settings.session_idle_timeout_minutes == 20
    assert settings.session_absolute_timeout_hours == 10


def test_frontend_app_url_loads_from_environment(monkeypatch) -> None:
    monkeypatch.setenv("FRONTEND_APP_URL", "http://localhost:5173/")

    settings = Settings(_env_file=None)

    assert settings.frontend_app_url == "http://localhost:5173/"


def test_default_ai_settings() -> None:
    settings = Settings(_env_file=None)

    assert settings.ai_provider == "gemini"
    assert settings.ai_model == "gemini-3.5-flash-lite"
    assert settings.ai_timeout_seconds == 30
    assert settings.ai_max_output_tokens == 1024
    assert settings.gemini_api_key.get_secret_value() == ""
    assert settings.ai_is_configured is False


def test_ai_settings_load_from_environment(monkeypatch) -> None:
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("AI_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setenv("AI_TIMEOUT_SECONDS", "45")
    monkeypatch.setenv("AI_MAX_OUTPUT_TOKENS", "2048")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")

    settings = Settings(_env_file=None)

    assert settings.ai_provider == "gemini"
    assert settings.ai_model == "gemini-3.5-flash-lite"
    assert settings.ai_timeout_seconds == 45
    assert settings.ai_max_output_tokens == 2048
    assert settings.gemini_api_key.get_secret_value() == "test-gemini-key"
    assert settings.ai_is_configured is True


def test_azure_openai_configuration_is_detected_but_not_implied_supported() -> None:
    settings = Settings(
        _env_file=None,
        ai_provider="azure_openai",
        azure_openai_endpoint="https://example.openai.azure.com",
        azure_openai_deployment="test-deployment",
        azure_openai_api_key="test-key",
    )

    assert settings.azure_openai_is_configured is True
    assert settings.ai_is_configured is True


def test_invalid_ai_provider_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, ai_provider="unsupported")


def test_gemini_api_key_is_masked_in_repr(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "do-not-display-this")

    settings = Settings(_env_file=None)

    assert "do-not-display-this" not in repr(settings)

def test_default_embedding_settings():
    settings = Settings(_env_file=None)

    assert settings.ai_embedding_provider == "gemini"
    assert settings.ai_embedding_model == "gemini-embedding-2"
    assert settings.ai_embedding_dimensions == 768


def test_embedding_settings_load_from_environment(monkeypatch):
    monkeypatch.setenv("AI_EMBEDDING_PROVIDER", "gemini")
    monkeypatch.setenv("AI_EMBEDDING_MODEL", "gemini-embedding-2")
    monkeypatch.setenv("AI_EMBEDDING_DIMENSIONS", "768")

    settings = Settings(_env_file=None)

    assert settings.ai_embedding_provider == "gemini"
    assert settings.ai_embedding_model == "gemini-embedding-2"
    assert settings.ai_embedding_dimensions == 768
