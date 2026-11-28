"""One member's plan for one day, from the forecast and their profile. Codes + numbers only.

- Risk per hour: compute/risk.py (CPCB health statements x sensitivity group).
- Outdoor advice uses the risk in the cleanest window (the time we tell them to go out),
  marked `outdoor_scope="best_window"`; with no window left, the day's highest daytime risk.
- Mask advice uses the day's highest daytime (07:00-19:00) risk: optional at "moderate", an
  N95 from "high" upward. No mask under 6 (not advised; keep outdoor time short instead, and
  no mask notes); a well-fitted child-size N95 for 6-12. With no data the advice is "unknown",
  never "no mask needed". For 60+ and heart/lung conditions or pregnancy `mask_caution` asks
  them to wear it only if breathing stays comfortable and to check with a doctor first.
- School / work-from-home notes use the daytime peak (one bad night hour doesn't count).
- Every plan carries the "not medical advice" line (`disclaimer`).
"""

from datetime import date, timedelta

from app.compute import impact
from app.compute.aqi import category
from app.compute.exposure import exposure_estimate
from app.compute.risk import at_least, hourly_risk, risk_level, sensitivity, worst
from app.models.air import Category, HourlyAqi, NoWindowReason, TimeWindow
from app.models.family import Member
from app.models.plan import (
    IndoorTip,
    MaskAdvice,
    MemberPlan,
    NoteCode,
    OutdoorAdvice,
    RiskLevel,
)

DAY_START_HOUR, DAY_END_HOUR = 7, 19  # daytime: hours starting 07:00 .. 18:00
WINDOW_HOURS = 2
CHILD_BANDS = frozenset({"0_5", "6_12", "13_17"})
CLEAN_ENOUGH_TO_AIR_OUT = frozenset({"good", "satisfactory"})
CAUTION_CONDITIONS = frozenset({"asthma", "copd", "heart", "pregnant"})

OUTDOOR_BY_RISK: dict[RiskLevel, OutdoorAdvice] = {
    "low": "ok",
    "moderate": "take_it_easy",
    "high": "shorten",
    "very_high": "avoid",
}


def hours_on(hours: list[HourlyAqi], day: date, utc_offset_seconds: int) -> list[HourlyAqi]:
    offset = timedelta(seconds=utc_offset_seconds)
    return [h for h in hours if (h.time + offset).date() == day]


def _daytime(hours: list[HourlyAqi], utc_offset_seconds: int) -> list[HourlyAqi]:
    offset = timedelta(seconds=utc_offset_seconds)
    return [h for h in hours if DAY_START_HOUR <= (h.time + offset).hour < DAY_END_HOUR]


def _mean_pm25(hours: list[HourlyAqi]) -> float | None:
    values = [h.pm25_ugm3 for h in hours if h.pm25_ugm3 is not None]
    return sum(values) / len(values) if values else None


def peak_window(hours: list[HourlyAqi]) -> TimeWindow | None:
    """Worst consecutive 2 h of the given hours (keep windows shut then)."""
    by_time = {h.time: h for h in hours}
    worst_start, worst_mean = None, -1
    for start in hours:
        span = [by_time.get(start.time + timedelta(hours=i)) for i in range(WINDOW_HOURS)]
        aqis = [h.aqi for h in span if h is not None and h.aqi is not None]
        if len(aqis) < WINDOW_HOURS:
            continue
        mean = round(sum(aqis) / len(aqis))
        if mean > worst_mean:
            worst_start, worst_mean = start.time, mean
    if worst_start is None:
        return None
    return TimeWindow(
        start=worst_start,
        end=worst_start + timedelta(hours=WINDOW_HOURS),
        mean_aqi=worst_mean,
        category=category(worst_mean),
    )


def mask_advice(member: Member, max_risk: RiskLevel | None) -> MaskAdvice:
    if max_risk is None:
        return "unknown"
    if max_risk == "low":
        return "none_needed"
    if member.age_band == "0_5":
        return "not_for_age"
    if max_risk == "moderate":
        return "optional"
    if member.age_band == "6_12":
        return "n95_child_fit"
    return "n95_advised"


def mask_caution(member: Member, mask: MaskAdvice) -> bool:
    """Respirators add breathing effort: people at higher risk should check with a doctor."""
    if mask != "n95_advised":
        return False
    return member.age_band == "60_plus" or bool(CAUTION_CONDITIONS.intersection(member.conditions))


def notes(
    member: Member,
    *,
    max_risk: RiskLevel | None,
    daytime_category: Category | None,
    group: str,
    mask: MaskAdvice,
) -> list[NoteCode]:
    result: list[NoteCode] = []
    child = member.age_band in CHILD_BANDS
    travels = member.commute_mode != "none" and member.commute_minutes > 0
    severe = daytime_category == "severe"
    very_poor_or_worse = daytime_category in ("very_poor", "severe")
    if child and at_least(max_risk, "high"):
        result.append("outdoor_play_indoors")
    if child and severe:
        result.append("follow_school_advisory")
    if not child and travels and (severe or (group == "higher" and very_poor_or_worse)):
        result.append("work_from_home_if_possible")
    if travels and at_least(max_risk, "high"):
        if member.commute_mode == "car":
            result.append("car_windows_recirculate")
        elif mask == "not_for_age":
            result.append("short_trip_away_from_traffic")
        elif member.commute_mode in ("walk", "cycle", "two_wheeler"):
            result.append("commute_mask_quiet_roads")
        else:
            result.append("mask_while_waiting")
    return result


def indoor_tips(max_risk: RiskLevel | None, best: TimeWindow | None) -> list[IndoorTip]:
    if not at_least(max_risk, "moderate"):
        return []
    tips: list[IndoorTip] = ["windows_closed_peak", "avoid_indoor_smoke"]
    if at_least(max_risk, "high"):
        tips.append("run_purifier")
    if best is not None and best.category in CLEAN_ENOUGH_TO_AIR_OUT:
        tips.append("air_out_in_best_window")
    return tips


def member_plan(
    member: Member,
    *,
    day: date,
    day_hours: list[HourlyAqi],
    best_window: TimeWindow | None,
    no_window_reason: NoWindowReason | None,
    utc_offset_seconds: int,
    include_hourly: bool = False,
) -> MemberPlan:
    group = sensitivity(member.age_band, member.conditions)
    risks = hourly_risk(day_hours, group)
    daytime = _daytime(day_hours, utc_offset_seconds)
    daytime_times = {h.time for h in daytime}
    scope = [r for r in risks if r.time in daytime_times] or risks
    max_risk = worst(r.risk for r in scope)
    scope_aqi = [r.aqi for r in scope if r.aqi is not None]
    daytime_category = category(max(scope_aqi)) if scope_aqi else None

    window_risk = risk_level(best_window.category, group) if best_window else None
    outdoor_basis = window_risk if window_risk is not None else max_risk
    mask = mask_advice(member, max_risk)
    advised_n95 = mask in ("n95_advised", "n95_child_fit")

    window_hours = (
        [h for h in day_hours if best_window.start <= h.time < best_window.end]
        if best_window
        else []
    )
    return MemberPlan(
        member_id=member.id,
        nickname=member.nickname,
        age_band=member.age_band,
        sensitivity=group,
        date=day,
        max_risk=max_risk,
        outdoor=OUTDOOR_BY_RISK[outdoor_basis] if outdoor_basis else None,
        outdoor_scope=(None if outdoor_basis is None else "best_window" if window_risk else "day"),
        mask=mask,
        mask_upgrade=advised_n95 and member.mask_type != "n95",
        mask_caution=mask_caution(member, mask),
        best_window=best_window,
        no_window_reason=no_window_reason if best_window is None else None,
        peak_window=peak_window(day_hours),
        notes=notes(
            member,
            max_risk=max_risk,
            daytime_category=daytime_category,
            group=group,
            mask=mask,
        ),
        indoor=indoor_tips(max_risk, best_window),
        low_emission_tip=impact.best_option(member.commute_mode, member.commute_minutes),
        exposure=exposure_estimate(
            age_band=member.age_band,
            commute_mode=member.commute_mode,
            commute_minutes=member.commute_minutes,
            outdoor_minutes=member.outdoor_minutes,
            usual_mask=member.mask_type,
            planned_mask="n95" if advised_n95 else member.mask_type,
            day_mean_pm25=_mean_pm25(daytime or day_hours),
            window_mean_pm25=_mean_pm25(window_hours),
        ),
        hourly=risks if include_hourly else [],
    )
