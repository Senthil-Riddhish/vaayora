"""/plans, /impact and /purifier end to end: real Postgres (TEST_DATABASE_URL), signed test
tokens, mocked Open-Meteo. Focus: plans come from the home-area forecast, savings are computed
by the server, and one family can never see or change another's actions."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import asyncpg
import httpx
import pytest
import respx
from fastapi import FastAPI

from app.compute import impact
from app.db.actions import ActionRepo
from app.db.cache import MemoryCache
from app.services.air import AirService
from app.services.plans import PlanService, check_local_date, month_bounds
from app.tools.base import RetryPolicy
from tests.family_fixtures import JWKS_URL, auth, jwks
from tests.test_air_service import mock_open_meteo
from tests.test_family_api import code, consent, install, needs_db, new_user, no_sleep

CAR_DAD = {
    "nickname": "Dad",
    "age_band": "60_plus",
    "commute_mode": "car",
    "commute_minutes": 60,
    "outdoor_minutes": 45,
    "mask_type": "surgical",
}
KID = {"nickname": "Asha", "age_band": "6_12", "commute_mode": "bus", "commute_minutes": 40}
DELHI = {"lat": 28.6139, "lon": 77.2090}


def today() -> str:
    return datetime.now(UTC).date().isoformat()


def this_month() -> str:
    return datetime.now(UTC).strftime("%Y-%m")


def install_plans(app: FastAPI, pool: asyncpg.Pool | None, http: httpx.AsyncClient) -> None:
    install(app, pool, http)
    air = AirService(
        client=http,
        cache=MemoryCache(),
        openaq_key=None,
        retry=RetryPolicy(attempts=1, sleep=no_sleep),
    )
    app.state.air_service = air
    app.state.plan_service = PlanService(
        family=app.state.family_service, air=air, actions=ActionRepo(pool)
    )


@pytest.fixture
async def api(
    app: FastAPI, pool: asyncpg.Pool, block_network: respx.MockRouter
) -> AsyncIterator[httpx.AsyncClient]:
    block_network.get(JWKS_URL).respond(json=jwks())
    mock_open_meteo(block_network)
    async with httpx.AsyncClient() as http:
        install_plans(app, pool, http)
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield client


async def family(
    api: httpx.AsyncClient, pool: asyncpg.Pool, *members: dict[str, object], home: bool = True
) -> tuple[uuid.UUID, list[str]]:
    user = await new_user(pool)
    await consent(api, user, health=True)
    if home:
        r = await api.put("/me/settings", json={"home_label": "Delhi", **DELHI}, headers=auth(user))
        assert r.status_code == 200, r.text
    ids = []
    for m in members:
        r = await api.post("/members", json=m, headers=auth(user))
        assert r.status_code == 201, r.text
        ids.append(r.json()["id"])
    return user, ids


# ---- no database needed ----------------------------------------------------------------


async def test_routes_need_login(client: httpx.AsyncClient) -> None:
    for method, path in [
        ("GET", "/plans"),
        ("GET", f"/plans/{uuid.uuid4()}"),
        ("GET", f"/impact/options?local_date={today()}"),
        ("POST", "/impact/actions"),
        ("GET", f"/impact/summary?month={this_month()}"),
    ]:
        r = await client.request(method, path)
        assert r.status_code == 401, (method, path)


async def test_purifier_is_public(client: httpx.AsyncClient) -> None:
    r = await client.get("/purifier", params={"room_m2": 15, "cadr_m3h": 250})
    assert r.status_code == 200
    body = r.json()
    assert body["height_m"] == 2.8 and body["rating"] == "good"
    assert body["minutes_to_clean"] > 0
    for bad in ({"room_m2": 1, "cadr_m3h": 250}, {"room_m2": 15, "cadr_m3h": 0}, {"room_m2": 15}):
        assert (await client.get("/purifier", params=bad)).status_code == 422


def test_date_and_month_helpers() -> None:
    now = datetime(2026, 11, 28, 2, tzinfo=UTC)
    for days in (-1, 0, 1):
        check_local_date(now.date() + timedelta(days=days), now)
    with pytest.raises(Exception, match="not today"):
        check_local_date(now.date() + timedelta(days=2), now)
    assert [d.isoformat() for d in month_bounds("2026-02")] == ["2026-02-01", "2026-02-28"]
    assert month_bounds("2026-12")[1].isoformat() == "2026-12-31"
    with pytest.raises(Exception, match="Month"):
        month_bounds("2026-13")


# ---- plans ----------------------------------------------------------------------------------


@needs_db
async def test_home_area_required(api: httpx.AsyncClient, pool: asyncpg.Pool) -> None:
    user, _ = await family(api, pool, CAR_DAD, home=False)
    r = await api.get("/plans", headers=auth(user))
    assert r.status_code == 409 and code(r) == "home_required"


@needs_db
async def test_plans_for_the_family(api: httpx.AsyncClient, pool: asyncpg.Pool) -> None:
    user, ids = await family(api, pool, CAR_DAD, {**KID, "conditions": ["asthma"]})
    r = await api.get("/plans", headers=auth(user))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["source"] == "open_meteo" and body["grid_cell"] == "286_772"
    assert body["fetched_at"] and body["is_stale"] is False
    dad, kid = body["members"]
    assert [dad["member_id"], kid["member_id"]] == ids
    # Synthetic winter air: PM2.5 186 µg/m³ all day -> Very Poor.
    assert dad["sensitivity"] == "higher" and dad["max_risk"] == "very_high"
    assert dad["mask"] == "n95_advised" and dad["mask_upgrade"] is True
    assert dad["low_emission_tip"] == "to_metro"
    assert "car_windows_recirculate" in dad["notes"]
    assert kid["mask"] == "n95_child_fit"
    assert "outdoor_play_indoors" in kid["notes"]
    assert all(p["disclaimer"] is True and p["hourly"] == [] for p in body["members"])
    tomorrow = await api.get("/plans", params={"day": "tomorrow"}, headers=auth(user))
    assert tomorrow.status_code == 200
    assert tomorrow.json()["date"] > body["date"]
    assert (await api.get("/plans", params={"day": "later"}, headers=auth(user))).status_code == 422


@needs_db
async def test_member_plan_with_hourly_risk(api: httpx.AsyncClient, pool: asyncpg.Pool) -> None:
    user, (dad,) = await family(api, pool, CAR_DAD)
    r = await api.get(f"/plans/{dad}", headers=auth(user))
    assert r.status_code == 200, r.text
    plan = r.json()["plan"]
    assert plan["nickname"] == "Dad"
    assert plan["hourly"] and {h["risk"] for h in plan["hourly"]} == {"very_high"}
    assert plan["exposure"]["usual_ug"] > plan["exposure"]["planned_ug"]


@needs_db
async def test_plans_are_private(api: httpx.AsyncClient, pool: asyncpg.Pool) -> None:
    alice, (dad,) = await family(api, pool, CAR_DAD)
    bob, _ = await family(api, pool, KID)
    r = await api.get(f"/plans/{dad}", headers=auth(bob))
    assert r.status_code == 404
    bobs = await api.get("/plans", headers=auth(bob))
    assert [m["nickname"] for m in bobs.json()["members"]] == ["Asha"]
    assert (await api.get(f"/plans/{dad}", headers=auth(alice))).status_code == 200


@needs_db
async def test_forecast_down_is_503(
    api: httpx.AsyncClient, pool: asyncpg.Pool, block_network: respx.MockRouter
) -> None:
    user, _ = await family(api, pool, CAR_DAD)
    block_network.routes.clear()
    block_network.get(JWKS_URL).respond(json=jwks())
    mock_open_meteo(block_network, ok=False)
    r = await api.get("/plans", headers=auth(user))
    assert r.status_code == 503 and code(r) == "air_data_unavailable"


# ---- impact ---------------------------------------------------------------------------------


@needs_db
async def test_options_and_mark_as_done(api: httpx.AsyncClient, pool: asyncpg.Pool) -> None:
    user, (dad, _kid) = await family(api, pool, CAR_DAD, KID)
    r = await api.get("/impact/options", params={"local_date": today()}, headers=auth(user))
    assert r.status_code == 200, r.text
    dad_impact = r.json()["members"][0]
    assert dad_impact["distance_km"] == 20.0
    metro = next(o for o in dad_impact["options"] if o["option"] == "to_metro")
    assert metro["co2_kg_day"] == impact.options_for("car", 60)[1].co2_kg_day

    body = {"member_id": dad, "option": "to_metro", "local_date": today()}
    done = await api.post("/impact/actions", json=body, headers=auth(user))
    assert done.status_code == 201, done.text
    assert done.json()["co2_kg"] == metro["co2_kg_day"]  # computed by the server

    again = await api.post("/impact/actions", json=body, headers=auth(user))
    assert again.status_code == 409 and code(again) == "already_done"

    r = await api.get("/impact/options", params={"local_date": today()}, headers=auth(user))
    assert r.json()["members"][0]["done_today"] == ["to_metro"]
    assert r.json()["members"][1]["done_today"] == []

    summary = await api.get("/impact/summary", params={"month": this_month()}, headers=auth(user))
    assert summary.status_code == 200
    assert summary.json()["co2_kg"] == metro["co2_kg_day"]
    assert summary.json()["actions"] == 1


@needs_db
async def test_actions_reject_bad_input(api: httpx.AsyncClient, pool: asyncpg.Pool) -> None:
    user, (dad, walker) = await family(
        api, pool, CAR_DAD, {"nickname": "Mum", "age_band": "18_59", "commute_mode": "walk"}
    )
    post = lambda body: api.post("/impact/actions", json=body, headers=auth(user))  # noqa: E731
    base = {"member_id": dad, "option": "to_metro", "local_date": today()}

    r = await post({**base, "co2_kg": 999})  # the browser can't send savings
    assert r.status_code == 422
    r = await post({**base, "member_id": walker})  # walking: nothing to switch to
    assert r.status_code == 422 and code(r) == "option_not_available"
    r = await post({**base, "local_date": "2020-01-01"})
    assert r.status_code == 422 and code(r) == "invalid_date"
    r = await post({**base, "option": "teleport"})
    assert r.status_code == 422
    r = await post({**base, "member_id": str(uuid.uuid4())})
    assert r.status_code == 404
    bad_month = await api.get("/impact/summary", params={"month": "2026-13"}, headers=auth(user))
    assert bad_month.status_code == 422
    bad_date = await api.get(
        "/impact/options", params={"local_date": "2020-01-01"}, headers=auth(user)
    )
    assert bad_date.status_code == 422


@needs_db
async def test_actions_are_private_and_deleted_with_the_family(
    api: httpx.AsyncClient, pool: asyncpg.Pool
) -> None:
    alice, (dad,) = await family(api, pool, CAR_DAD)
    bob, _ = await family(api, pool, KID)
    body = {"member_id": dad, "option": "carpool", "local_date": today()}
    # Bob can't log an action for Alice's member.
    assert (await api.post("/impact/actions", json=body, headers=auth(bob))).status_code == 404
    assert (await api.post("/impact/actions", json=body, headers=auth(alice))).status_code == 201

    bob_sum = await api.get("/impact/summary", params={"month": this_month()}, headers=auth(bob))
    assert bob_sum.json()["actions"] == 0

    # Removing the member removes their actions; deleting the account leaves nothing.
    await api.post("/impact/actions", json={**body, "option": "to_bus"}, headers=auth(alice))
    assert await pool.fetchval("select count(*) from public.actions") == 2
    assert (await api.delete(f"/members/{dad}", headers=auth(alice))).status_code == 204
    assert await pool.fetchval("select count(*) from public.actions") == 0


def test_month_out_of_range_is_invalid() -> None:
    for month in ("9999-12", "1999-01", "2026-00"):
        with pytest.raises(Exception, match="Month"):
            month_bounds(month)


@needs_db
async def test_actions_cannot_pair_a_member_with_another_family(pool: asyncpg.Pool) -> None:
    """Defence in depth: the database itself rejects a member/family mismatch."""
    alice, bob = uuid.uuid4(), uuid.uuid4()
    for user in (alice, bob):
        await pool.execute("insert into auth.users (id) values ($1)", user)
        await pool.execute("insert into public.families (id, owner_user_id) values ($1, $1)", user)
    member = uuid.uuid4()
    await pool.execute(
        "insert into public.members (id, family_id, nickname, age_band) "
        "values ($1, $2, 'A', '18_59')",
        member,
        alice,
    )
    with pytest.raises(asyncpg.ForeignKeyViolationError):
        await pool.execute(
            "insert into public.actions (id, family_id, member_id, option, local_date, co2_kg) "
            "values ($1, $2, $3, 'to_bus', current_date, 1)",
            uuid.uuid4(),
            bob,
            member,
        )
