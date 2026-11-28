"""P7: AI-written explanations on a member's plan page (facts, checks, cache, Groq only)."""

import json
import uuid
from collections.abc import AsyncIterator
from datetime import timedelta

import asyncpg
import httpx
import pytest
import respx
from fastapi import FastAPI

from app.crypto import HealthCipher
from app.db.stories import StoryRepo
from app.llm import config as llm_config
from app.llm.gateway import Gateway
from app.llm.quota import QuotaTracker
from app.models.family import RoutineItem
from app.orchestrator import story as writer
from app.services.stories import StoryService
from tests.family_fixtures import HEALTH_KEY, JWKS_URL, auth, jwks
from tests.test_air_service import mock_open_meteo
from tests.test_chat_api import KEYS, FakeAI, completion
from tests.test_compute_plan import DAY, IST, MIDNIGHT, day_hours, member, plan_for, window
from tests.test_family_api import needs_db
from tests.test_plans_api import family, install_plans

WALK = {"kind": "walk", "start_hour": 6, "minutes": 60, "effort": "moderate"}


def walker_plan(**overrides: object):  # type: ignore[no-untyped-def]
    m = member(
        nickname="Dadaji",
        age_band="60_plus",
        conditions=["asthma"],
        reliever_inhaler=True,
        routine=[RoutineItem.model_validate(WALK).model_dump()],
        **overrides,
    )
    plan = plan_for(m, day_hours({6: 250, 15: 80}), window(15, 80))
    return m, plan


def good_answer() -> dict[str, object]:
    return {
        "brief": "A smoggy morning for member A, so keep the walk for the afternoon.",
        "routine": ["Move the walk to 15:00, when the air is cleaner."],
        "why": {
            "going_out": "The air is cleanest in the afternoon.",
            "mask": "A well-fitted N95 keeps out most of the fine smoke.",
        },
    }


# ---- facts and the cache key ---------------------------------------------------------------


def test_facts_are_anonymised_and_carry_no_air_numbers() -> None:
    m, plan = walker_plan()
    facts = writer.facts_for(m, plan, "today", IST)
    text = json.dumps(facts, ensure_ascii=False)
    assert "Dadaji" not in text and facts["person"] == "member A"
    assert facts["age_group"] == "60+" and facts["write_to"] == "caregiver"
    assert "uses a reliever inhaler" in facts["health_details_shared"]
    assert "a lung condition (asthma)" in facts["health_details_shared"]
    assert facts["routine"][0]["new_time"] == "15:00\u201316:00"
    assert "250" not in text and "80" not in text  # categories, never AQI or PM2.5 values
    assert "mean_aqi" not in text and "pm25" not in text


def test_hash_follows_the_advice_not_the_hourly_numbers() -> None:
    m, plan = walker_plan()
    base = writer.plan_hash(writer.facts_for(m, plan, "today", IST), "en")
    # Same categories and decisions, different AQI values: same key (no new AI call).
    nudged = plan_for(m, day_hours({6: 240, 15: 85}), window(15, 85))
    assert writer.plan_hash(writer.facts_for(m, nudged, "today", IST), "en") == base
    # Different decision or language: a new key.
    clean = plan_for(m, day_hours({h: 40 for h in range(24)}), window(15, 40))
    assert writer.plan_hash(writer.facts_for(m, clean, "today", IST), "en") != base
    assert writer.plan_hash(writer.facts_for(m, plan, "today", IST), "hi") != base


# ---- field checks --------------------------------------------------------------------------


def test_good_answer_passes() -> None:
    m, plan = walker_plan()
    facts = writer.facts_for(m, plan, "today", IST)
    got = writer.check(good_answer(), facts, plan, "en")
    assert got.brief and got.routine == ["Move the walk to 15:00, when the air is cleaner."]
    assert set(got.why) == {"going_out", "mask"}


@pytest.mark.parametrize(
    "bad",
    [
        "Take two puffs of the inhaler before the walk.",
        "Use the inhaler before going out.",
        "This smog can cause a cough; a doctor may diagnose asthma.",
        "Salbutamol helps on days like this.",
        "The afternoon is completely safe for member A.",
        "AQI will drop to 120 by evening.",  # a number the facts don't have
        "Walk at 16:30 instead.",  # a time the facts don't have
        "Buy a better purifier brand.",
        "Fever and cough mean you should rest.",
    ],
)
def test_bad_fields_are_dropped(bad: str) -> None:
    m, plan = walker_plan()
    facts = writer.facts_for(m, plan, "today", IST)
    got = writer.check({**good_answer(), "brief": bad}, facts, plan, "en")
    assert got.brief is None
    assert got.why  # the other fields survive


def test_a_move_must_name_the_new_time() -> None:
    m, plan = walker_plan()
    facts = writer.facts_for(m, plan, "today", IST)
    got = writer.check({"routine": ["Move the walk to later today."]}, facts, plan, "en")
    assert got.routine == []


def test_no_encouragement_on_a_stay_in_day() -> None:
    m = member(age_band="60_plus")
    plan = plan_for(m, day_hours({h: 450 for h in range(24)}), None)
    assert plan.outdoor == "avoid"
    facts = writer.facts_for(m, plan, "today", IST)
    raw = {"brief": "A good time to step out for some air.", "why": {"going_out": "Fine day."}}
    got = writer.check(raw, facts, plan, "en")
    assert got.brief is None


def test_hindi_must_be_hindi() -> None:
    m, plan = walker_plan()
    facts = writer.facts_for(m, plan, "today", IST)
    got = writer.check(good_answer(), facts, plan, "hi")
    assert got.brief is None and got.why == {}
    hindi = {"brief": "सुबह हवा बहुत ख़राब है, इसलिए सैर दोपहर में करें।"}
    assert writer.check(hindi, facts, plan, "hi").brief == hindi["brief"]


def test_outlook_facts_use_weekday_names() -> None:
    from app.models.plan import OutlookDay

    m, plan = walker_plan()
    plan = plan.model_copy(
        update={
            "outlook": [
                OutlookDay(
                    date=DAY + timedelta(days=i),
                    max_risk="high",
                    max_category="moderate",
                    best_window=None,
                    less_certain=i > 2,
                )
                for i in range(5)
            ]
        }
    )
    facts = writer.facts_for(m, plan, "today", IST)
    assert [d["day"] for d in facts["next_days"]] == ["Sunday", "Monday", "Tuesday", "Wednesday"]
    assert MIDNIGHT.date().isoformat() not in json.dumps(facts)


# ---- the endpoint -------------------------------------------------------------------------


def install_stories(app: FastAPI, pool: asyncpg.Pool | None, http: httpx.AsyncClient) -> None:
    install_plans(app, pool, http)
    config = llm_config.load()
    app.state.story_service = StoryService(
        plans=app.state.plan_service,
        gateway=Gateway(config, dict(KEYS), http, QuotaTracker(config)),
        repo=StoryRepo(pool),
        cipher=HealthCipher(HEALTH_KEY),
    )


@pytest.fixture
def ai(block_network: respx.MockRouter) -> FakeAI:
    block_network.get(JWKS_URL).respond(json=jwks())
    mock_open_meteo(block_network)
    return FakeAI(block_network)


@pytest.fixture
async def api(app: FastAPI, pool: asyncpg.Pool, ai: FakeAI) -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient() as http:
        install_stories(app, pool, http)
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield client


DADAJI = {
    "nickname": "Dadaji",
    "age_band": "60_plus",
    "conditions": ["asthma"],
    "reliever_inhaler": True,
    "routine": [WALK],
}


def story_url(member_id: str, language: str = "en") -> str:
    return f"/plans/{member_id}/story?day=today&language={language}"


@needs_db
async def test_story_is_written_once_on_groq_and_saved_encrypted(
    api: httpx.AsyncClient, pool: asyncpg.Pool, ai: FakeAI
) -> None:
    user, (dadaji,) = await family(api, pool, DADAJI)
    ai.answers["groq"] = lambda: completion(json.dumps({"brief": "member A: a calm day plan."}))
    r = await api.get(story_url(dadaji), headers=auth(user))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["source"] == "ai" and body["disclaimer"] is True
    assert body["story"]["brief"] == "Dadaji: a calm day plan."  # name restored after the AI
    assert ai.calls["groq"].call_count == 1
    assert ai.calls["gemini"].call_count == 0 and ai.calls["openrouter"].call_count == 0
    sent = ai.outgoing_text()
    assert "Dadaji" not in sent and "member A" in sent and "60+" in sent
    assert "Delhi" not in sent and "28.6" not in sent
    raw = bytes(await pool.fetchval("select story_enc from public.plan_stories"))
    assert b"calm day" not in raw

    # Opening the page again: the saved story, no new AI call.
    again = (await api.get(story_url(dadaji), headers=auth(user))).json()
    assert again["story"] == body["story"] and ai.calls["groq"].call_count == 1
    # Hindi is its own story.
    ai.answers["groq"] = lambda: completion(json.dumps({"brief": "आज का दिन शांत है।"}))
    hindi = (await api.get(story_url(dadaji, "hi"), headers=auth(user))).json()
    assert hindi["story"]["brief"] == "आज का दिन शांत है।" and ai.calls["groq"].call_count == 2


@needs_db
async def test_groq_down_means_unavailable_never_another_provider(
    api: httpx.AsyncClient, pool: asyncpg.Pool, ai: FakeAI
) -> None:
    user, (dadaji,) = await family(api, pool, DADAJI)
    ai.answers["groq"] = lambda: httpx.Response(503)
    body = (await api.get(story_url(dadaji), headers=auth(user))).json()
    assert body["source"] == "unavailable" and body["story"]["brief"] is None
    assert ai.calls["gemini"].call_count == 0 and ai.calls["openrouter"].call_count == 0
    assert await pool.fetchval("select count(*) from public.plan_stories") == 0


@needs_db
async def test_rejected_answer_is_unavailable(
    api: httpx.AsyncClient, pool: asyncpg.Pool, ai: FakeAI
) -> None:
    user, (dadaji,) = await family(api, pool, DADAJI)
    for reply in ("not json at all", json.dumps({"brief": "Take 2 puffs of salbutamol."})):
        ai.answers["groq"] = lambda reply=reply: completion(reply)  # type: ignore[misc]
        body = (await api.get(story_url(dadaji), headers=auth(user))).json()
        assert body["source"] == "unavailable"


@needs_db
async def test_story_off_in_settings_and_private(
    api: httpx.AsyncClient, pool: asyncpg.Pool, ai: FakeAI
) -> None:
    user, (dadaji,) = await family(api, pool, DADAJI)
    await api.put("/me/settings", json={"ai_explanations": False}, headers=auth(user))
    body = (await api.get(story_url(dadaji), headers=auth(user))).json()
    assert body["source"] == "off" and ai.total == 0

    other, _ = await family(api, pool)
    r = await api.get(story_url(dadaji), headers=auth(other))
    assert r.status_code == 404
    r = await api.get(story_url(str(uuid.uuid4())), headers=auth(user))
    assert r.status_code == 404
    r = await api.get(f"/plans/{dadaji}/story?language=fr", headers=auth(user))
    assert r.status_code == 422


@needs_db
async def test_expired_stories_are_purged(pool: asyncpg.Pool, api: httpx.AsyncClient) -> None:
    user, (dadaji,) = await family(api, pool, DADAJI)
    await pool.execute(
        "insert into public.plan_stories (member_id, user_id, day, language, plan_hash, "
        "story_enc, created_at) values ($1, $2, current_date - 3, 'en', $3, $4, "
        "now() - interval '3 days')",
        uuid.UUID(dadaji),
        user,
        "h" * 32,
        b"x",
    )
    assert await StoryRepo(pool).delete_expired() == 1


# ---- review fixes ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad",
    [
        "इनहेलर का इस्तेमाल करें।",
        "Keep the inhaler handy and use it often.",
        "If you feel short of breath, stop.",
        "Smog can trigger an asthma attack.",
        "Use a nebuliser at night.",
        "कोई जोखिम नहीं है।",
        "This is a safe time for a walk.",
        "साँस फूले तो रुक जाएँ।",
    ],
)
def test_more_unsafe_wording_is_dropped(bad: str) -> None:
    m, plan = walker_plan()
    facts = writer.facts_for(m, plan, "today", IST)
    language = "hi" if any("ऀ" <= ch <= "ॿ" for ch in bad) else "en"
    assert writer.check({"brief": bad}, facts, plan, language).brief is None


def test_stay_in_day_checks_are_even_across_languages() -> None:
    m = member(age_band="60_plus")
    plan = plan_for(m, day_hours({h: 450 for h in range(24)}), window(15, 450))
    assert plan.outdoor == "avoid"
    facts = writer.facts_for(m, plan, "today", IST)
    ok_hi = "आज बाहर न जाएँ; सबसे अच्छा समय भी धुएँ वाला है।"
    assert writer.check({"brief": ok_hi}, facts, plan, "hi").brief == ok_hi
    for bad in ("A great window to get out.", "Go ahead with the walk."):
        assert writer.check({"brief": bad}, facts, plan, "en").brief is None
    assert writer.check({"brief": "आज बढ़िया दिन है।"}, facts, plan, "hi").brief is None


def test_travel_facts_name_the_mask_and_moves_can_keep_short() -> None:
    m = member(
        age_band="0_5",
        routine=[RoutineItem.model_validate({**WALK, "kind": "travel_out"}).model_dump()],
    )
    plan = plan_for(m, day_hours({h: 250 for h in range(24)}), None)
    facts = writer.facts_for(m, plan, "today", IST)
    assert facts["routine"][0]["on_the_way"].startswith("Masks aren't advised under 6")
    m2 = member(age_band="60_plus", routine=[RoutineItem.model_validate(WALK).model_dump()])
    plan2 = plan_for(m2, day_hours({6: 250}), None)
    facts2 = writer.facts_for(m2, plan2, "today", IST)
    assert facts2["routine"][0]["decision"] == "move it to the new time and keep it short"


@needs_db
async def test_saved_key_is_a_keyed_digest(
    api: httpx.AsyncClient, pool: asyncpg.Pool, ai: FakeAI
) -> None:
    import hashlib

    user, (dadaji,) = await family(api, pool, DADAJI)
    ai.answers["groq"] = lambda: completion(json.dumps({"brief": "member A: a calm plan."}))
    await api.get(story_url(dadaji), headers=auth(user))
    stored = await pool.fetchval("select plan_hash from public.plan_stories")
    assert len(stored) == 64
    # Not the plain SHA-256 of anything guessable: a fresh plain hash never matches it.
    assert stored != hashlib.sha256(b"").hexdigest()


@needs_db
async def test_tomorrow_has_its_own_story_and_outlook_starts_after_it(
    api: httpx.AsyncClient, pool: asyncpg.Pool, ai: FakeAI
) -> None:
    user, (dadaji,) = await family(api, pool, DADAJI)
    ai.answers["groq"] = lambda: completion(json.dumps({"brief": "member A: tomorrow's plan."}))
    plan = (await api.get(f"/plans/{dadaji}?day=tomorrow", headers=auth(user))).json()
    assert plan["plan"]["outlook"][0]["date"] == plan["plan"]["date"]
    today = (await api.get(story_url(dadaji), headers=auth(user))).json()
    tomorrow = (
        await api.get(f"/plans/{dadaji}/story?day=tomorrow&language=en", headers=auth(user))
    ).json()
    assert tomorrow["date"] != today["date"]
    assert await pool.fetchval("select count(*) from public.plan_stories") == 2
    sent = json.loads(ai.bodies[-1]["messages"][1]["content"])["facts"]
    weekdays = [d["day"] for d in sent.get("next_days", [])]
    import datetime as dt

    tomorrow_name = writer.WEEKDAYS[dt.date.fromisoformat(tomorrow["date"]).weekday()]
    assert tomorrow_name not in weekdays


@needs_db
async def test_story_not_saved_when_the_member_changed_meanwhile(
    pool: asyncpg.Pool, api: httpx.AsyncClient
) -> None:
    import datetime as dt

    user, (dadaji,) = await family(api, pool, DADAJI)
    repo = StoryRepo(pool)
    member_id = uuid.UUID(dadaji)
    version = await repo.member_version(user, member_id)
    today = dt.date.today()
    await api.patch(f"/members/{dadaji}", json={"breathless_easily": True}, headers=auth(user))
    saved = await repo.put(
        user, member_id, today, "en", "h" * 64, b"x", member_version=version, uses_health=True
    )
    assert saved is False
    # Another user's member is never written, even with its current version.
    other, _ = await family(api, pool)
    current = await repo.member_version(user, member_id)
    assert (
        await repo.put(
            other,
            member_id,
            today,
            "en",
            "h" * 64,
            b"x",
            member_version=current,
            uses_health=False,
        )
        is False
    )
    assert await repo.member_version(other, member_id) is None


@needs_db
async def test_health_edit_removes_only_that_members_stories(
    api: httpx.AsyncClient, pool: asyncpg.Pool, ai: FakeAI
) -> None:
    user, (dadaji, asha) = await family(
        api, pool, DADAJI, {"nickname": "Asha", "age_band": "18_59"}
    )
    ai.answers["groq"] = lambda: completion(json.dumps({"brief": "member A: a calm plan."}))
    for member_id in (dadaji, asha):
        await api.get(story_url(member_id), headers=auth(user))
    assert await pool.fetchval("select count(*) from public.plan_stories") == 2
    await api.patch(f"/members/{dadaji}", json={"conditions": []}, headers=auth(user))
    left = await pool.fetch("select member_id from public.plan_stories")
    assert [str(r["member_id"]) for r in left] == [asha]
    await api.delete(f"/members/{asha}", headers=auth(user))
    assert await pool.fetchval("select count(*) from public.plan_stories") == 0


@needs_db
async def test_daily_cap_and_chat_reserve_stop_ai_calls(
    app: FastAPI, api: httpx.AsyncClient, pool: asyncpg.Pool, ai: FakeAI
) -> None:
    import datetime as dt

    from app.services import stories as stories_module

    user, (dadaji,) = await family(api, pool, DADAJI)
    await pool.execute(
        "insert into public.story_usage (user_id, day, calls) values ($1, $2, $3)",
        user,
        dt.datetime.now(dt.UTC).date(),
        stories_module.DAILY_STORY_CALLS,
    )
    body = (await api.get(story_url(dadaji), headers=auth(user))).json()
    assert body["source"] == "unavailable" and ai.total == 0

    other, (mid,) = await family(api, pool, DADAJI)
    quota = app.state.story_service.gateway.quota
    for name in app.state.story_service.gateway.config.roles["health_answer"]:
        day = await quota._day(name)
        day.requests = quota.config.models[name].requests_per_day  # nearly used up
    body = (await api.get(story_url(mid), headers=auth(other))).json()
    assert body["source"] == "unavailable" and ai.total == 0


@needs_db
async def test_without_the_key_nothing_is_saved(
    app: FastAPI, api: httpx.AsyncClient, pool: asyncpg.Pool, ai: FakeAI
) -> None:
    user, (dadaji,) = await family(api, pool, DADAJI)
    app.state.story_service.cipher = HealthCipher(None)
    ai.answers["groq"] = lambda: completion(json.dumps({"brief": "member A: a calm plan."}))
    first = (await api.get(story_url(dadaji), headers=auth(user))).json()
    assert first["source"] == "ai"
    assert await pool.fetchval("select count(*) from public.plan_stories") == 0
    await api.get(story_url(dadaji), headers=auth(user))
    assert ai.calls["groq"].call_count == 2  # nothing saved, so written again


@needs_db
async def test_purge_runs_on_saved_stories_too(
    app: FastAPI, api: httpx.AsyncClient, pool: asyncpg.Pool, ai: FakeAI
) -> None:
    user, (dadaji,) = await family(api, pool, DADAJI)
    service = app.state.story_service
    calls: list[int] = []

    async def counting() -> int:
        calls.append(1)
        return 0

    service.repo.delete_expired = counting  # type: ignore[method-assign]
    ai.answers["groq"] = lambda: completion(json.dumps({"brief": "member A: a calm plan."}))
    await api.get(story_url(dadaji), headers=auth(user))
    service._last_purge = None
    await api.get(story_url(dadaji), headers=auth(user))  # a saved story
    assert len(calls) == 2
    await api.get(story_url(dadaji), headers=auth(user))  # within the hour: no second purge
    assert len(calls) == 2
