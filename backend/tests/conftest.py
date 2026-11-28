"""Shared fixtures. Tests never read the real env file and never hit the network."""

import asyncio
from collections.abc import AsyncIterator, Iterator

import asyncpg
import httpx
import pytest
import respx
from fastapi import FastAPI

from app.config import Settings
from app.main import create_app
from tests.family_fixtures import TEST_DATABASE_URL, schema_sql

TEST_ORIGIN = "http://localhost:5173"


@pytest.fixture
def settings() -> Settings:
    return Settings(  # type: ignore[call-arg]
        _env_file=None,
        app_env="test",
        allowed_origins=[TEST_ORIGIN],
        groq_api_key="gsk_test_secret_value_123456",
    )


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture(autouse=True)
def block_network() -> Iterator[respx.MockRouter]:
    """Any unmocked outgoing HTTP call fails the test."""
    with respx.mock(assert_all_called=False) as router:
        yield router


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


# ---- disposable Postgres (TEST_DATABASE_URL) ----------------------------------------------


@pytest.fixture(scope="session")
def fresh_schema() -> Iterator[None]:
    async def build() -> None:
        conn = await asyncpg.connect(TEST_DATABASE_URL)
        try:
            await conn.execute(schema_sql())
        finally:
            await conn.close()

    asyncio.run(build())
    yield


@pytest.fixture
async def pool(fresh_schema: None) -> AsyncIterator[asyncpg.Pool]:
    pool = await asyncpg.create_pool(
        TEST_DATABASE_URL, min_size=1, max_size=4, statement_cache_size=0
    )
    await pool.execute("truncate auth.users cascade")
    yield pool
    await pool.close()
