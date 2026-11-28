"""One OpenAI-style chat completion over httpx (Groq, Gemini and OpenRouter all speak it).

No retries here: on failure the gateway moves on to the next provider instead. Errors are
typed; their messages never include the key, the prompt or the response body.
"""

from dataclasses import dataclass
from typing import Any

import httpx

TIMEOUT = httpx.Timeout(20.0, connect=5.0)


class LlmError(Exception):
    """A provider failed; the gateway falls through to the next one."""


class LlmRateLimited(LlmError):
    """HTTP 429."""


class LlmUnavailable(LlmError):
    """Timeout, connection error or 5xx."""


class LlmBadOutput(LlmError):
    """2xx but no usable text (or another 4xx: bad request, bad key, unknown model)."""


@dataclass(frozen=True)
class ChatResult:
    text: str
    tokens: int


async def chat(
    client: httpx.AsyncClient,
    *,
    base_url: str,
    api_key: str,
    model: str,
    messages: list[dict[str, str]],
    max_tokens: int,
    json_mode: bool = False,
    temperature: float = 0.2,
    extra: dict[str, Any] | None = None,
) -> ChatResult:
    body: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        **(extra or {}),
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    try:
        response = await client.post(
            base_url.rstrip("/") + "/chat/completions",
            json=body,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=TIMEOUT,
        )
    except (httpx.TimeoutException, httpx.TransportError) as exc:
        raise LlmUnavailable(type(exc).__name__) from None
    if response.status_code == 429:
        raise LlmRateLimited("HTTP 429")
    if response.status_code >= 500:
        raise LlmUnavailable(f"HTTP {response.status_code}")
    if response.status_code >= 400:
        raise LlmBadOutput(f"HTTP {response.status_code}")
    try:
        data = response.json()
        text = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError):
        raise LlmBadOutput("unexpected response shape") from None
    if not isinstance(text, str) or not text.strip():
        raise LlmBadOutput("empty answer")
    usage = data.get("usage") if isinstance(data, dict) else None
    tokens = usage.get("total_tokens") if isinstance(usage, dict) else None
    return ChatResult(text=text.strip(), tokens=int(tokens) if isinstance(tokens, int) else 0)
