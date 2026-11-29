"""Daily maintenance route: hidden without the token, clears only rows that are already gone."""

import uuid
from collections.abc import AsyncIterator

import asyncpg
import httpx
import pytest
from fastapi import FastAPI
from pydantic import SecretStr

from app.config import Settings
from app.db.maintenance import MaintenanceRepo
from app.main import create_app
from tests.family_fixtures import TEST_DATABASE_URL

TOKEN = "test-daily-token-" + "x" * 40
needs_db = pytest.mark.skipif(not TEST_DATABASE_URL, reason="set TEST_DATABASE_URL to run")


def _app(settings: Settings, token: str | None, pool: asyncpg.Pool | None) -> FastAPI:
    configured = settings.model_copy(
        update={"daily_job_token": SecretStr(token) if token else None}
    )
    app = create_app(configured)
    app.state.maintenance = MaintenanceRepo(pool)
    return app


async def _post(app: FastAPI, token: str | None) -> httpx.Response:
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        headers = {"X-Job-Token": token} if token is not None else {}
        return await client.post("/internal/daily", headers=headers)


@pytest.mark.parametrize("sent", [None, "", "wrong-token"])
async def test_route_is_hidden_without_the_right_token(
    settings: Settings, sent: str | None
) -> None:
    r = await _post(_app(settings, TOKEN, None), sent)
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"


async def test_route_is_off_when_no_token_is_configured(settings: Settings) -> None:
    r = await _post(_app(settings, None, None), TOKEN)
    assert r.status_code == 404


async def test_route_is_not_in_the_api_docs(settings: Settings) -> None:
    app = create_app(settings.model_copy(update={"app_env": "development"}))
    assert "/internal/daily" not in app.openapi()["paths"]


@pytest.fixture
async def db(pool: asyncpg.Pool) -> AsyncIterator[asyncpg.Pool]:
    yield pool


@needs_db
async def test_clears_only_rows_that_are_already_gone(settings: Settings, db: asyncpg.Pool) -> None:
    user = uuid.uuid4()
    await db.execute("insert into auth.users (id) values ($1)", user)
    for age_hours in (72, 1):  # one expired, one still today's
        await db.execute(
            "insert into public.chat_messages (id, user_id, local_date, role, language, body_enc, "
            "created_at) values ($1, $2, current_date, 'user', 'en', $3, "
            "now() - make_interval(hours => $4))",
            uuid.uuid4(),
            user,
            b"x",
            age_hours,
        )
    await db.execute(
        "insert into public.story_usage (user_id, day, calls) values ($1, current_date - 10, 3), "
        "($1, current_date, 1)",
        user,
    )
    await db.execute(
        "insert into public.cache (key, value, expires_at) values "
        "('old', '{}'::jsonb, now() - interval '9 days'), "
        "('fresh', '{}'::jsonb, now() + interval '1 hour')"
    )
    r = await _post(_app(settings, TOKEN, db), TOKEN)
    assert r.status_code == 200, r.text
    assert r.json() == {"chat_messages": 1, "plan_stories": 0, "story_usage": 1, "cache": 1}
    assert await db.fetchval("select count(*) from public.chat_messages") == 1
    assert await db.fetchval("select count(*) from public.story_usage") == 1
    assert await db.fetchval("select count(*) from public.cache where key = 'fresh'") == 1
