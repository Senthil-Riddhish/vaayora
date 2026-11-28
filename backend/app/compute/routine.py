"""What to do about each part of a person's usual day. Codes only; no I/O.

- Risk of an item = the worst hourly risk during its usual hours (this person's sensitivity).
- Movable items (walk, play/sport, exercise):
  low → keep · hard effort on a High or Very high day → indoors (CPCB advisory: avoid heavy
  exertion) · otherwise move it to the cleanest slot of the same length inside 07:00-19:00 when
  that slot is less risky · otherwise very high → indoors, high → shorten, moderate → take it
  easy.
- Fixed items (school, office, travel out/back) are never moved: they get the plan's mask and
  travel advice for their hours (action "fixed").
- Items whose hours have already passed today are "past"; with no forecast, "unknown".
- A move into a slot that is still High or Very high also says keep it short (`keep_short`).
- Fixed travel items carry the plan's mask advice (never a mask for under-6s).
"""

import math
from datetime import UTC, date, datetime, timedelta
from typing import NamedTuple

from app.compute.aqi import category
from app.compute.risk import RISK_ORDER, risk_level, worst
from app.models.air import HourlyAqi, TimeWindow
from app.models.family import RoutineItem
from app.models.plan import MaskAdvice, RiskLevel, RoutineAction, RoutineAdvice, Sensitivity

MOVABLE = frozenset({"walk", "play", "exercise"})
FIXED = frozenset({"school", "office", "travel_out", "travel_back"})
TRAVEL = frozenset({"travel_out", "travel_back"})
DAY_START_HOUR, DAY_END_HOUR = 7, 19

LOW_ACTION: dict[RiskLevel, RoutineAction] = {
    "low": "keep",
    "moderate": "take_it_easy",
    "high": "shorten",
    "very_high": "indoors",
}


class Slot(NamedTuple):
    start: datetime
    end: datetime


def item_slot(item: RoutineItem, day: date, utc_offset_seconds: int) -> Slot:
    """The item's usual time on `day`, in UTC."""
    local_start = datetime(day.year, day.month, day.day, item.start_hour, tzinfo=UTC)
    start = local_start - timedelta(seconds=utc_offset_seconds)
    return Slot(start, start + timedelta(minutes=item.minutes))


def hours_in(hours: list[HourlyAqi], slot: Slot) -> list[HourlyAqi]:
    return [h for h in hours if h.time < slot.end and h.time + timedelta(hours=1) > slot.start]


def _rank(level: RiskLevel | None) -> int:
    return len(RISK_ORDER) if level is None else RISK_ORDER.index(level)


def _slot_risk(hours: list[HourlyAqi], group: Sensitivity) -> RiskLevel | None:
    return worst(risk_level(h.category, group) for h in hours)


def cleanest_slot(
    day_hours: list[HourlyAqi],
    minutes: int,
    group: Sensitivity,
    utc_offset_seconds: int,
    not_before: datetime | None = None,
) -> tuple[TimeWindow, RiskLevel] | None:
    """The least risky slot of this length starting on a whole hour in 07:00-19:00 (it must
    end by 19:00), using only hours with data. Ties: lower mean AQI, then earlier. On today's
    plan it never starts before `not_before` (no half-gone hour)."""
    length_h = math.ceil(minutes / 60)
    offset = timedelta(seconds=utc_offset_seconds)
    by_time = {h.time: h for h in day_hours}
    best: tuple[int, int, TimeWindow, RiskLevel] | None = None
    for start in day_hours:
        local_hour = (start.time + offset).hour
        if local_hour < DAY_START_HOUR or local_hour + length_h > DAY_END_HOUR:
            continue
        if not_before is not None and start.time < not_before:
            continue
        span = [by_time.get(start.time + timedelta(hours=i)) for i in range(length_h)]
        if any(h is None or h.aqi is None for h in span):
            continue
        hours = [h for h in span if h is not None]
        level = _slot_risk(hours, group)
        if level is None:
            continue
        mean = round(sum(h.aqi or 0 for h in hours) / len(hours))
        key = (_rank(level), mean)
        if best is None or key < best[:2]:
            window = TimeWindow(
                start=start.time,
                end=start.time + timedelta(minutes=minutes),
                mean_aqi=mean,
                category=category(mean),
            )
            best = (*key, window, level)
    return None if best is None else (best[2], best[3])


def advise(
    item: RoutineItem,
    *,
    day: date,
    day_hours: list[HourlyAqi],
    group: Sensitivity,
    utc_offset_seconds: int,
    not_before: datetime | None = None,
    mask: MaskAdvice | None = None,
) -> RoutineAdvice:
    slot = item_slot(item, day, utc_offset_seconds)
    covered = hours_in(day_hours, slot)
    level = _slot_risk(covered, group)
    base = {
        "kind": item.kind,
        "start": slot.start,
        "end": slot.end,
        "minutes": item.minutes,
        "effort": item.effort,
        "risk": level,
    }
    if level is None:
        first = min((h.time for h in day_hours), default=None)
        over = first is not None and slot.end <= first
        return RoutineAdvice(**base, action="past" if over else "unknown")
    if item.kind in FIXED:
        travel_mask = mask if item.kind in TRAVEL else None
        return RoutineAdvice(**base, action="fixed", travel_mask=travel_mask)
    if level == "low":
        return RoutineAdvice(**base, action="keep")
    if item.effort == "hard" and _rank(level) >= RISK_ORDER.index("high"):
        return RoutineAdvice(**base, action="indoors")
    cleaner = cleanest_slot(day_hours, item.minutes, group, utc_offset_seconds, not_before)
    if cleaner is not None:
        window, window_level = cleaner
        if _rank(window_level) < _rank(level) and window.start != slot.start:
            return RoutineAdvice(
                **base,
                action="move",
                move_to=window,
                move_to_risk=window_level,
                keep_short=_rank(window_level) >= RISK_ORDER.index("high"),
            )
    return RoutineAdvice(**base, action=LOW_ACTION[level])


def advise_all(
    items: list[RoutineItem],
    *,
    day: date,
    day_hours: list[HourlyAqi],
    group: Sensitivity,
    utc_offset_seconds: int,
    not_before: datetime | None = None,
    mask: MaskAdvice | None = None,
) -> list[RoutineAdvice]:
    return [
        advise(
            item,
            day=day,
            day_hours=day_hours,
            group=group,
            utc_offset_seconds=utc_offset_seconds,
            not_before=not_before,
            mask=mask,
        )
        for item in sorted(items, key=lambda i: (i.start_hour, i.kind))
    ]


def mean_pm25(hours: list[HourlyAqi]) -> float | None:
    values = [h.pm25_ugm3 for h in hours if h.pm25_ugm3 is not None]
    return sum(values) / len(values) if values else None
