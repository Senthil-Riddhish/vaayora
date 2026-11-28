"""Answers without any AI, built from the same verified data (fast path, fallbacks, and every
case where no provider is available). English and Hindi; real names (nothing leaves the app)."""

from app.models.chat import Intent, Language
from app.orchestrator.executor import Gathered, Person
from app.orchestrator.formatter import PlanText, local_time, plan_lines
from app.orchestrator.text import t

MAX_NOTES = 3


def _day_line(data: Gathered, language: Language) -> str | None:
    outlook, forecast = data.outlook, data.forecast
    day = t(language, f"chat.{data.day}")
    if outlook is None or forecast is None or outlook.max_aqi is None or not outlook.max_category:
        mid = t(language, f"chat.{data.day}Mid")
        return t(language, "chat.dayNoData", day=mid) if forecast is not None else None
    category = t(language, f"category.{outlook.max_category}")
    best = outlook.best_window
    if best is None:
        return t(language, "chat.dayNoWindow", day=day, max=outlook.max_aqi, category=category)
    offset = forecast.utc_offset_seconds
    return t(
        language,
        "chat.dayWithWindow",
        day=day,
        max=outlook.max_aqi,
        category=category,
        start=local_time(best.start, offset),
        end=local_time(best.end, offset),
        best=best.mean_aqi,
    )


def _now_lines(data: Gathered, language: Language, *, why: bool) -> list[str]:
    now = data.now
    if now is None:
        return []
    lines = [
        t(
            language,
            "chat.now",
            category=t(language, f"category.{now.category}"),
            aqi=now.aqi,
            pollutant=t(language, f"pollutant.{now.dominant_pollutant}"),
        )
    ]
    if now.is_stale:
        lines.append(t(language, "chat.stale"))
    if why:
        reasons = [t(language, f"why.{code}") for code in now.why_today]
        lines.extend(reasons or [t(language, "chat.whyNone")])
    return lines


def _profile_lines(person: Person, plan: PlanText, language: Language) -> list[str]:
    """A family member's saved profile plus today's headline (for "do you know Sanju?")."""
    member = person.member
    travel = t(language, f"commute.{member.commute_mode}")
    if member.commute_mode != "none" and member.commute_minutes:
        travel = t(language, "chat.profileTravel", mode=travel, minutes=member.commute_minutes)
    lines = [
        t(
            language,
            "chat.profile",
            name=member.nickname,
            age=t(language, f"ageBand.{member.age_band}"),
            travel=travel,
            outside=member.outdoor_minutes,
            mask=t(language, f"mask.{member.mask_type}"),
        ),
        t(language, "chat.todayFor", name=member.nickname),
        plan.air_risk_level,
    ]
    if plan.outdoor:
        lines.append(plan.outdoor)
    lines.append(plan.mask)
    lines.extend(extra for extra in (plan.mask_caution, plan.mask_upgrade) if extra)
    return lines


def _person_lines(person: Person, data: Gathered, language: Language, intent: Intent) -> list[str]:
    offset = data.forecast.utc_offset_seconds if data.forecast else 0
    plan = plan_lines(person.plan, language, offset)
    name = person.member.nickname
    if name:
        header = t(language, "chat.forMember", name=name)
    elif person.member.conditions:
        header = t(language, "chat.sensitiveAdultHeader")
    else:
        header = t(language, "chat.typicalAdult")
    lines = [header]
    if intent == "member_info" and name:
        return _profile_lines(person, plan, language)
    if intent == "indoor_tips":
        return lines + plan.home_tips
    if intent in ("activity_timing", "health_concern") and plan.outdoor:
        lines.append(plan.outdoor)
    if intent == "school_office":
        lines.extend(plan.notes[:MAX_NOTES] or ([plan.outdoor] if plan.outdoor else []))
        if plan.mask_caution:
            lines.append(plan.mask_caution)
        return lines
    lines.append(plan.mask)
    lines.extend(extra for extra in (plan.mask_caution, plan.mask_upgrade) if extra)
    if intent != "mask_advice":
        lines.extend(plan.notes[:MAX_NOTES])
    return lines


def _travel_lines(data: Gathered, language: Language) -> list[str]:
    if not data.travel:
        return [t(language, "chat.impactNoFamily")]
    lines = []
    for member, _label, options in data.travel:
        if not options:
            lines.append(t(language, "chat.impactNone", name=member.nickname))
            continue
        # Same choice as the plan page's tip: a real travel change before working from home.
        top = next((o for o in options if o.option != "work_from_home"), options[0])
        lines.append(
            t(
                language,
                "chat.impactTop",
                name=member.nickname,
                option=t(language, f"option.{top.option}"),
                kg=top.co2_kg_day,
            )
        )
    return lines


def _people_lines(data: Gathered, language: Language, intent: Intent) -> list[str]:
    lines: list[str] = []
    seen: set[str] = set()
    for person in data.people:
        for line in _person_lines(person, data, language, intent):
            if intent == "indoor_tips" and line in seen:
                continue  # the same home tip for several people: say it once
            seen.add(line)
            lines.append(line)
    return lines


SIMPLE = {
    "greeting": "chat.greeting",
    "out_of_scope": "chat.outOfScope",
    "purifier": "chat.purifier",
}
WITH_NOW = frozenset({"aqi_now", "explain_why", "general", "health_concern"})
WITH_DAY = frozenset({"forecast", "activity_timing", "general", "mask_advice", "health_concern"})
NEEDS_FORECAST = WITH_DAY | {"school_office", "indoor_tips"}


def _asked_line(data: Gathered, language: Language) -> str | None:
    asked, forecast = data.asked, data.forecast
    if asked is None or forecast is None:
        return None
    parts = "chat.partTomorrow" if data.day == "tomorrow" else "chat.part"
    return t(
        language,
        "chat.askedTime",
        part=t(language, f"{parts}.{asked.part}"),
        start=local_time(asked.start, forecast.utc_offset_seconds),
        end=local_time(asked.end, forecast.utc_offset_seconds),
        max=asked.max_aqi,
        category=t(language, f"category.{asked.category}"),
    )


def _status_lines(intent: Intent, data: Gathered, language: Language) -> list[str]:
    """Say so when the forecast is missing or old (CLAUDE.md rule 8)."""
    if intent not in NEEDS_FORECAST:
        return []
    if data.forecast is None:
        return [t(language, "chat.forecastMissing")]
    return [t(language, "chat.forecastStale")] if data.forecast.is_stale else []


def reply(intent: Intent, data: Gathered, language: Language, *, signed_in: bool) -> str:
    if intent in SIMPLE:
        return t(language, SIMPLE[intent])
    if data.missing and data.now is None and data.forecast is None:
        return t(language, "chat.noData")
    lines: list[str] = []
    if intent in WITH_NOW:
        lines += _now_lines(data, language, why=intent == "explain_why")
    for line in (
        _day_line(data, language) if intent in WITH_DAY else None,
        _asked_line(data, language),
    ):
        if line:
            lines.append(line)
    lines += _status_lines(intent, data, language)
    lines += _people_lines(data, language, intent)
    if intent == "impact_choice":
        lines += _travel_lines(data, language)
    if data.people and not signed_in:
        lines.append(t(language, "chat.scope"))
    # The "see a doctor / 112" line comes with the disclaimer shown under every health answer.
    return "\n".join(lines) if lines else t(language, "chat.noData")
