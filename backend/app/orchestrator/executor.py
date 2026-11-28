"""Gather the verified data a question needs (no AI): air now, forecast, each person's plan,
travel options. Uses the same services and compute as the Dashboard, Plan and Impact pages.

`labels` maps member id → "member A" (one label per member, even for equal nicknames).

Who a plan is for:
- signed in: the named member; otherwise everyone (one member → just them);
- guest: "a healthy adult" (a generic profile; no personal data exists for guests), or, when
  the guest mentions a health condition, "someone with asthma or a heart or lung condition".
"""

import asyncio
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from app.compute import impact
from app.compute.aqi import category
from app.compute.grid import GridCell
from app.models.air import AqiReading, Category, DayOutlook, Forecast
from app.models.chat import Intent, IntentPlan
from app.models.family import Member
from app.models.plan import ImpactOption, MemberPlan
from app.services.air import AirService, DataUnavailable
from app.services.plans import PlanService

NEEDS: dict[Intent, frozenset[str]] = {
    "aqi_now": frozenset({"now", "forecast"}),  # forecast (cached) gives the local time zone
    "forecast": frozenset({"forecast"}),
    "explain_why": frozenset({"now", "forecast"}),
    "activity_timing": frozenset({"now", "forecast", "people"}),
    "mask_advice": frozenset({"now", "forecast", "people"}),
    "school_office": frozenset({"now", "forecast", "people"}),
    "indoor_tips": frozenset({"now", "forecast", "people"}),
    "health_concern": frozenset({"now", "forecast", "people"}),
    "member_info": frozenset({"now", "forecast", "people"}),
    "impact_choice": frozenset({"impact"}),
    "general": frozenset({"now", "forecast"}),
    "purifier": frozenset(),
    "greeting": frozenset(),
    "out_of_scope": frozenset(),
}
# A generic profile for guests (and for "a healthy adult" wording). Never stored.
TYPICAL_ADULT = Member(
    id=uuid.UUID(int=0),
    nickname="",
    age_band="18_59",
    commute_mode="none",
    commute_minutes=0,
    outdoor_minutes=60,
    mask_type="none",
    conditions=[],
    created_at=datetime(2026, 1, 1, tzinfo=UTC),
)
# Guests who mention a health condition get advice for the more sensitive case.
SENSITIVE_ADULT = TYPICAL_ADULT.model_copy(update={"conditions": ["asthma", "heart"]})
# Parts of the day (local hours, start inclusive, end exclusive) for "this evening" etc.
PARTS: dict[str, tuple[int, int]] = {
    "morning": (6, 12),
    "afternoon": (12, 17),
    "evening": (17, 21),
    "night": (21, 24),
}


@dataclass(frozen=True)
class AskedTime:
    """The part of the day the question asked about, computed from the forecast."""

    part: str
    start: datetime
    end: datetime
    max_aqi: int
    category: Category


@dataclass(frozen=True)
class Person:
    member: Member
    label: str | None  # "member A"; None for the generic healthy adult
    plan: MemberPlan


@dataclass
class Gathered:
    day: str  # "today" | "tomorrow"
    now: AqiReading | None = None
    forecast: Forecast | None = None
    outlook: DayOutlook | None = None
    people: list[Person] = field(default_factory=list)
    travel: list[tuple[Member, str, list[ImpactOption]]] = field(default_factory=list)
    asked: AskedTime | None = None
    missing: bool = False  # a needed air source was unavailable

    @property
    def personal(self) -> bool:
        """Contains a real family member's (health-derived) data → health path only."""
        return any(p.label is not None for p in self.people) or bool(self.travel)


def people_for(
    plan: IntentPlan, members: list[Member], labels: dict[str, str], *, sensitive: bool = False
) -> list[Member]:
    if not members:
        return [SENSITIVE_ADULT if sensitive else TYPICAL_ADULT]
    if plan.member is not None:
        chosen = [m for m in members if labels.get(str(m.id)) == plan.member]
        if chosen:
            return chosen
    return members


async def _air(air: AirService, cell: GridCell, needs: frozenset[str], result: Gathered) -> None:
    async def current() -> AqiReading | None:
        return await air.current(cell) if "now" in needs else None

    async def forecast() -> Forecast | None:
        return await air.forecast(cell) if needs & {"forecast", "people"} else None

    outcomes = await asyncio.gather(current(), forecast(), return_exceptions=True)
    for outcome in outcomes:
        if isinstance(outcome, DataUnavailable):
            result.missing = True
        elif isinstance(outcome, BaseException):
            raise outcome
    now, cast = outcomes
    result.now = now if isinstance(now, AqiReading) else None
    result.forecast = cast if isinstance(cast, Forecast) else None


def _asked_time(plan: IntentPlan, result: Gathered) -> None:
    forecast, outlook = result.forecast, result.outlook
    if plan.when not in PARTS or forecast is None or outlook is None:
        return
    start_hour, end_hour = PARTS[plan.when]
    offset = timedelta(seconds=forecast.utc_offset_seconds)
    hours = [
        h
        for h in forecast.hours
        if (h.time + offset).date() == outlook.date
        and start_hour <= (h.time + offset).hour < end_hour
        and h.aqi is not None
    ]
    if not hours:
        return
    worst = max(hours, key=lambda h: h.aqi or 0)
    result.asked = AskedTime(
        part=plan.when,
        start=hours[0].time,
        end=hours[-1].time + timedelta(hours=1),
        max_aqi=worst.aqi or 0,
        category=category(worst.aqi or 0),
    )


def _plans(
    plan: IntentPlan,
    members: list[Member],
    labels: dict[str, str],
    result: Gathered,
    *,
    sensitive: bool,
) -> None:
    forecast = result.forecast
    if forecast is None:
        return
    index = 1 if result.day == "tomorrow" else 0
    if index >= len(forecast.days):
        return
    result.outlook = forecast.days[index]
    if "people" not in NEEDS[plan.intent]:
        return
    chosen = people_for(plan, members, labels, sensitive=sensitive)
    for member in chosen:
        member_plan = PlanService.plan_for(
            member, forecast, "tomorrow" if index else "today", include_hourly=len(chosen) == 1
        )
        label = labels.get(str(member.id)) if members else None
        result.people.append(Person(member=member, label=label, plan=member_plan))


async def gather(
    plan: IntentPlan,
    *,
    air: AirService,
    cell: GridCell,
    members: list[Member],
    labels: dict[str, str],
    sensitive: bool = False,
) -> Gathered:
    """`sensitive`: a guest mentioned a health condition (plan for the sensitive case)."""
    needs = NEEDS[plan.intent]
    result = Gathered(day="tomorrow" if plan.when == "tomorrow" else "today")
    await _air(air, cell, needs, result)
    _plans(plan, members, labels, result, sensitive=sensitive)
    _asked_time(plan, result)
    if "impact" in needs and members:
        for member in people_for(plan, members, labels):
            options = impact.options_for(member.commute_mode, member.commute_minutes)
            result.travel.append((member, labels.get(str(member.id), ""), options))
    return result
