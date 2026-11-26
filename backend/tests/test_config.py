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
