from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[4]


class Settings(BaseSettings):
    """Central application configuration."""

    app_name: str = "EnterpriseFlow AI API"
    app_version: str = "0.1.0"
    environment: str = "development"
    api_v1_prefix: str = "/api/v1"
    # Microsoft Entra ID — workforce OIDC configuration
    entra_tenant_id: str = ""
    entra_client_id: str = ""
    frontend_app_url: str = "/"

    entra_client_secret: SecretStr = Field(
        default=SecretStr(""),
        validation_alias="ENTRA_CLIENT_SECRET",
    )

    entra_redirect_uri: str = "http://localhost:8000/api/v1/auth/callback"
    entra_scopes: str = "openid profile email"
    oidc_encryption_key: SecretStr = Field(
        default=SecretStr(""),
        validation_alias="OIDC_ENCRYPTION_KEY",
    )

    # AI model provider configuration
    ai_provider: Literal["gemini", "azure_openai"] = "gemini"
    ai_model: str = "gemini-3.5-flash-lite"

    ai_timeout_seconds: int = Field(default=30, gt=0)
    ai_max_output_tokens: int = Field(default=1024, gt=0)
    ai_temperature: float = Field(default=0.2, ge=0.0, le=2.0)

    # Gemini configuration
    gemini_api_key: SecretStr = Field(
        default=SecretStr(""),
        validation_alias="GEMINI_API_KEY",
    )

    # Azure OpenAI configuration — reserved for a future adapter
    azure_openai_endpoint: str = ""
    azure_openai_deployment: str = ""
    azure_openai_api_version: str = "2024-10-21"
    azure_openai_api_key: SecretStr = Field(
        default=SecretStr(""),
        validation_alias="AZURE_OPENAI_API_KEY",
    )

    @property
    def ai_is_configured(self) -> bool:
        if self.ai_provider == "gemini":
            return bool(self.gemini_api_key.get_secret_value())

        if self.ai_provider == "azure_openai":
            return bool(
                self.azure_openai_endpoint
                and self.azure_openai_deployment
                and self.azure_openai_api_key.get_secret_value()
            )

        return False    

    @property
    def azure_openai_is_configured(self) -> bool:
        """Check whether Azure OpenAI connection settings are present."""
        return bool(
            self.azure_openai_endpoint
            and self.azure_openai_deployment
            and self.azure_openai_api_key.get_secret_value()
        )    

    @property
    def entra_authority(self) -> str:
        """Return the tenant-specific Microsoft Entra OIDC authority."""
        if not self.entra_tenant_id:
            return ""
        return f"https://login.microsoftonline.com/{self.entra_tenant_id}/v2.0"

    @property
    def entra_is_configured(self) -> bool:
        """Check whether the required Entra application settings exist."""
        return bool(
            self.entra_tenant_id
            and self.entra_client_id
            and self.entra_client_secret.get_secret_value()
        )

    @property
    def llm_is_configured(self) -> bool:
        """Return whether the selected LLM provider has its credentials."""
        if self.llm_provider == "gemini":
            return bool(self.gemini_api_key.get_secret_value())
        return False

    session_idle_timeout_minutes: int = Field(default=15, gt=0)
    session_absolute_timeout_hours: int = Field(default=8, gt=0)
    database_host: str = "127.0.0.1"
    database_port: int = 5433
    database_name: str = "enterpriseflow_portfolio_db"
    database_testdb_name: str = "enterpriseflow_portfolio_test_db"
    database_user: str = "ef_portfolio_app_user"

    database_password: SecretStr = Field(
        default=SecretStr(""),
        validation_alias="EF_APP_PASSWORD",
    )

    migration_user: str = "ef_portfolio_migration_user"

    migration_password: SecretStr = Field(
        default=SecretStr(""),
        validation_alias="EF_MIGRATION_PASSWORD",
    )

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Return a cached application settings instance."""
    return Settings()
