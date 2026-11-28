"""Turn gathered data into (1) the facts JSON the AI may use, (2) a chart, (3) sources.
Everything here is built by code; the AI never produces chart values or numbers."""

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from typing import Any

from app.llm.privacy import AGE_BAND_LABEL, conditions_in_words
from app.models.air import HourlyAqi
from app.models.chat import ChartPoint, ChatChart, ChatSource, Language
from app.models.plan import MemberPlan
from app.orchestrator.executor import Gathered, Person
from app.orchestrator.text import t


def local_time(moment: datetime, utc_offset_seconds: int) -> str:
    return (moment + timedelta(seconds=utc_offset_seconds)).strftime("%H:%M")


def _span(window: Any, offset: int) -> str | None:
    if window is None:
        return None
    return f"{local_time(window.start, offset)}\u2013{local_time(window.end, offset)}"  # en dash


@dataclass(frozen=True)
class PlanText:
    """A plan's codes as sentences in the chosen language (same words as the plan page)."""

    air_risk_level: str  # exposure level of the air for this person, not a health outcome
    outdoor: str | None
    best_time: str | None
    worst_time: str | None
    mask: str
    mask_caution: str | None
    mask_upgrade: str | None
    notes: list[str]
    home_tips: list[str]
    smoke_avoided_percent: int | None


def plan_lines(plan: MemberPlan, language: Language, offset: int) -> PlanText:
    best = plan.best_window
    peak = plan.peak_window
    outdoor = None
    if plan.outdoor is not None:
        if plan.outdoor_scope == "best_window" and best is not None:
            # Chat wording names the window (the plan page shows it in a list instead).
            outdoor = t(
                language,
                f"chat.outdoorAt.{plan.outdoor}",
                start=local_time(best.start, offset),
                end=local_time(best.end, offset),
            )
        else:
            outdoor = t(language, f"outdoor.{plan.outdoor}")
    indoor: list[str] = []
    for tip in plan.indoor:
        if tip == "windows_closed_peak":
            indoor.append(
                t(
                    language,
                    "indoor.windows_closed_peak",
                    start=local_time(peak.start, offset),
                    end=local_time(peak.end, offset),
                )
                if peak
                else t(language, "indoor.windows_closed")
            )
        elif tip == "air_out_in_best_window":
            if best:
                indoor.append(
                    t(
                        language,
                        "indoor.air_out_in_best_window",
                        start=local_time(best.start, offset),
                        end=local_time(best.end, offset),
                    )
                )
        else:
            indoor.append(t(language, f"indoor.{tip}"))
    return PlanText(
        air_risk_level=(
            t(language, f"risk.{plan.max_risk}") if plan.max_risk else t(language, "risk.unknown")
        ),
        outdoor=outdoor,
        best_time=_span(best, offset),
        worst_time=_span(peak, offset),
        mask=t(language, f"maskAdvice.{plan.mask}"),
        mask_caution=t(language, "maskAdvice.caution") if plan.mask_caution else None,
        mask_upgrade=t(language, "maskAdvice.upgrade") if plan.mask_upgrade else None,
        notes=[t(language, f"note.{n}") for n in plan.notes],
        home_tips=indoor,
        smoke_avoided_percent=(
            plan.exposure.avoided_pct if plan.exposure and plan.exposure.avoided_pct else None
        ),
    )


def person_facts(person: Person, language: Language, offset: int) -> dict[str, Any]:
    who = person.label or (
        t(language, "chat.sensitiveAdult")
        if person.member.conditions
        else t(language, "chat.healthyAdult")
    )
    facts: dict[str, Any] = {"who": who}
    if person.label is not None:
        facts["age_group"] = AGE_BAND_LABEL[person.member.age_band]
        member = person.member
        facts["usual_travel"] = t(language, f"commute.{member.commute_mode}")
        if member.commute_mode != "none" and member.commute_minutes:
            facts["travel_minutes_a_day"] = member.commute_minutes
        facts["other_minutes_outside_a_day"] = member.outdoor_minutes
        facts["usual_mask"] = t(language, f"mask.{member.mask_type}")
        health = conditions_in_words(person.member.conditions)
        if health:
            facts["health"] = health
    facts.update(asdict(plan_lines(person.plan, language, offset)))
    return {k: v for k, v in facts.items() if v not in (None, [], "")}


def facts_for(data: Gathered, language: Language, *, signed_in: bool) -> dict[str, Any]:
    facts: dict[str, Any] = {"area": "home area" if signed_in else "selected area"}
    offset = data.forecast.utc_offset_seconds if data.forecast else None
    if data.now is not None:
        now = data.now
        facts["air_now"] = {
            "aqi": now.aqi,
            "category": t(language, f"category.{now.category}"),
            "main_pollutant": t(language, f"pollutant.{now.dominant_pollutant}"),
            "measured_at": local_time(now.observed_at, offset) if offset is not None else None,
            "is_older_than_2_hours": now.is_stale,
            "why": [t(language, f"why.{code}") for code in now.why_today],
        }
    if data.outlook is not None and offset is not None:
        outlook = data.outlook
        best = outlook.best_window
        facts["day"] = {
            "which": t(language, f"chat.{data.day}"),
            "worst_aqi": outlook.max_aqi,
            "worst_category": (
                t(language, f"category.{outlook.max_category}") if outlook.max_category else None
            ),
            "cleanest_time": _span(best, offset),
            "cleanest_aqi": best.mean_aqi if best else None,
            "cleanest_category": t(language, f"category.{best.category}") if best else None,
            "forecast_is_older_than_2_hours": data.forecast.is_stale if data.forecast else None,
        }
    if data.asked is not None and offset is not None:
        asked = data.asked
        parts = "chat.partTomorrow" if data.day == "tomorrow" else "chat.part"
        facts["asked_time"] = {
            "when": t(language, f"{parts}.{asked.part}"),
            "hours": f"{local_time(asked.start, offset)}\u2013{local_time(asked.end, offset)}",
            "worst_aqi": asked.max_aqi,
            "worst_category": t(language, f"category.{asked.category}"),
        }
    if data.people and offset is not None:
        facts["people"] = [person_facts(p, language, offset) for p in data.people]
    if data.travel:
        facts["travel_options"] = [
            {
                "who": label,
                "options": [
                    {"option": t(language, f"option.{o.option}"), "co2_kg_per_day": o.co2_kg_day}
                    for o in options
                ],
            }
            for _member, label, options in data.travel
        ]
    if not signed_in and data.people:
        # Must reach the user (also enforced in code after the AI answers).
        facts["scope_note"] = t(language, "chat.scope")
    return facts


def _points(hours: list[HourlyAqi]) -> list[ChartPoint]:
    return [ChartPoint(time=h.time, aqi=h.aqi, category=h.category) for h in hours]


def chart_for(data: Gathered, language: Language) -> ChatChart | None:
    forecast = data.forecast
    if forecast is None or data.outlook is None:
        return None
    if len(data.people) == 1 and data.people[0].plan.hourly:
        person = data.people[0]
        name = person.member.nickname or t(language, "chat.healthyAdult")
        return ChatChart(
            kind="risk",
            timezone=forecast.timezone,
            title=t(language, "chat.chartRisk", name=name),
            points=[
                ChartPoint(time=h.time, aqi=h.aqi, category=h.category, risk=h.risk)
                for h in person.plan.hourly
            ],
        )
    offset = timedelta(seconds=forecast.utc_offset_seconds)
    hours = [h for h in forecast.hours if (h.time + offset).date() == data.outlook.date]
    if not hours:
        return None
    return ChatChart(
        kind="aqi",
        timezone=forecast.timezone,
        title=t(language, "chat.chartAqi", day=t(language, f"chat.{data.day}Mid")),
        points=_points(hours),
    )


def sources_for(data: Gathered) -> list[ChatSource]:
    sources: list[ChatSource] = []
    if data.now is not None:
        sources.append(
            ChatSource(
                source=data.now.source,
                observed_at=data.now.observed_at,
                is_stale=data.now.is_stale,
                station_name=data.now.station_name,
            )
        )
    if data.forecast is not None:
        sources.append(
            ChatSource(
                source=data.forecast.source,
                observed_at=data.forecast.fetched_at,
                is_stale=data.forecast.is_stale,
            )
        )
    return sources
