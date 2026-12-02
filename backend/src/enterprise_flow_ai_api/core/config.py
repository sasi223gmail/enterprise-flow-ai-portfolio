from functools import lru_cache
from pathlib import Path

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
