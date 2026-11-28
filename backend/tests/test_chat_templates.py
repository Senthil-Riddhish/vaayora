# ruff: noqa: RUF001  (expected user-facing text contains en dashes)
"""No-AI answers, facts and charts for every intent in English and Hindi, plus the text-sync
check and the number guard. Air data comes from the mocked Open-Meteo fixture."""

import json
import uuid
from datetime import UTC, datetime, timedelta, tzinfo
from pathlib import Path

import httpx
import pytest
import respx

from app.compute.grid import to_cell
from app.db.cache import MemoryCache
from app.llm.privacy import Anonymiser
from app.models.air import DayOutlook
from app.models.chat import Intent, IntentPlan
from app.models.family import Member
from app.orchestrator import executor, formatter, templates
from app.orchestrator.executor import Gathered
from app.orchestrator.text import t
from app.orchestrator.validator import allowed_numbers, has_devanagari, unknown_numbers
from app.services import air as air_service
from app.services.air import AirService
from app.tools.base import RetryPolicy
from tests.test_air_service import mock_open_meteo

CELL = to_cell(28.6139, 77.2090)
ROOT = Path(__file__).resolve().parents[2]


async def _no_sleep(_: float) -> None:
    return None


def member(nickname: str, **overrides: object) -> Member:
    base: dict[str, object] = {
        "id": uuid.uuid4(),
        "nickname": nickname,
        "age_band": "18_59",
        "commute_mode": "car",
        "commute_minutes": 60,
        "outdoor_minutes": 30,
        "mask_type": "none",
        "conditions": [],
        "created_at": datetime(2026, 11, 1, tzinfo=UTC),
    }
    base.update(overrides)
    return Member.model_validate(base)


@pytest.fixture
async def air(block_network: respx.MockRouter) -> AirService:
    mock_open_meteo(block_network)
    return AirService(
        client=httpx.AsyncClient(),
        cache=MemoryCache(),
        openaq_key=None,
        retry=RetryPolicy(attempts=1, sleep=_no_sleep),
    )


async def gathered(
    air: AirService, intent: Intent, members: list[Member] | None = None, **plan: object
) -> tuple[Gathered, dict[str, str]]:
    members = members or []
    anonymiser = Anonymiser([m.nickname for m in members])
    labels = {str(m.id): anonymiser.by_position[i] for i, m in enumerate(members)}
    data = await executor.gather(
        IntentPlan(intent=intent, **plan),  # type: ignore[arg-type]
        air=air,
        cell=CELL,
        members=members,
        labels=labels,
    )
    return data, labels


def test_chat_text_matches_the_frontend_translations() -> None:
    """Run `python scripts/sync_chat_text.py` after changing shared wording."""
    backend = json.loads((ROOT / "backend/app/orchestrator/text.json").read_text("utf-8"))
    for lang in ("en", "hi"):
        frontend = json.loads((ROOT / f"frontend/src/i18n/{lang}.json").read_text("utf-8"))
        for section in (
            "ageBand",
            "commute",
            "mask",
            "risk",
            "outdoor",
            "outdoorWindow",
            "maskAdvice",
            "note",
            "indoor",
            "option",
            "disclaimer",
        ):
            assert backend[lang][section] == frontend[section], (lang, section)
        assert backend[lang]["category"] == frontend["aqi"]["category"]
        assert backend[lang]["why"] == frontend["aqi"]["why"]
        assert set(backend["en"]["chat"]) == set(backend["hi"]["chat"])


def test_text_lookup() -> None:
    assert t("en", "indoor.windows_closed_peak", start="18:00", end="20:00") == (
        "Keep windows shut during the worst hours (18:00–20:00)."
    )
    assert t("en", "chat.forMember", name="Asha") == "For Asha:"
    assert t("en", "chat.forMember") == "For {name}:"  # missing value left visible
    with pytest.raises(KeyError):
        t("en", "chat")


@pytest.mark.parametrize("language", ["en", "hi"])
@pytest.mark.parametrize(
    "intent",
    [
        "aqi_now",
        "forecast",
        "explain_why",
        "activity_timing",
        "mask_advice",
        "school_office",
        "indoor_tips",
        "health_concern",
        "impact_choice",
        "general",
        "purifier",
        "greeting",
        "out_of_scope",
    ],
)
async def test_every_intent_has_a_template(air: AirService, intent: Intent, language: str) -> None:
    family = [
        member("Dad", age_band="60_plus", conditions=["copd"]),
        member("Asha", age_band="6_12", commute_mode="bus"),
    ]
    data, _ = await gathered(air, intent, family)
    reply = templates.reply(intent, data, language, signed_in=True)  # type: ignore[arg-type]
    assert reply and "{" not in reply
    if language == "hi":
        assert has_devanagari(reply)
    if intent in ("activity_timing", "mask_advice", "school_office", "health_concern"):
        assert "Dad" in reply and "Asha" in reply


async def test_aqi_and_why_lines(air: AirService) -> None:
    data, _ = await gathered(air, "explain_why")
    reply = templates.reply("explain_why", data, "en", signed_in=False)
    assert reply.startswith("Air now: Very poor, AQI 351. Main pollutant: PM2.5.")
    assert "trapping pollution" in reply or "local emissions" in reply


async def test_guest_gets_a_healthy_adult_and_a_sign_in_line(air: AirService) -> None:
    data, _ = await gathered(air, "activity_timing", when="tomorrow")
    assert data.day == "tomorrow" and data.people[0].label is None
    reply = templates.reply("activity_timing", data, "en", signed_in=False)
    assert reply.startswith("Tomorrow:") and "For a healthy adult:" in reply
    assert reply.endswith("Sign in for a plan made for your family.")
    assert "This is general advice." in reply
    facts = formatter.facts_for(data, "en", signed_in=False)
    assert facts["people"][0]["who"] == "a healthy adult" and "age_group" not in facts["people"][0]
    chart = formatter.chart_for(data, "en")
    assert chart is not None and chart.kind == "risk" and chart.title.startswith("a healthy adult")


async def test_family_facts_use_labels_and_chart_for_several_people_is_aqi(
    air: AirService,
) -> None:
    family = [
        member("Dad", age_band="60_plus", conditions=["heart"]),
        member("Asha", age_band="6_12"),
    ]
    data, labels = await gathered(air, "activity_timing", family)
    facts = formatter.facts_for(data, "en", signed_in=True)
    assert [p["who"] for p in facts["people"]] == ["member A", "member B"]
    assert facts["people"][0]["health"] == ["a heart condition"]
    assert "Dad" not in json.dumps(facts) and sorted(labels.values()) == ["member A", "member B"]
    chart = formatter.chart_for(data, "en")
    assert (
        chart is not None and chart.kind == "aqi" and chart.title == "Hourly AQI (estimate), today"
    )
    assert data.personal


async def test_named_member_only(air: AirService) -> None:
    family = [member("Dad"), member("Asha", age_band="6_12")]
    data, _ = await gathered(air, "mask_advice", family, member="member B")
    assert [p.member.nickname for p in data.people] == ["Asha"]
    assert data.people[0].plan.hourly  # one person: hourly risk for the chart


async def test_impact_lines(air: AirService) -> None:
    walker = member("Mum", commute_mode="walk")
    data, _ = await gathered(air, "impact_choice", [member("Dad"), walker])
    reply = templates.reply("impact_choice", data, "en", signed_in=True)
    assert "Biggest saving for Dad: Take the metro" in reply
    assert "There's no travel to change for Mum." in reply
    empty, _ = await gathered(air, "impact_choice", [])
    assert templates.reply("impact_choice", empty, "en", signed_in=True).startswith("Add family")


async def test_indoor_tips_are_said_once(air: AirService) -> None:
    data, _ = await gathered(air, "indoor_tips", [member("Dad"), member("Mum")])
    reply = templates.reply("indoor_tips", data, "en", signed_in=True)
    assert reply.count("Avoid smoke indoors") == 1


async def test_no_data_and_no_window(air: AirService, block_network: respx.MockRouter) -> None:
    data, _ = await gathered(air, "forecast")
    assert data.outlook is not None
    data.outlook = DayOutlook(
        date=data.outlook.date,
        max_aqi=300,
        max_category="poor",
        best_window=None,
        no_window_reason="past",
    )
    assert "No clean daytime window left" in templates.reply(
        "forecast", data, "en", signed_in=False
    )
    data.outlook = data.outlook.model_copy(update={"max_aqi": None, "max_category": None})
    assert (
        templates.reply("forecast", data, "en", signed_in=False)
        == "There's no forecast for today yet."
    )

    block_network.routes.clear()
    mock_open_meteo(block_network, ok=False)
    down = AirService(
        client=httpx.AsyncClient(),
        cache=MemoryCache(),
        openaq_key=None,
        retry=RetryPolicy(attempts=1, sleep=_no_sleep),
    )
    missing, _ = await gathered(down, "aqi_now")
    assert missing.missing and missing.now is None
    assert templates.reply("aqi_now", missing, "hi", signed_in=False) == t("hi", "chat.noData")
    assert formatter.chart_for(missing, "en") is None and formatter.sources_for(missing) == []


async def test_stale_reading_is_flagged(air: AirService) -> None:
    data, _ = await gathered(air, "aqi_now")
    assert data.now is not None
    data.now = data.now.model_copy(
        update={"is_stale": True, "observed_at": datetime.now(UTC) - timedelta(hours=3)}
    )
    assert "more than 2 hours old" in templates.reply("aqi_now", data, "en", signed_in=False)
    facts = formatter.facts_for(data, "en", signed_in=False)
    assert facts["air_now"]["is_older_than_2_hours"] is True


# ---------- number guard ----------


def test_number_guard() -> None:
    facts = {"air_now": {"aqi": 351}, "day": {"cleanest_time": "15:00–17:00", "cleanest_aqi": 180}}
    allowed = allowed_numbers(facts)
    assert allowed == {"351", "180"}  # times are checked as whole times, not loose digits
    assert unknown_numbers("best at 15:30", facts) == {"15:30"}
    assert unknown_numbers("AQI 15", facts) == {"15"}  # can't ride on "15:00"
    assert unknown_numbers("112 hours", facts) == {"112"}  # 112 only as the emergency number
    assert unknown_numbers("in an emergency, call 112", facts) == set()
    assert unknown_numbers("AQI one hundred fifty", facts) == {"hundred", "fifty"}
    assert unknown_numbers("पचास के आसपास", facts) == {"पचास"}
    assert unknown_numbers("AQI 351 now; best 3–5 pm (AQI 180). Call 112.", facts) == set()
    assert unknown_numbers("best 3 to 5 pm, N95, PM2.5, PM10, 60+, under 6", facts) == set()
    assert unknown_numbers("शाम 5 बजे तक साफ़", facts) == set()
    assert unknown_numbers("go out after 6 pm", facts) == {"6pm"}
    assert unknown_numbers("3 am is cleanest", facts) == {"3am"}  # am/pm swapped
    assert unknown_numbers("सुबह 5 बजे", facts) == {"5am"}
    assert unknown_numbers("AQI 60 later", facts) == {"60"}
    assert unknown_numbers("It will drop to 120.", facts) == {"120"}
    assert unknown_numbers("AQI ३५१", facts) == set()  # Devanagari digits
    assert unknown_numbers("1,200 deaths", facts) == {"1200"}
    assert unknown_numbers("0.70 kg", {"kg": 0.7}) == set()


async def test_asked_part_of_the_day(air: AirService, monkeypatch: pytest.MonkeyPatch) -> None:
    # Past hours drop out of the forecast, so pin the clock to 08:00 IST today: the evening is
    # still ahead whatever time the test runs.
    ist = timedelta(hours=5, minutes=30)
    morning = (datetime.now(UTC) + ist).replace(hour=8, minute=0, second=0, microsecond=0) - ist

    class _Clock(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> datetime:  # type: ignore[override]
            return morning if tz is None else morning.astimezone(tz)

    monkeypatch.setattr(air_service, "datetime", _Clock)
    data, _ = await gathered(air, "activity_timing", when="evening")
    assert data.asked is not None and data.asked.part == "evening"
    reply = templates.reply("activity_timing", data, "en", signed_in=False)
    assert "This evening (17:00–21:00): up to AQI 351 (Very poor)." in reply
    facts = formatter.facts_for(data, "en", signed_in=False)
    assert facts["asked_time"]["hours"] == "17:00–21:00"
    hindi = templates.reply("activity_timing", data, "hi", signed_in=False)
    assert "आज शाम (17:00–21:00)" in hindi


async def test_guest_with_a_condition_gets_the_sensitive_profile(air: AirService) -> None:
    data = await executor.gather(
        IntentPlan(intent="health_concern"),
        air=air,
        cell=CELL,
        members=[],
        labels={},
        sensitive=True,
    )
    person = data.people[0]
    assert person.plan.sensitivity == "higher" and person.plan.mask_caution
    reply = templates.reply("health_concern", data, "en", signed_in=False)
    assert "For someone with asthma or a heart or lung condition:" in reply
    assert "ask your doctor first" in reply
    facts = formatter.facts_for(data, "en", signed_in=False)
    assert facts["people"][0]["who"] == "someone with asthma or a heart or lung condition"
    assert "health" not in facts["people"][0]  # generic profile: no personal health facts


async def test_school_answer_keeps_the_mask_caution(air: AirService) -> None:
    dad = member("Dad", age_band="60_plus", commute_mode="walk", commute_minutes=30)
    data, _ = await gathered(air, "school_office", [dad])
    reply = templates.reply("school_office", data, "en", signed_in=True)
    assert "ask your doctor first" in reply


async def test_missing_and_old_forecast_are_said(air: AirService) -> None:
    data, _ = await gathered(air, "activity_timing")
    assert data.forecast is not None
    data.forecast = data.forecast.model_copy(update={"is_stale": True})
    assert "The forecast is more than 2 hours old." in templates.reply(
        "activity_timing", data, "en", signed_in=True
    )
    assert formatter.facts_for(data, "en", signed_in=True)["day"]["forecast_is_older_than_2_hours"]
    data.forecast = None
    data.people = []
    assert "The forecast isn't available right now" in templates.reply(
        "activity_timing", data, "en", signed_in=True
    )


def test_required_lines_are_added_when_the_ai_drops_them() -> None:
    from app.orchestrator.responder import with_required

    facts = {
        "people": [{"who": "member A", "mask_caution": "CAUTION"}, {"mask_caution": "CAUTION"}],
        "air_now": {"is_older_than_2_hours": True},
        "scope_note": "SCOPE",
    }
    text = with_required("Go out at 15:00.", facts, "en")
    assert text.split("\n") == [
        "Go out at 15:00.",
        "CAUTION",
        "This reading is more than 2 hours old.",
        "SCOPE",
    ]
    assert with_required("CAUTION SCOPE This reading is more than 2 hours old.", facts, "en") == (
        "CAUTION SCOPE This reading is more than 2 hours old."
    )


@pytest.mark.parametrize("language", ["en", "hi"])
async def test_member_profile_answer(air: AirService, language: str) -> None:
    sanju = member("Sanju", age_band="6_12", commute_mode="bus", commute_minutes=40)
    data, _ = await gathered(air, "member_info", [member("Dad"), sanju], member="member B")
    reply = templates.reply("member_info", data, language, signed_in=True)  # type: ignore[arg-type]
    if language == "en":
        assert reply.startswith(
            "Sanju: 6–12 years. Travel: Bus, about 40 minutes a day. "
            "About 30 minutes outside on a normal day. Usual mask: No mask."
        )
        assert "\nToday for Sanju:\n" in reply and "Dad" not in reply
    else:
        assert reply.startswith("Sanju: 6–12 साल") or "Sanju:" in reply
        assert has_devanagari(reply)
    facts = formatter.facts_for(data, "en", signed_in=True)
    person = facts["people"][0]
    assert person["who"] == "member B" and person["usual_travel"] == "Bus"
    assert person["travel_minutes_a_day"] == 40 and "Sanju" not in json.dumps(facts)
