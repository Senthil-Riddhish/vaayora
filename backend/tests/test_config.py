from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import Settings


def make(**overrides: object) -> Settings:
    return Settings(_env_file=None, **overrides)  # type: ignore[call-arg, arg-type]


def test_defaults_without_env_file() -> None:
    settings = make()
    assert settings.app_env == "production"
    assert settings.allowed_origins == ["http://localhost:5173"]
    assert settings.groq_api_key is None


def test_origins_parsed_from_comma_string(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ALLOWED_ORIGINS", "http://localhost:5173/, https://vaayora.app")
    assert make().allowed_origins == ["http://localhost:5173", "https://vaayora.app"]


def test_wildcard_origin_rejected() -> None:
    with pytest.raises(ValidationError):
        make(allowed_origins=["*"])


def test_secrets_hidden_in_repr() -> None:
    settings = make(groq_api_key="gsk_super_secret_value_999")
    assert "gsk_super_secret_value_999" not in repr(settings)
    assert "gsk_super_secret_value_999" not in str(settings.model_dump())


def test_secret_values_lists_only_real_secrets() -> None:
    settings = make(groq_api_key="gsk_super_secret_value_999", waqi_token="short")
    assert settings.secret_values() == ["gsk_super_secret_value_999"]


@pytest.mark.parametrize(
    "raw",
    [
        "https://abc.supabase.co",
        "https://abc.supabase.co/",
        "https://abc.supabase.co/rest/v1/",
        " https://abc.supabase.co/rest/v1 ",
    ],
)
def test_supabase_url_keeps_only_the_project_base(raw: str) -> None:
    # The dashboard's REST URL must not break login checks (keys live under /auth/v1).
    assert make(supabase_url=raw).supabase_url == "https://abc.supabase.co"


def test_blank_supabase_url_is_unset() -> None:
    assert make(supabase_url=" / ").supabase_url is None


def test_settings_file_wins_over_stale_shell_values(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    settings_file = tmp_path / "settings.txt"
    settings_file.write_text("SUPABASE_URL=https://right.supabase.co\n", encoding="utf-8")
    monkeypatch.setenv("SUPABASE_URL", "https://stale.supabase.co")
    monkeypatch.setenv("APP_ENV", "test")  # not in the file: the environment still applies
    settings = Settings(_env_file=settings_file)  # type: ignore[call-arg]
    assert settings.supabase_url == "https://right.supabase.co"
    assert settings.app_env == "test"
