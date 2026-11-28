"""Today's chat history: saved encrypted for signed-in users, deleted the next day, never for
guests, never readable by another user. Real Postgres (TEST_DATABASE_URL), mocked AI."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import asyncpg
import httpx
import pytest
import respx
from fastapi import FastAPI

from app.crypto import HealthCipher
from app.db import chat as chat_db
from app.services.chat_history import ChatHistoryService
from tests.family_fixtures import HEALTH_KEY, SERVICE_KEY, SUPABASE_URL, auth
from tests.test_chat_api import FakeAI, _client, ask, completion
from tests.test_family_api import needs_db
from tests.test_plans_api import CAR_DAD, family

TODAY = datetime.now(UTC).date()
QUESTION = "Can Dad go for a walk? He has a bad cough today."


@pytest.fixture
async def api(app: FastAPI, pool: asyncpg.Pool, ai: FakeAI) -> AsyncIterator[httpx.AsyncClient]:
    async for client in _client(app, pool):
        yield client


@pytest.fixture
def ai(block_network: respx.MockRouter) -> FakeAI:
    from tests.family_fixtures import JWKS_URL, jwks
    from tests.test_air_service import mock_open_meteo

    block_network.get(JWKS_URL).respond(json=jwks())
    mock_open_meteo(block_network)
    fake = FakeAI(block_network)
    fake.answers["groq"] = lambda: completion("member A can go out at the cleanest time.")
    return fake


async def chat_today(api: httpx.AsyncClient, user: uuid.UUID, message: str = QUESTION) -> dict:
    return await ask(api, message, local_date=TODAY.isoformat(), headers=auth(user))


async def history(api: httpx.AsyncClient, user: uuid.UUID) -> list[dict]:
    r = await api.get("/chat/history", params={"local_date": TODAY.isoformat()}, headers=auth(user))
    assert r.status_code == 200, r.text
    messages: list[dict] = r.json()["messages"]
    return messages


@needs_db
async def test_today_is_saved_encrypted_and_restored(
    api: httpx.AsyncClient, pool: asyncpg.Pool
) -> None:
    user, _ = await family(api, pool, CAR_DAD)
    answer = await chat_today(api, user)
    assert answer["saved"] is True
    saved = await history(api, user)
    assert [m["role"] for m in saved] == ["user", "assistant"]
    assert saved[0]["text"] == QUESTION
    assert saved[1]["text"].startswith("Dad can go out at the cleanest time.")
    assert saved[1]["answer"]["chart"]["kind"] == "risk"  # chart and sources come back too
    assert saved[1]["answer"]["sources"] and saved[1]["answer"]["disclaimer"]
    # At rest: ciphertext only, no readable words.
    rows = await pool.fetch("select body_enc, local_date from public.chat_messages")
    assert len(rows) == 2 and all(r["local_date"] == TODAY for r in rows)
    for row in rows:
        raw = bytes(row["body_enc"])
        assert b"cough" not in raw and b"Dad" not in raw and b"cleanest" not in raw


@needs_db
async def test_history_is_private(api: httpx.AsyncClient, pool: asyncpg.Pool) -> None:
    alice, _ = await family(api, pool, CAR_DAD)
    bob, _ = await family(api, pool, CAR_DAD)
    await chat_today(api, alice)
    assert await history(api, bob) == []
    r = await api.delete(
        "/chat/history", params={"local_date": TODAY.isoformat()}, headers=auth(bob)
    )
    assert r.status_code == 204
    assert len(await history(api, alice)) == 2  # Bob's clear didn't touch Alice's chat
    # A row copied onto Bob's account can't be read as his.
    await pool.execute("update public.chat_messages set user_id = $1", bob)
    assert await history(api, bob) == []


@needs_db
async def test_yesterday_is_deleted_when_the_user_comes_back(
    api: httpx.AsyncClient, pool: asyncpg.Pool
) -> None:
    user, _ = await family(api, pool, CAR_DAD)
    await chat_today(api, user)
    await pool.execute("update public.chat_messages set local_date = $1", TODAY - timedelta(days=1))
    assert await history(api, user) == []
    assert await pool.fetchval("select count(*) from public.chat_messages") == 0


@needs_db
async def test_expired_chats_of_users_who_never_return_are_deleted(
    app: FastAPI, api: httpx.AsyncClient, pool: asyncpg.Pool
) -> None:
    gone, _ = await family(api, pool, CAR_DAD)
    active, _ = await family(api, pool, CAR_DAD)
    await chat_today(api, gone)
    await pool.execute("update public.chat_messages set created_at = now() - interval '49 hours'")
    service: ChatHistoryService = app.state.chat_history
    service._last_purge = None  # the hourly clean-up is due
    await chat_today(api, active)
    owners = {r["user_id"] for r in await pool.fetch("select user_id from public.chat_messages")}
    assert owners == {active}


@needs_db
async def test_daily_cap(
    api: httpx.AsyncClient, pool: asyncpg.Pool, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(chat_db, "MAX_MESSAGES_PER_DAY", 2)
    user, _ = await family(api, pool, CAR_DAD)
    assert (await chat_today(api, user))["saved"] is True
    second = await chat_today(api, user)
    assert second["saved"] is False and second["reply"]  # still answered
    assert len(await history(api, user)) == 2


@needs_db
async def test_nothing_is_saved_without_current_consent(
    api: httpx.AsyncClient, pool: asyncpg.Pool
) -> None:
    user, _ = await family(api, pool, CAR_DAD)
    await pool.execute(
        "update public.profiles set consent_version = 'old' where user_id = $1", user
    )
    answer = await chat_today(api, user)
    assert answer["saved"] is False and answer["reply"]
    assert await pool.fetchval("select count(*) from public.chat_messages") == 0


@needs_db
async def test_guests_are_never_saved(api: httpx.AsyncClient, pool: asyncpg.Pool) -> None:
    body = await ask(api, "AQI now?", local_date=TODAY.isoformat())
    assert body["saved"] is False
    assert await pool.fetchval("select count(*) from public.chat_messages") == 0


@needs_db
async def test_clear_and_account_deletion_remove_the_chat(
    api: httpx.AsyncClient, pool: asyncpg.Pool, block_network: respx.MockRouter
) -> None:
    user, _ = await family(api, pool, CAR_DAD)
    await chat_today(api, user)
    r = await api.delete(
        "/chat/history", params={"local_date": TODAY.isoformat()}, headers=auth(user)
    )
    assert r.status_code == 204 and await history(api, user) == []

    await chat_today(api, user)
    block_network.delete(f"{SUPABASE_URL}/auth/v1/admin/users/{user}").respond(200, json={})
    assert (await api.delete("/me", headers=auth(user))).status_code == 204
    assert await pool.fetchval("select count(*) from public.chat_messages") == 0
    assert SERVICE_KEY  # the admin call is authorised with the service key (Phase 3 test)


@needs_db
async def test_history_needs_login_and_a_sensible_date(
    api: httpx.AsyncClient, pool: asyncpg.Pool
) -> None:
    assert (
        await api.get("/chat/history", params={"local_date": TODAY.isoformat()})
    ).status_code == 401
    user, _ = await family(api, pool, CAR_DAD)
    r = await api.get("/chat/history", params={"local_date": "2020-01-01"}, headers=auth(user))
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_date"
    r = await api.post(
        "/chat",
        json={"message": "hi", "local_date": "2020-01-01"},
        headers=auth(user),
    )
    assert r.status_code == 422


@needs_db
async def test_unreadable_rows_are_skipped(api: httpx.AsyncClient, pool: asyncpg.Pool) -> None:
    user, _ = await family(api, pool, CAR_DAD)
    await chat_today(api, user)
    other = HealthCipher(HEALTH_KEY).encrypt_record("not-chat", user, {"text": "x"})
    await pool.execute(
        "insert into public.chat_messages (id, user_id, local_date, role, language, body_enc) "
        "values ($1, $2, $3, 'user', 'en', $4)",
        uuid.uuid4(),
        user,
        TODAY,
        other,
    )
    assert len(await history(api, user)) == 2


DAD_ASTHMA = {**CAR_DAD, "conditions": ["asthma"]}


@needs_db
async def test_health_conditions_are_not_copied_into_saved_answers(
    api: httpx.AsyncClient, pool: asyncpg.Pool
) -> None:
    user, _ = await family(api, pool, DAD_ASTHMA)
    live = await chat_today(api, user)
    assert live["facts"]["people"][0]["health"]  # used for this answer…
    saved = await history(api, user)
    assert "health" not in saved[1]["answer"]["facts"]["people"][0]  # …but not stored


@needs_db
async def test_turning_health_off_or_removing_a_member_deletes_the_chat(
    api: httpx.AsyncClient, pool: asyncpg.Pool
) -> None:
    user, (dad,) = await family(api, pool, DAD_ASTHMA)
    await chat_today(api, user)
    r = await api.put("/me/consent", json={"health": False}, headers=auth(user))
    assert r.status_code == 200
    assert await pool.fetchval("select count(*) from public.chat_messages") == 0

    await chat_today(api, user)
    assert await pool.fetchval("select count(*) from public.chat_messages") == 2
    assert (await api.delete(f"/members/{dad}", headers=auth(user))).status_code == 204
    assert await pool.fetchval("select count(*) from public.chat_messages") == 0


@needs_db
async def test_clear_removes_every_saved_date(api: httpx.AsyncClient, pool: asyncpg.Pool) -> None:
    user, _ = await family(api, pool, CAR_DAD)
    await chat_today(api, user)
    await pool.execute("update public.chat_messages set local_date = $1", TODAY + timedelta(days=1))
    r = await api.delete(
        "/chat/history", params={"local_date": TODAY.isoformat()}, headers=auth(user)
    )
    assert r.status_code == 204
    assert await pool.fetchval("select count(*) from public.chat_messages") == 0


@needs_db
async def test_reads_never_return_expired_or_damaged_rows(
    api: httpx.AsyncClient, pool: asyncpg.Pool
) -> None:
    user, _ = await family(api, pool, CAR_DAD)
    await chat_today(api, user)
    cipher = HealthCipher(HEALTH_KEY)
    for payload in ({"no_text": 1}, {"answer": {"reply": "missing fields"}}):
        await pool.execute(
            "insert into public.chat_messages (id, user_id, local_date, role, language, body_enc) "
            "values ($1, $2, $3, $4, 'en', $5)",
            uuid.uuid4(),
            user,
            TODAY,
            "user" if "no_text" in payload else "assistant",
            cipher.encrypt_record("chat", user, payload),
        )
    assert len(await history(api, user)) == 2  # damaged rows skipped, page still works
    await pool.execute("update public.chat_messages set created_at = now() - interval '49 hours'")
    # The hourly clean-up hasn't run again, but reads still leave out anything over 48 hours.
    assert await history(api, user) == []
