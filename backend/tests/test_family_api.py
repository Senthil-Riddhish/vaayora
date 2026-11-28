"""/me and /members end to end: real Postgres (TEST_DATABASE_URL), signed test tokens, mocked
Supabase admin API. Focus: one user can never reach another's data, consent gates storage,
health data is encrypted, and deleting an account leaves nothing behind."""

import uuid
from collections.abc import AsyncIterator

import asyncpg
import httpx
import pytest
import respx
from fastapi import FastAPI

from app.auth import TokenVerifier
from app.crypto import HealthCipher
from app.db.family import FamilyRepo
from app.models.family import CONSENT_VERSION, MAX_MEMBERS
from app.ratelimit import RateLimiter
from app.services.family import FamilyService
from app.tools.base import RetryPolicy
from tests.family_fixtures import (
    HEALTH_KEY,
    JWKS_URL,
    SERVICE_KEY,
    SUPABASE_URL,
    TEST_DATABASE_URL,
    auth,
    jwks,
    make_token,
)

needs_db = pytest.mark.skipif(not TEST_DATABASE_URL, reason="set TEST_DATABASE_URL to run")

TABLES = ("public.profiles", "public.families", "public.members", "public.member_health")
DAD = {
    "nickname": "Dad",
    "age_band": "60_plus",
    "commute_mode": "walk",
    "commute_minutes": 20,
    "outdoor_minutes": 45,
}


async def no_sleep(_: float) -> None:
    return None


async def new_user(pool: asyncpg.Pool) -> uuid.UUID:
    user_id = uuid.uuid4()
    await pool.execute("insert into auth.users (id) values ($1)", user_id)
    return user_id


def install(app: FastAPI, pool: asyncpg.Pool | None, http: httpx.AsyncClient) -> None:
    app.state.token_verifier = TokenVerifier(SUPABASE_URL, http)
    app.state.family_service = FamilyService(
        repo=FamilyRepo(pool),
        cipher=HealthCipher(HEALTH_KEY),
        client=http,
        supabase_url=SUPABASE_URL,
        service_key=SERVICE_KEY,
        retry=RetryPolicy(attempts=1, sleep=no_sleep),
    )


@pytest.fixture
async def api(
    app: FastAPI, pool: asyncpg.Pool, block_network: respx.MockRouter
) -> AsyncIterator[httpx.AsyncClient]:
    block_network.get(JWKS_URL).respond(json=jwks())
    async with httpx.AsyncClient() as http:
        install(app, pool, http)
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield client


async def consent(api: httpx.AsyncClient, user: uuid.UUID, health: bool = False) -> None:
    r = await api.put("/me/consent", json={"health": health}, headers=auth(user))
    assert r.status_code == 200, r.text


def code(r: httpx.Response) -> str:
    return str(r.json()["error"]["code"])


# ---- no database needed ----------------------------------------------------------------


async def test_routes_need_login(client: httpx.AsyncClient) -> None:
    for method, path in [
        ("GET", "/me"),
        ("PUT", "/me/consent"),
        ("PUT", "/me/settings"),
        ("DELETE", "/me"),
        ("GET", "/members"),
        ("POST", "/members"),
        ("PATCH", f"/members/{uuid.uuid4()}"),
        ("DELETE", f"/members/{uuid.uuid4()}"),
    ]:
        r = await client.request(method, path, headers={"Authorization": "Basic abc"})
        assert r.status_code == 401, (method, path)
        assert code(r) == "unauthorized"


async def test_database_down_is_503(app: FastAPI, block_network: respx.MockRouter) -> None:
    block_network.get(JWKS_URL).respond(json=jwks())
    async with httpx.AsyncClient() as http:
        install(app, None, http)
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            r = await client.get("/me", headers=auth(uuid.uuid4()))
    assert r.status_code == 503
    assert code(r) == "database_unavailable"


# ---- with database ---------------------------------------------------------------------


@needs_db
async def test_onboarding_flow(api: httpx.AsyncClient, pool: asyncpg.Pool) -> None:
    user = await new_user(pool)
    me = (await api.get("/me", headers=auth(user))).json()
    assert me["consent"] is None and not me["onboarding_complete"]
    assert me["consent_version"] == CONSENT_VERSION

    # Nothing can be stored before consent.
    r = await api.put("/me/settings", json={"language": "hi"}, headers=auth(user))
    assert (r.status_code, code(r)) == (403, "consent_required")
    r = await api.post("/members", json=DAD, headers=auth(user))
    assert (r.status_code, code(r)) == (403, "consent_required")

    await consent(api, user)
    home = {"home_label": "New Delhi", "lat": 28.613912, "lon": 77.209021, "language": "hi"}
    me = (await api.put("/me/settings", json=home, headers=auth(user))).json()
    assert me["home"] == {"label": "New Delhi", "grid_cell": "286_772", "lat": 28.65, "lon": 77.25}
    assert me["language"] == "hi" and not me["onboarding_complete"]
    stored = await pool.fetchrow("select * from public.profiles where user_id = $1", user)
    assert "28.61" not in str(dict(stored))  # exact coordinates are never stored

    assert (await api.post("/members", json=DAD, headers=auth(user))).status_code == 201
    me = (await api.get("/me", headers=auth(user))).json()
    assert me["member_count"] == 1 and me["onboarding_complete"]

    # A new consent version asks again.
    await pool.execute(
        "update public.profiles set consent_version = 'old' where user_id = $1", user
    )
    me = (await api.get("/me", headers=auth(user))).json()
    assert not me["consent"]["is_current"] and not me["onboarding_complete"]


@needs_db
async def test_settings_validation(api: httpx.AsyncClient, pool: asyncpg.Pool) -> None:
    user = await new_user(pool)
    await consent(api, user)
    for body in (
        {"home_label": "Delhi"},
        {"lat": 28.6},
        {"home_label": "Delhi", "lon": 77.2},
        {"language": "fr"},
        {"home_label": "x" * 121, "lat": 1, "lon": 1},
        {"lat": 91, "lon": 0, "home_label": "x"},
        {"unexpected": True},
    ):
        r = await api.put("/me/settings", json=body, headers=auth(user))
        assert r.status_code == 422, body

    # GPS choice: an area without a label; language alone leaves the home untouched.
    r = await api.put("/me/settings", json={"lat": 28.6, "lon": 77.2}, headers=auth(user))
    assert r.json()["home"] == {"label": None, "grid_cell": "286_772", "lat": 28.65, "lon": 77.25}
    me = (await api.put("/me/settings", json={"language": "hi"}, headers=auth(user))).json()
    assert me["home"]["grid_cell"] == "286_772" and me["language"] == "hi"


@needs_db
async def test_health_needs_consent_and_is_encrypted(
    api: httpx.AsyncClient, pool: asyncpg.Pool
) -> None:
    user = await new_user(pool)
    await consent(api, user, health=False)
    with_asthma = {**DAD, "conditions": ["asthma", "copd", "asthma"]}
    r = await api.post("/members", json=with_asthma, headers=auth(user))
    assert (r.status_code, code(r)) == (403, "health_consent_required")

    await consent(api, user, health=True)
    member = (await api.post("/members", json=with_asthma, headers=auth(user))).json()
    assert member["conditions"] == ["asthma", "copd"]
    raw = await pool.fetchval("select conditions_enc from public.member_health")
    assert b"asthma" not in bytes(raw)
    names = await pool.fetchval(
        "select count(*) from public.member_health where member_id = $1", uuid.UUID(member["id"])
    )
    assert names == 1

    # Withdrawing health consent deletes every health record.
    await consent(api, user, health=False)
    assert await pool.fetchval("select count(*) from public.member_health") == 0
    got = (await api.get(f"/members/{member['id']}", headers=auth(user))).json()
    assert got["conditions"] == []


@needs_db
async def test_member_crud_and_rules(api: httpx.AsyncClient, pool: asyncpg.Pool) -> None:
    user = await new_user(pool)
    await consent(api, user, health=True)
    child = {"nickname": "Anu", "age_band": "6_12", "conditions": ["pregnant"]}
    r = await api.post("/members", json=child, headers=auth(user))
    assert (r.status_code, code(r)) == (422, "condition_not_applicable")

    mum = {"nickname": "  Maa ", "age_band": "18_59", "conditions": ["pregnant"]}
    created = (await api.post("/members", json=mum, headers=auth(user))).json()
    assert created["nickname"] == "Maa" and created["mask_type"] == "none"
    url = f"/members/{created['id']}"

    r = await api.patch(url, json={"age_band": "6_12"}, headers=auth(user))
    assert code(r) == "condition_not_applicable"
    patched = (await api.patch(url, json={"mask_type": "n95"}, headers=auth(user))).json()
    assert patched["mask_type"] == "n95" and patched["conditions"] == ["pregnant"]
    patched = (await api.patch(url, json={"conditions": ["asthma"]}, headers=auth(user))).json()
    assert patched["conditions"] == ["asthma"]
    patched = (await api.patch(url, json={"conditions": []}, headers=auth(user))).json()
    assert patched["conditions"] == []
    assert await pool.fetchval("select count(*) from public.member_health") == 0

    for bad in (
        {"nickname": ""},
        {"nickname": "x" * 31},
        {"outdoor_minutes": 2000},
        {"commute_minutes": 601},
        {"commute_minutes": -1},
        {"mask_type": "gas_mask"},
        {"conditions": ["diabetes"]},
        {"family_id": str(uuid.uuid4())},
    ):
        assert (await api.patch(url, json=bad, headers=auth(user))).status_code == 422, bad

    assert (await api.delete(url, headers=auth(user))).status_code == 204
    assert (await api.get(url, headers=auth(user))).status_code == 404
    assert (await api.delete(url, headers=auth(user))).status_code == 404


@needs_db
async def test_member_limit(api: httpx.AsyncClient, pool: asyncpg.Pool) -> None:
    user = await new_user(pool)
    await consent(api, user)
    for i in range(MAX_MEMBERS):
        body = {"nickname": f"M{i}", "age_band": "18_59"}
        assert (await api.post("/members", json=body, headers=auth(user))).status_code == 201
    r = await api.post(
        "/members", json={"nickname": "one more", "age_band": "18_59"}, headers=auth(user)
    )
    assert (r.status_code, code(r)) == (409, "member_limit")
    assert len((await api.get("/members", headers=auth(user))).json()) == MAX_MEMBERS


@needs_db
async def test_users_cannot_reach_each_other(api: httpx.AsyncClient, pool: asyncpg.Pool) -> None:
    alice, bob = await new_user(pool), await new_user(pool)
    await consent(api, alice, health=True)
    await consent(api, bob, health=True)
    member = (
        await api.post("/members", json={**DAD, "conditions": ["heart"]}, headers=auth(alice))
    ).json()
    url = f"/members/{member['id']}"

    assert (await api.get("/members", headers=auth(bob))).json() == []
    assert (await api.get(url, headers=auth(bob))).status_code == 404
    assert (await api.patch(url, json={"nickname": "x"}, headers=auth(bob))).status_code == 404
    assert (await api.patch(url, json={"conditions": []}, headers=auth(bob))).status_code == 404
    assert (await api.delete(url, headers=auth(bob))).status_code == 404
    await consent(api, bob, health=False)  # Bob's withdrawal must not touch Alice's data

    still = (await api.get(url, headers=auth(alice))).json()
    assert still["nickname"] == "Dad" and still["conditions"] == ["heart"]


@needs_db
async def test_public_api_roles_have_no_access(pool: asyncpg.Pool) -> None:
    """Every table in public, including any a later migration adds, is closed to the API roles
    and has RLS on. The schema is built with Supabase's open default grants, so this fails if a
    revoke is missing."""
    tables = [
        r["t"]
        for r in await pool.fetch(
            "select format('public.%I', tablename) as t from pg_tables where schemaname = 'public'"
        )
    ]
    assert set(TABLES) <= set(tables)
    for table in tables:
        for role in ("anon", "authenticated"):
            for privilege in ("select", "insert", "update", "delete"):
                allowed = await pool.fetchval(
                    "select has_table_privilege($1, $2, $3)", role, table, privilege
                )
                assert not allowed, (role, table, privilege)
        rls = await pool.fetchval(
            "select relrowsecurity from pg_class where oid = $1::regclass", table
        )
        assert rls, table


@needs_db
async def test_new_tables_are_closed_by_default(pool: asyncpg.Pool) -> None:
    async with pool.acquire() as conn:
        tx = conn.transaction()
        await tx.start()
        try:
            await conn.execute("create table public.future_table (id int)")
            for role in ("anon", "authenticated"):
                assert not await conn.fetchval(
                    "select has_table_privilege($1, 'public.future_table', 'select')", role
                )
        finally:
            await tx.rollback()


@needs_db
async def test_rls_policies_scope_rows_if_privileges_were_granted(pool: asyncpg.Pool) -> None:
    """Defence in depth: even with privileges granted by mistake, a user sees only their rows."""
    alice, bob = uuid.uuid4(), uuid.uuid4()
    async with pool.acquire() as conn:
        tx = conn.transaction()
        await tx.start()
        try:
            await conn.execute("insert into auth.users (id) values ($1), ($2)", alice, bob)
            for user in (alice, bob):
                await conn.execute(
                    "insert into public.profiles (user_id, consent_version) values ($1, 'v')",
                    user,
                )
                await conn.execute("insert into public.families (owner_user_id) values ($1)", user)
            await conn.execute(
                "insert into public.members (family_id, nickname, age_band) "
                "select id, 'A', '18_59' from public.families where owner_user_id = $1",
                alice,
            )
            await conn.execute("grant select on public.members, public.families to authenticated")
            await conn.execute("set local role authenticated")
            await conn.execute("select set_config('request.jwt.claim.sub', $1, true)", str(bob))
            assert await conn.fetchval("select count(*) from public.members") == 0
            await conn.execute("select set_config('request.jwt.claim.sub', $1, true)", str(alice))
            assert await conn.fetchval("select count(*) from public.members") == 1
        finally:
            await tx.rollback()  # also undoes the grant


@needs_db
async def test_delete_account_wipes_everything(
    api: httpx.AsyncClient, pool: asyncpg.Pool, block_network: respx.MockRouter
) -> None:
    user, other = await new_user(pool), await new_user(pool)
    for u in (user, other):
        await consent(api, u, health=True)
        await api.put(
            "/me/settings", json={"home_label": "Pune", "lat": 18.5, "lon": 73.8}, headers=auth(u)
        )
        await api.post("/members", json={**DAD, "conditions": ["asthma"]}, headers=auth(u))

    admin = block_network.delete(f"{SUPABASE_URL}/auth/v1/admin/users/{user}")
    admin.respond(status_code=500)
    r = await api.delete("/me", headers=auth(user))
    assert (r.status_code, code(r)) == (502, "account_delete_partial")
    assert await pool.fetchval("select count(*) from public.profiles where user_id = $1", user) == 0

    admin.respond(status_code=200)
    assert (await api.delete("/me", headers=auth(user))).status_code == 204
    assert admin.calls.last.request.headers["apikey"] == SERVICE_KEY
    await pool.execute("delete from auth.users where id = $1", user)  # what Supabase does

    for table, column in (("public.profiles", "user_id"), ("public.families", "owner_user_id")):
        assert (
            await pool.fetchval(
                f"select count(*) from {table} where {column} = $1",  # noqa: S608
                user,
            )
            == 0
        )
    assert await pool.fetchval("select count(*) from public.members") == 1  # only `other`'s
    assert await pool.fetchval("select count(*) from public.member_health") == 1

    # A still-valid token for the deleted login cannot recreate data.
    r = await api.put("/me/consent", json={"health": False}, headers=auth(user))
    assert r.status_code == 401


@needs_db
async def test_delete_account_needs_service_key(
    app: FastAPI, api: httpx.AsyncClient, pool: asyncpg.Pool
) -> None:
    user = await new_user(pool)
    app.state.family_service.service_key = None
    r = await api.delete("/me", headers=auth(user))
    assert (r.status_code, code(r)) == (503, "account_delete_unavailable")


@needs_db
async def test_per_user_rate_limit(
    app: FastAPI, api: httpx.AsyncClient, pool: asyncpg.Pool
) -> None:
    user, other = await new_user(pool), await new_user(pool)
    app.state.limiters["me"] = RateLimiter(limit=1, window_s=60)
    assert (await api.get("/me", headers=auth(user))).status_code == 200
    assert code(await api.get("/me", headers=auth(user))) == "rate_limited"
    assert (await api.get("/me", headers=auth(other))).status_code == 200


@needs_db
@pytest.mark.parametrize("seconds_ago", [None, 301, 3600])
async def test_delete_account_needs_a_fresh_sign_in(
    api: httpx.AsyncClient, pool: asyncpg.Pool, seconds_ago: int | None
) -> None:
    user = await new_user(pool)
    await consent(api, user)
    r = await api.delete("/me", headers=auth(user, signed_in_seconds_ago=seconds_ago))
    assert r.status_code == 403 and code(r) == "reauth_required"
    assert await pool.fetchval("select count(*) from public.profiles") == 1  # nothing deleted


class _StubFamily:
    """Stands in for the family service: records whether deletion was reached."""

    def __init__(self) -> None:
        self.deleted: list[uuid.UUID] = []

    async def delete_account(self, user_id: uuid.UUID) -> None:
        self.deleted.append(user_id)


@pytest.mark.parametrize(
    ("amr", "status"),
    [
        (None, 403),
        ([{"method": "password", "timestamp": "now"}], 403),  # malformed: not a number
        ([{"method": "token_refresh", "timestamp": "fresh"}], 403),
        ([{"method": "password", "timestamp": "fresh"}], 204),
        ([{"method": "password", "timestamp": "stale"}], 403),
    ],
)
async def test_delete_gate_without_a_database(
    app: FastAPI, block_network: respx.MockRouter, amr: list[dict[str, object]] | None, status: int
) -> None:
    import time

    now = int(time.time())
    stamps = {"fresh": now - 10, "stale": now - 301}
    if amr is not None:
        amr = [{**e, "timestamp": stamps.get(str(e["timestamp"]), e["timestamp"])} for e in amr]
    block_network.get(JWKS_URL).respond(json=jwks())
    stub = _StubFamily()
    async with httpx.AsyncClient() as http:
        app.state.token_verifier = TokenVerifier(SUPABASE_URL, http)
        app.state.family_service = stub
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            user = uuid.uuid4()
            token = make_token(user, amr=amr)
            r = await client.delete("/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == status
    if status == 403:
        assert code(r) == "reauth_required" and stub.deleted == []
        assert set(r.json()["error"]) <= {"code", "message"}  # nothing about the token echoed
    else:
        assert stub.deleted == [user]


def test_authenticated_at_reads_the_latest_amr_entry() -> None:
    from datetime import UTC, datetime

    from app.auth import CurrentUser, _authenticated_at

    claims = {
        "amr": [{"method": "otp", "timestamp": 100}, {"method": "password", "timestamp": 200}]
    }
    when = _authenticated_at(claims)
    assert when == datetime.fromtimestamp(200, UTC)
    assert _authenticated_at({"amr": [{"method": "x", "timestamp": True}, "junk"]}) is None
    assert _authenticated_at({}) is None
    user = CurrentUser(id=uuid.uuid4(), authenticated_at=when)
    assert user.recently_authenticated(300, now=datetime.fromtimestamp(400, UTC))
    assert not user.recently_authenticated(300, now=datetime.fromtimestamp(600, UTC))
    assert not CurrentUser(id=uuid.uuid4()).recently_authenticated(300)


@pytest.mark.parametrize(
    "amr",
    [
        "pwd",
        {"method": "password"},
        5,
        True,
        [],
        [{"method": "password", "timestamp": "1700000000"}],
        [{"method": "password", "timestamp": None}],
        [{"method": "password"}],
        [["password", 1700000000]],
        [{"method": "password", "timestamp": 1e20}],
        [{"method": "password", "timestamp": float("inf")}],
        [{"method": "token_refresh", "timestamp": 1700000000}],
        [{"method": "anonymous", "timestamp": 1700000000}],
        [{"method": "oauth", "timestamp": 1700000000}],
    ],
)
def test_odd_or_passwordless_amr_is_no_fresh_sign_in(amr: object) -> None:
    from app.auth import _authenticated_at

    assert _authenticated_at({"amr": amr}) is None


def test_amr_keeps_good_entries_among_bad_ones() -> None:
    from datetime import UTC, datetime

    from app.auth import _authenticated_at

    claims = {
        "amr": [
            {"method": "password", "timestamp": "1700000000"},
            {"method": "token_refresh", "timestamp": 1800000000},
            {"method": "password", "timestamp": 200.5},
        ]
    }
    assert _authenticated_at(claims) == datetime.fromtimestamp(200.5, UTC)


def test_recently_authenticated_edges() -> None:
    from datetime import UTC, datetime

    from app.auth import LEEWAY_S, CurrentUser

    signed_in = datetime.fromtimestamp(10_000, UTC)
    user = CurrentUser(id=uuid.uuid4(), authenticated_at=signed_in)
    at = lambda s: datetime.fromtimestamp(10_000 + s, UTC)  # noqa: E731
    assert user.recently_authenticated(300, now=at(300))
    assert not user.recently_authenticated(300, now=at(300.001))
    assert user.recently_authenticated(300, now=at(-LEEWAY_S))  # clock skew allowed
    assert not user.recently_authenticated(300, now=at(-LEEWAY_S - 1))  # from the future


# ---- P7: usual day, the two health answers, purifier, AI explanations setting -------------

WALK = {"kind": "walk", "start_hour": 6, "minutes": 45, "effort": "moderate"}
OFFICE = {"kind": "office", "start_hour": 9, "minutes": 480, "effort": "light"}


@needs_db
async def test_routine_is_saved_in_order_and_validated(
    api: httpx.AsyncClient, pool: asyncpg.Pool
) -> None:
    user = await new_user(pool)
    await consent(api, user)
    body = {**DAD, "routine": [OFFICE, WALK], "sleeps_in_purifier_room": True}
    member = (await api.post("/members", json=body, headers=auth(user))).json()
    assert member["routine"] == [WALK, OFFICE]  # stored in order of the day
    assert member["sleeps_in_purifier_room"] is True
    for routine in (
        [WALK] * 7,
        [{**WALK, "start_hour": 24}],
        [{**WALK, "minutes": 5}],
        [{**WALK, "kind": "nap"}],
        [{**WALK, "effort": "extreme"}],
        [{**WALK, "where": "Lodhi Garden"}],  # no places, only kinds and hours
    ):
        r = await api.patch(
            f"/members/{member['id']}", json={"routine": routine}, headers=auth(user)
        )
        assert r.status_code == 422, routine
    r = await api.patch(f"/members/{member['id']}", json={"routine": []}, headers=auth(user))
    assert r.json()["routine"] == [] and r.json()["nickname"] == "Dad"


@needs_db
async def test_health_answers_need_consent_are_encrypted_and_deleted(
    api: httpx.AsyncClient, pool: asyncpg.Pool
) -> None:
    user = await new_user(pool)
    await consent(api, user, health=False)
    r = await api.post("/members", json={**DAD, "reliever_inhaler": True}, headers=auth(user))
    assert (r.status_code, code(r)) == (403, "health_consent_required")

    await consent(api, user, health=True)
    body = {**DAD, "reliever_inhaler": True, "breathless_easily": True}
    member = (await api.post("/members", json=body, headers=auth(user))).json()
    assert member["reliever_inhaler"] and member["breathless_easily"]
    assert member["conditions"] == []
    raw = bytes(await pool.fetchval("select conditions_enc from public.member_health"))
    assert b"inhaler" not in raw and b"breathless" not in raw

    # Changing something else keeps them; clearing both (no conditions) removes the record.
    url = f"/members/{member['id']}"
    kept = (await api.patch(url, json={"commute_minutes": 30}, headers=auth(user))).json()
    assert kept["reliever_inhaler"] and kept["breathless_easily"]
    cleared = (
        await api.patch(
            url, json={"reliever_inhaler": False, "breathless_easily": False}, headers=auth(user)
        )
    ).json()
    assert not cleared["reliever_inhaler"] and not cleared["breathless_easily"]
    assert await pool.fetchval("select count(*) from public.member_health") == 0

    # Health consent off deletes them with the conditions, and saved AI explanations too.
    await api.patch(url, json={"reliever_inhaler": True}, headers=auth(user))
    await pool.execute(
        "insert into public.plan_stories (member_id, user_id, day, language, plan_hash, story_enc)"
        " values ($1, $2, current_date, 'en', $3, $4)",
        uuid.UUID(member["id"]),
        user,
        "h" * 32,
        b"x",
    )
    await consent(api, user, health=False)
    assert await pool.fetchval("select count(*) from public.member_health") == 0
    assert await pool.fetchval("select count(*) from public.plan_stories") == 0
    got = (await api.get(url, headers=auth(user))).json()
    assert not got["reliever_inhaler"] and not got["breathless_easily"]


@needs_db
async def test_purifier_and_ai_setting(api: httpx.AsyncClient, pool: asyncpg.Pool) -> None:
    user = await new_user(pool)
    me = await consent_me(api, user)
    assert me["purifier"] is None and me["ai_explanations"] is True

    purifier = {"cadr_m3h": 250, "room_m2": 12}
    me = (await api.put("/me/settings", json={"purifier": purifier}, headers=auth(user))).json()
    assert me["purifier"] == purifier
    me = (await api.put("/me/settings", json={"language": "hi"}, headers=auth(user))).json()
    assert me["purifier"] == purifier  # untouched by other changes
    for bad in ({"cadr_m3h": 5, "room_m2": 12}, {"cadr_m3h": 250, "room_m2": 500}):
        r = await api.put("/me/settings", json={"purifier": bad}, headers=auth(user))
        assert r.status_code == 422, bad
    me = (await api.put("/me/settings", json={"remove_purifier": True}, headers=auth(user))).json()
    assert me["purifier"] is None

    member = (await api.post("/members", json=DAD, headers=auth(user))).json()
    await pool.execute(
        "insert into public.plan_stories (member_id, user_id, day, language, plan_hash, story_enc)"
        " values ($1, $2, current_date, 'en', $3, $4)",
        uuid.UUID(member["id"]),
        user,
        "h" * 32,
        b"x",
    )
    me = (await api.put("/me/settings", json={"ai_explanations": False}, headers=auth(user))).json()
    assert me["ai_explanations"] is False
    assert await pool.fetchval("select count(*) from public.plan_stories") == 0  # removed too


async def consent_me(api: httpx.AsyncClient, user: uuid.UUID) -> dict[str, object]:
    r = await api.put("/me/consent", json={"health": False}, headers=auth(user))
    assert r.status_code == 200
    data: dict[str, object] = r.json()
    return data
