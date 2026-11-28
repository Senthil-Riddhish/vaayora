"""Load and validate llm/providers.yaml. Fails at start-up if the health rule is broken."""

from functools import lru_cache
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

Role = Literal["route", "answer", "health_answer"]

PROVIDERS_FILE = Path(__file__).with_name("providers.yaml")
KEY_SETTINGS = frozenset({"groq_api_key", "gemini_api_key", "openrouter_api_key"})


class ProviderConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_url: HttpUrl
    key_setting: str
    health_allowed: bool
    day_resets_in: str

    @model_validator(mode="after")
    def _check(self) -> "ProviderConfig":
        if self.key_setting not in KEY_SETTINGS:
            raise ValueError(f"unknown key_setting {self.key_setting!r}")
        try:
            ZoneInfo(self.day_resets_in)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError(f"unknown time zone {self.day_resets_in!r}") from None
        return self


class ModelConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str
    id: str = Field(min_length=1)
    requests_per_minute: int = Field(gt=0)
    requests_per_day: int = Field(gt=0)
    tokens_per_day: int = Field(gt=0)
    max_tokens: int = Field(gt=0, le=4000)
    extra: dict[str, Any] = {}


class LlmConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    providers: dict[str, ProviderConfig]
    models: dict[str, ModelConfig]
    roles: dict[Role, list[str]]

    @model_validator(mode="after")
    def _check(self) -> "LlmConfig":
        for name, model in self.models.items():
            if model.provider not in self.providers:
                raise ValueError(f"model {name!r}: unknown provider {model.provider!r}")
        for role, names in self.roles.items():
            for name in names:
                if name not in self.models:
                    raise ValueError(f"role {role!r}: unknown model {name!r}")
        # Non-negotiable rule: health prompts never reach Gemini (free tier) or OpenRouter.
        for name in self.roles.get("health_answer", []):
            provider = self.providers[self.models[name].provider]
            if not provider.health_allowed:
                raise ValueError(f"health_answer may not use {name!r} (health not allowed)")
        return self

    def provider_of(self, model_name: str) -> ProviderConfig:
        return self.providers[self.models[model_name].provider]


def parse(text: str) -> LlmConfig:
    return LlmConfig.model_validate(yaml.safe_load(text))


@lru_cache
def load(path: Path = PROVIDERS_FILE) -> LlmConfig:
    return parse(path.read_text(encoding="utf-8"))
