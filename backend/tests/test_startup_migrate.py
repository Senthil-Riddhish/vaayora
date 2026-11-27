"""App lifespan (cache selection) and the migration runner, with fakes (no real database)."""

from pathlib import Path
from typing import Any

import pytest

from app import main as main_module
from app.config import Settings
from app.db import migrate
from app.db.cache import MemoryCache, PostgresCache
from app.main import create_app, lifespan


def make_settings(**overrides: Any) -> Settings:
    return Settings(_env_file=None, app_env="test", **overrides)  # type: ignore[call-arg]


class FakePool:
    closed = False

    async def close(self) -> None:
        self.closed = True


async def test_lifespan_without_database_uses_memory_cache() -> None:
    app = create_app(make_settings(openaq_api_key="openaq-test-key-123"))
    async with lifespan(app):
        service = app.state.air_service
        assert isinstance(service.cache, MemoryCache)
        assert service.openaq_key == "openaq-test-key-123"


async def test_lifespan_with_pool_uses_postgres_and_closes(monkeypatch: pytest.MonkeyPatch) -> None:
    pool = FakePool()

    async def fake_create_pool(_: Settings) -> FakePool:
        return pool

    monkeypatch.setattr(main_module, "create_pool", fake_create_pool)
    app = create_app(make_settings())
    async with lifespan(app):
        assert isinstance(app.state.air_service.cache, PostgresCache)
        assert app.state.air_service.openaq_key is None
    assert pool.closed


async def test_lifespan_survives_database_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    async def broken(_: Settings) -> None:
        raise OSError("unreachable")

    monkeypatch.setattr(main_module, "create_pool", broken)
    app = create_app(make_settings())
    async with lifespan(app):
        assert isinstance(app.state.air_service.cache, MemoryCache)


async def test_create_pool_none_without_url() -> None:
    from app.db.pool import create_pool

    assert await create_pool(make_settings()) is None


# ---------- migrate ----------


class FakeConn:
    def __init__(self, applied: set[str]) -> None:
        self.applied = applied
        self.executed: list[str] = []
        self.closed = False

    async def execute(self, sql: str, *args: Any) -> None:
        self.executed.append(sql)
        if args:
            self.applied.add(args[0])

    async def fetch(self, _: str) -> list[dict[str, str]]:
        return [{"name": n} for n in self.applied]

    def transaction(self) -> "FakeConn":
        return self

    async def __aenter__(self) -> None:
        return None

    async def __aexit__(self, *_: object) -> None:
        return None

    async def close(self) -> None:
        self.closed = True


@pytest.fixture
def fake_db(monkeypatch: pytest.MonkeyPatch) -> FakeConn:
    conn = FakeConn(set())

    async def connect(**_: Any) -> FakeConn:
        return conn

    monkeypatch.setattr(migrate.asyncpg, "connect", connect)
    monkeypatch.setattr(
        migrate, "get_settings", lambda: make_settings(database_url="postgresql://u:p@h/db")
    )
    return conn


async def test_migrate_applies_pending_once(
    fake_db: FakeConn, capsys: pytest.CaptureFixture[str]
) -> None:
    assert await migrate.run(dry_run=False) == 0
    assert "0001_cache.sql" in fake_db.applied
    assert any("create table if not exists public.cache" in s for s in fake_db.executed)
    assert fake_db.closed
    assert await migrate.run(dry_run=False) == 0
    out = capsys.readouterr().out
    assert "applied: 0001_cache.sql" in out
    assert "No pending migrations." in out
    assert "postgresql://" not in out


async def test_migrate_dry_run_changes_nothing(
    fake_db: FakeConn, capsys: pytest.CaptureFixture[str]
) -> None:
    assert await migrate.run(dry_run=True) == 0
    assert fake_db.applied == set()
    assert "pending: 0001_cache.sql" in capsys.readouterr().out


async def test_migrate_needs_database_url(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(migrate, "get_settings", make_settings)
    assert await migrate.run(dry_run=False) == 1
    assert "DATABASE_URL is not set" in capsys.readouterr().out


def test_migrate_main_reports_failure_without_details(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def boom(_: bool) -> int:
        raise OSError("postgresql://secret@host")

    monkeypatch.setattr(migrate, "run", boom)
    monkeypatch.setattr("sys.argv", ["migrate"])
    with pytest.raises(SystemExit) as exit_info:
        migrate.main()
    assert exit_info.value.code == 1
    out = capsys.readouterr().out
    assert "Migration failed: OSError" in out
    assert "secret" not in out


def test_migration_files_exist() -> None:
    assert all(isinstance(p, Path) for p in migrate.migration_files())


def test_export_openapi_writes_schema(tmp_path: Path) -> None:
    import json

    from app.export_openapi import export

    target = tmp_path / "openapi.json"
    export(target)
    schema = json.loads(target.read_text())
    assert {"/aqi/current", "/aqi/forecast", "/geo/search", "/health"} <= set(schema["paths"])
    assert "AqiReading" in schema["components"]["schemas"]
