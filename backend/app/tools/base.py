"""Shared HTTP plumbing for tools: timeouts, retry with backoff, typed errors.

Retries happen only on timeouts, connection errors, 429 and 5xx. Any other failure raises
`ToolError` immediately. Callers catch `ToolError` and fall back.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

import httpx

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = httpx.Timeout(10.0, connect=5.0)


class ToolError(Exception):
    """A data source failed or returned unusable data."""

    def __init__(self, tool: str, reason: str) -> None:
        super().__init__(f"{tool}: {reason}")
        self.tool = tool
        self.reason = reason


class ToolUnavailable(ToolError):
    """Transient failure (timeout, 429, 5xx) that persisted after retries."""


@dataclass(frozen=True)
class RetryPolicy:
    attempts: int = 3
    base_delay_s: float = 0.5
    sleep: Callable[[float], Awaitable[None]] = field(default=asyncio.sleep)


DEFAULT_RETRY = RetryPolicy()


async def get_json(
    client: httpx.AsyncClient,
    tool: str,
    url: str,
    *,
    params: Mapping[str, str | int | float] | None = None,
    headers: Mapping[str, str] | None = None,
    retry: RetryPolicy = DEFAULT_RETRY,
) -> Any:
    last_reason = "no attempt made"
    for attempt in range(1, retry.attempts + 1):
        try:
            response = await client.get(
                url, params=params, headers=headers, timeout=DEFAULT_TIMEOUT
            )
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            last_reason = type(exc).__name__
        else:
            status = response.status_code
            if status == 429 or status >= 500:
                last_reason = f"HTTP {status}"
            elif status >= 400:
                raise ToolError(tool, f"HTTP {status}")
            else:
                try:
                    return response.json()
                except ValueError as exc:
                    raise ToolError(tool, "invalid JSON") from exc
        if attempt < retry.attempts:
            await retry.sleep(retry.base_delay_s * 2 ** (attempt - 1))
    logger.warning("%s unavailable after %d attempts: %s", tool, retry.attempts, last_reason)
    raise ToolUnavailable(tool, last_reason)
