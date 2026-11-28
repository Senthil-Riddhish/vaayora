"""Per-model quota guard: skip a model BEFORE it hits its free-tier limit.

- Requests per minute: in memory (per process).
- Requests and tokens per day: in memory, seeded from and written through to Supabase
  (`llm_usage`) so a restart or a second process doesn't forget the day's use. The database is
  best effort: if it fails, the in-memory counts still protect the quota.
- "Day" is the provider's own day (Gemini resets at 00:00 Pacific, the others at 00:00 UTC).
"""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import asyncpg

from app.llm.config import LlmConfig
from app.ratelimit import RateLimiter

logger = logging.getLogger(__name__)

# Rough upper bound for one answer, so a call is skipped when the day's tokens are nearly gone.
TOKENS_PER_CALL_ESTIMATE = 2500


@dataclass
class _Day:
    day: date
    requests: int = 0
    tokens: int = 0
    seeded: bool = False


@dataclass
class QuotaTracker:
    config: LlmConfig
    pool: asyncpg.Pool | None = None
    now: Callable[[], datetime] = lambda: datetime.now(UTC)
    monotonic: Callable[[], float] = time.monotonic
    _minute: dict[str, RateLimiter] = field(default_factory=dict)
    _days: dict[str, _Day] = field(default_factory=dict)

    def _today(self, model: str) -> date:
        zone = ZoneInfo(self.config.provider_of(model).day_resets_in)
        return self.now().astimezone(zone).date()

    async def _day(self, model: str) -> _Day:
        today = self._today(model)
        current = self._days.get(model)
        if current is None or current.day != today:
            current = _Day(day=today)
            self._days[model] = current
        if not current.seeded and self.pool is not None:
            current.seeded = True
            try:
                row = await self.pool.fetchrow(
                    "select requests, tokens from public.llm_usage where model = $1 and day = $2",
                    model,
                    today,
                )
            except Exception as exc:  # optional store
                logger.warning("llm_usage read skipped: %s", type(exc).__name__)
            else:
                if row is not None:
                    current.requests = max(current.requests, int(row["requests"]))
                    current.tokens = max(current.tokens, int(row["tokens"]))
        return current

    async def used_share(self, model: str) -> float:
        """Share of today's request quota already used (0..1), without reserving anything."""
        limits = self.config.models[model]
        day = await self._day(model)
        return day.requests / limits.requests_per_day

    async def allow(self, model: str) -> bool:
        """True if one more call fits; reserves the minute slot and the day's request when it
        does (no await between the check and the reservation, so concurrent requests can't
        all pass before any is counted)."""
        limits = self.config.models[model]
        day = await self._day(model)
        if day.requests + 1 > limits.requests_per_day:
            return False
        if day.tokens + TOKENS_PER_CALL_ESTIMATE > limits.tokens_per_day:
            return False
        minute = self._minute.get(model)
        if minute is None:
            minute = RateLimiter(limits.requests_per_minute, 60, clock=self.monotonic)
            self._minute[model] = minute
        if not minute.allow(model):
            return False
        day.requests += 1
        return True

    async def record(self, model: str, tokens: int) -> None:
        """After a call that `allow` reserved: add its tokens and persist the counts."""
        day = await self._day(model)
        day.tokens += max(tokens, 0)
        if self.pool is None:
            return
        try:
            await self.pool.execute(
                """
                insert into public.llm_usage (model, day, requests, tokens, updated_at)
                values ($1, $2, 1, $3, now())
                on conflict (model, day) do update
                  set requests = public.llm_usage.requests + 1,
                      tokens = public.llm_usage.tokens + excluded.tokens,
                      updated_at = now()
                """,
                model,
                day.day,
                max(tokens, 0),
            )
        except Exception as exc:  # optional store
            logger.warning("llm_usage write skipped: %s", type(exc).__name__)
