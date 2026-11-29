"""Application settings, loaded from the repo-root env file and the process environment.

Secrets are `SecretStr` so they never appear in reprs, logs or error messages.
Use `get_settings()` everywhere; never read `os.environ` directly.
"""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import (
    BaseSettings,
    NoDecode,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        # The .env file wins over the shell: stale values exported in a terminal (e.g. an old
        # DATABASE_URL in a shell profile) can't silently override it. Hosts without the
        # file (Render) use their environment variables as before.
        return init_settings, dotenv_settings, env_settings, file_secret_settings

    # Safe default: docs hidden + HSTS on unless APP_ENV explicitly says otherwise.
    app_env: Literal["development", "test", "production"] = "production"
    allowed_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173"]
    # Proxies in front of the app (Render: 1). Used to find the real client for rate limits.
    trusted_proxy_hops: int = Field(default=0, ge=0, le=5)

    health_data_encryption_key: SecretStr | None = None

    groq_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    openrouter_api_key: SecretStr | None = None
    ollama_base_url: str = "http://localhost:11434"

    openaq_api_key: SecretStr | None = None
    waqi_token: SecretStr | None = None
    nasa_firms_map_key: SecretStr | None = None
    data_gov_in_api_key: SecretStr | None = None

    supabase_url: str | None = None
    supabase_anon_key: SecretStr | None = None
    supabase_service_role_key: SecretStr | None = None
    database_url: SecretStr | None = None
    # Token the daily GitHub Actions job sends to POST /internal/daily (unset: route is off).
    daily_job_token: SecretStr | None = None

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip().rstrip("/") for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("allowed_origins")
    @classmethod
    def _no_wildcard(cls, value: list[str]) -> list[str]:
        if "*" in value:
            raise ValueError("ALLOWED_ORIGINS must list exact origins; '*' is not allowed")
        return value

    @field_validator("supabase_url")
    @classmethod
    def _project_url(cls, value: str | None) -> str | None:
        # The dashboard also shows the REST URL (".../rest/v1/"); accept it, keep only the base.
        if value is None:
            return None
        value = value.strip().rstrip("/")
        value = value.removesuffix("/rest/v1").rstrip("/")
        return value or None

    def secret_values(self) -> list[str]:
        """All non-empty secret values, used by the log redaction filter."""
        values: list[str] = []
        for name in type(self).model_fields:
            field_value = getattr(self, name)
            if isinstance(field_value, SecretStr):
                raw = field_value.get_secret_value()
                if len(raw) >= 8:
                    values.append(raw)
        return values


@lru_cache
def get_settings() -> Settings:
    return Settings()
