import json
from datetime import UTC, datetime, timedelta
from typing import Any

import asyncpg
import pytest

from app.db.cache import CacheEntry, MemoryCache, PostgresCache
from app.db.migrate import migration_files
from app.ratelimit import RateLimited, RateLimiter

# ---------- MemoryCache ----------


async def test_memory_cache_is_bounded_lru() -> None:
    cache = MemoryCache(max_entries=2)
    await cache.set("a", 1, timedelta(minutes=5))
    await cache.set("b", 2, timedelta(minutes=5))
    await cache.get("a")  # a is now most recently used
    await cache.set("c", 3, timedelta(minutes=5))
    assert await cache.get("b") is None
    assert await cache.get("a") is not None


async def test_memory_cache_drops_entries_long_past_expiry() -> None:
    cache = MemoryCache()
    old = datetime.now(UTC) - timedelta(hours=30)
    cache.put("k", CacheEntry(1, old, old))
    assert await cache.get("k") is None


async def test_memory_cache_roundtrip_and_expiry() -> None:
    cache = MemoryCache()
    assert await cache.get("k") is None
    await cache.set("k", {"a": 1}, timedelta(minutes=5))
    entry = await cache.get("k")
    assert entry is not None
    assert entry.value == {"a": 1}
    now = datetime.now(UTC)
    assert entry.is_fresh(now)
    assert not entry.is_fresh(now + timedelta(minutes=6))


# ---------- PostgresCache (fake pool: tests never touch a real database) ----------


class FakePool:
    def __init__(self, row: dict[str, Any] | None = None, fail: bool = False) -> None:
        self.row = row
        self.fail = fail
        self.executed: list[tuple[Any, ...]] = []

    async def fetchrow(self, query: str, *args: Any) -> dict[str, Any] | None:
        if self.fail:
            raise asyncpg.PostgresConnectionError("down")
        return self.row

    async def execute(self, query: str, *args: Any) -> str:
        if self.fail:
            raise OSError("network")
        self.executed.append(args)
        return "INSERT 0 1"


async def test_postgres_cache_get_decodes_json() -> None:
    now = datetime.now(UTC)
    pool = FakePool({"value": json.dumps({"aqi": 312}), "expires_at": now, "updated_at": now})
    entry = await PostgresCache(pool).get("k")  # type: ignore[arg-type]
    assert isinstance(entry, CacheEntry)
    assert entry.value == {"aqi": 312}


async def test_postgres_cache_miss() -> None:
    assert await PostgresCache(FakePool(None)).get("k") is None  # type: ignore[arg-type]


async def test_postgres_cache_set_sends_json_and_ttl() -> None:
    pool = FakePool()
    await PostgresCache(pool).set("k", {"aqi": 312}, timedelta(minutes=30))  # type: ignore[arg-type]
    key, value, ttl = pool.executed[0]
    assert key == "k"
    assert json.loads(value) == {"aqi": 312}
    assert ttl == timedelta(minutes=30)


async def test_postgres_cache_failure_pauses_db_and_keeps_memory_tier(
    caplog: pytest.LogCaptureFixture,
) -> None:
    clock = [datetime(2026, 11, 27, tzinfo=UTC)]
    pool = FakePool(fail=True)
    cache = PostgresCache(pool, clock=lambda: clock[0])  # type: ignore[arg-type]
    assert await cache.get("k") is None  # DB fails -> paused
    assert "database paused" in caplog.text
    pool.fail = False
    await cache.set("k", 1, timedelta(minutes=5))  # memory only while paused
    assert pool.executed == []
    entry = await cache.get("k")
    assert entry is not None
    assert entry.value == 1
    clock[0] += timedelta(seconds=61)  # pause over -> DB used again
    await cache.set("k", 2, timedelta(minutes=5))
    assert len(pool.executed) == 1
    pool.fail = True
    await cache.set("k", 3, timedelta(minutes=5))  # write failure pauses again
    assert "cache write skipped" in caplog.text


async def test_postgres_cache_prefers_fresh_memory_and_fills_it_from_db() -> None:
    now = datetime.now(UTC)
    row = {"value": json.dumps(5), "expires_at": now + timedelta(minutes=5), "updated_at": now}
    pool = FakePool(row)
    cache = PostgresCache(pool)  # type: ignore[arg-type]
    first = await cache.get("k")
    assert first is not None
    assert first.value == 5
    pool.row = None
    second = await cache.get("k")  # served from memory tier
    assert second is not None
    assert second.value == 5


# ---------- Migrations ----------


def test_migrations_are_ordered_and_lock_down_rls() -> None:
    files = migration_files()
    assert files[0].name == "0001_cache.sql"
    sql = files[0].read_text()
    assert "enable row level security" in sql
    assert "revoke all on table public.cache from anon, authenticated" in sql


# ---------- Rate limiter ----------


def test_rate_limiter_window() -> None:
    clock = [0.0]
    limiter = RateLimiter(limit=2, window_s=60, clock=lambda: clock[0])
    limiter.check("a")
    limiter.check("a")
    with pytest.raises(RateLimited):
        limiter.check("a")
    limiter.check("b")  # other clients unaffected
    clock[0] = 60.0
    limiter.check("a")  # window passed


def test_rate_limiter_memory_bound_never_resets_active_clients(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.ratelimit.MAX_TRACKED_CLIENTS", 2)
    clock = [0.0]
    limiter = RateLimiter(limit=1, window_s=60, clock=lambda: clock[0])
    limiter.check("idle")
    clock[0] = 100.0  # "idle" is now outside its window
    limiter.check("a")
    limiter.check("b")  # over the bound: the idle client is evicted
    with pytest.raises(RateLimited):
        limiter.check("a")  # still limited: flooding new IPs does not reset anyone
    limiter.check("c")  # no idle left: least recently seen active client is dropped
    assert len(limiter._hits) == 2


def test_rate_limiter_cost() -> None:
    limiter = RateLimiter(limit=10, window_s=60, clock=lambda: 0.0)
    assert limiter.allow("x", cost=8)
    assert not limiter.allow("x", cost=8)
    assert limiter.allow("x", cost=2)


def test_client_id_uses_rightmost_trusted_hop() -> None:
    from starlette.requests import Request

    from app.ratelimit import client_id

    def request(xff: str | None) -> Request:
        headers = [(b"x-forwarded-for", xff.encode())] if xff else []
        return Request({"type": "http", "headers": headers, "client": ("10.0.0.1", 1)})

    forged = request("6.6.6.6, 203.0.113.7")  # client forged the left entry
    assert client_id(forged, 1) == "203.0.113.7"
    assert client_id(forged, 0) == "10.0.0.1"
    assert client_id(request(None), 1) == "10.0.0.1"
    no_client = Request({"type": "http", "headers": []})
    assert client_id(no_client, 0) == "unknown"
