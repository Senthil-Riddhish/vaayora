"""Pick a model for a task, call it, fall through on failure, and keep the hard rules:

- At most 2 AI calls (attempts, including failed ones) per user message: `CallBudget`.
- `health_answer` only ever uses providers marked `health_allowed` (Groq). Checked when the
  config loads and again here, before every call.
- Providers not cleared for health data (Gemini free tier, OpenRouter) only ever receive
  `untrusted_messages`: a version the caller built without the user's own words. If the
  caller passes none, those providers are skipped (fail safe).
- A model is skipped without spending the budget when it has no key, is out of quota or its
  circuit is open. Returns None when nothing answered: the caller uses a template.
"""

import logging
from dataclasses import dataclass, field

import httpx

from app.llm.circuit import CircuitBreaker
from app.llm.client import LlmError, chat
from app.llm.config import LlmConfig, Role
from app.llm.quota import QuotaTracker

logger = logging.getLogger(__name__)

MAX_CALLS_PER_MESSAGE = 2


@dataclass
class CallBudget:
    """One per user message."""

    remaining: int = MAX_CALLS_PER_MESSAGE
    calls: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class GatewayResult:
    text: str
    model: str
    provider: str


@dataclass
class Gateway:
    config: LlmConfig
    keys: dict[str, str | None]  # key_setting name -> secret value
    client: httpx.AsyncClient
    quota: QuotaTracker
    circuit: CircuitBreaker = field(default_factory=CircuitBreaker)

    def _usable(self, model: str, role: Role) -> bool:
        provider = self.config.provider_of(model)
        if role == "health_answer" and not provider.health_allowed:
            return False  # defence in depth; the config loader already rejects this
        return bool(self.keys.get(provider.key_setting)) and not self.circuit.is_open(model)

    async def complete(
        self,
        role: Role,
        messages: list[dict[str, str]],
        budget: CallBudget,
        *,
        json_mode: bool = False,
        untrusted_messages: list[dict[str, str]] | None = None,
    ) -> GatewayResult | None:
        for name in self.config.roles.get(role, []):
            if budget.remaining <= 0:
                return None
            provider = self.config.provider_of(name)
            outgoing = messages if provider.health_allowed else untrusted_messages
            if outgoing is None:
                continue  # no sanitised version: never send the user's words there
            if not self._usable(name, role) or not await self.quota.allow(name):
                continue
            model = self.config.models[name]
            key = self.keys.get(provider.key_setting) or ""
            budget.remaining -= 1
            budget.calls.append(name)
            try:
                result = await chat(
                    self.client,
                    base_url=str(provider.base_url),
                    api_key=key,
                    model=model.id,
                    messages=outgoing,
                    max_tokens=model.max_tokens,
                    json_mode=json_mode,
                    extra=model.extra,
                )
            except LlmError as exc:
                # Logged without prompt, answer or key: only which model failed and how.
                logger.warning("llm %s failed for %s: %s", name, role, type(exc).__name__)
                await self.quota.record(name, 0)
                # Any failure counts: a wrong model id or key would otherwise fail every time.
                self.circuit.record_failure(name)
                continue
            self.circuit.record_success(name)
            await self.quota.record(name, result.tokens)
            return GatewayResult(text=result.text, model=name, provider=model.provider)
        return None
