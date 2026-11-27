"""Response cache. Postgres in production; in-memory when no database is configured.

The cache is an optimisation, never a dependency: if the database fails, reads return
None and writes are skipped, and the API keeps working from the live sources.
Expired entries are kept so they can be served (marked stale) when every source is down.
"""

import json
import logging
from collections import OrderedDict
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

import asyncpg

logger = logging.getLogger(__name__)


class CacheEntry:
    __slots__ = ("expires_at", "updated_at", "value")

    def __init__(self, value: Any, expires_at: datetime, updated_at: datetime) -> None:
        self.value = value
        self.expires_at = expires_at
        self.updated_at = updated_at

    def is_fresh(self, now: datetime) -> bool:
        return now < self.expires_at


class Cache(Protocol):
    async def get(self, key: str) -> CacheEntry | None: ...

    async def set(self, key: str, value: Any, ttl: timedelta) -> None: ...


class MemoryCache:
    """Bounded LRU: at most `max_entries`; entries long past expiry are dropped on read."""

    KEEP_EXPIRED_FOR = timedelta(hours=24)

    def __init__(self, max_entries: int = 2_000) -> None:
        self.max_entries = max_entries
        self._items: OrderedDict[str, CacheEntry] = OrderedDict()

    def put(self, key: str, entry: CacheEntry) -> None:
        self._items[key] = entry
        self._items.move_to_end(key)
        while len(self._items) > self.max_entries:
            self._items.popitem(last=False)

    async def get(self, key: str) -> CacheEntry | None:
        entry = self._items.get(key)
        if entry is None:
            return None
        if datetime.now(UTC) - entry.expires_at > self.KEEP_EXPIRED_FOR:
            del self._items[key]
            return None
        self._items.move_to_end(key)
        return entry

    async def set(self, key: str, value: Any, ttl: timedelta) -> None:
        now = datetime.now(UTC)
        self.put(key, CacheEntry(value, now + ttl, now))


class PostgresCache:
    """Two tiers: a per-process memory layer in front of Postgres.

    Reads hit memory first (fast, survives DB outages); a DB failure pauses DB access for
    `BACKOFF` so requests are not slowed by repeated connection attempts.
    """

    BACKOFF = timedelta(seconds=60)

    def __init__(self, pool: asyncpg.Pool, clock: Callable[[], datetime] | None = None) -> None:
        self._pool = pool
        self._local = MemoryCache()
        self._clock = clock or (lambda: datetime.now(UTC))
        self._paused_until: datetime | None = None

    def _db_available(self) -> bool:
        return self._paused_until is None or self._clock() >= self._paused_until

    def _pause(self, action: str, exc: BaseException) -> None:
        self._paused_until = self._clock() + self.BACKOFF
        logger.warning("cache %s skipped, database paused 60 s: %s", action, type(exc).__name__)

    async def get(self, key: str) -> CacheEntry | None:
        local = await self._local.get(key)
        if local is not None and local.is_fresh(self._clock()):
            return local
        if not self._db_available():
            return local
        try:
            row = await self._pool.fetchrow(
                "select value, expires_at, updated_at from public.cache where key = $1", key
            )
        except Exception as exc:  # any DB failure: cache is optional
            self._pause("read", exc)
            return local
        if row is None:
            return local
        entry = CacheEntry(json.loads(row["value"]), row["expires_at"], row["updated_at"])
        self._local.put(key, entry)
        return entry

    async def set(self, key: str, value: Any, ttl: timedelta) -> None:
        await self._local.set(key, value, ttl)
        if not self._db_available():
            return
        try:
            await self._pool.execute(
                """
                insert into public.cache (key, value, expires_at, updated_at)
                values ($1, $2::jsonb, now() + $3::interval, now())
                on conflict (key) do update
                  set value = excluded.value,
                      expires_at = excluded.expires_at,
                      updated_at = excluded.updated_at
                """,
                key,
                json.dumps(value),
                ttl,
            )
        except Exception as exc:  # any DB failure: cache is optional
            self._pause("write", exc)
