"""Inhaled PM2.5 dose and exposure avoided by following the plan.

dose (µg) = PM2.5 (µg/m³) x breathing rate (m³/h) x hours x (1 - mask credit)

"Usual day": travel at the day's average daytime PM2.5 with the mask they usually wear, and
their other outdoor time at the same average. "Following the plan": the same travel with the
advised mask, and up to 2 h of the other outdoor time moved into the cleanest window (the rest
stays at the average). Travel time cannot move, so only the mask changes it.
"""

from app.compute.factors import (
    BREATHING_M3H,
    CHILD_MASK_FACTOR,
    COMMUTE_ACTIVITY,
    MASK_CREDIT,
    OUTDOOR_ACTIVITY,
    Activity,
)
from app.models.family import AgeBand, CommuteMode, MaskType
from app.models.plan import ExposureEstimate

MOVABLE_MINUTES = 120  # the cleanest window is 2 hours long


def breathing_m3h(age_band: AgeBand, activity: Activity) -> float:
    return BREATHING_M3H[age_band][activity]


def mask_credit(mask: MaskType, age_band: AgeBand) -> float:
    """Share of PM2.5 kept out as worn; none under 6, half for 6-12 (poor fit)."""
    return MASK_CREDIT[mask] * CHILD_MASK_FACTOR.get(age_band, 1.0)


def dose_ug(pm25_ugm3: float, minutes: float, rate_m3h: float, credit: float) -> float:
    if pm25_ugm3 < 0 or minutes < 0 or rate_m3h < 0 or not 0 <= credit <= 1:
        raise ValueError("dose inputs out of range")
    return pm25_ugm3 * rate_m3h * (minutes / 60) * (1 - credit)


def exposure_estimate(
    *,
    age_band: AgeBand,
    commute_mode: CommuteMode,
    commute_minutes: int,
    outdoor_minutes: int,
    usual_mask: MaskType,
    planned_mask: MaskType,
    day_mean_pm25: float | None,
    window_mean_pm25: float | None,
) -> ExposureEstimate | None:
    """None when there is nothing to compare (no time outside or no PM2.5 data)."""
    if day_mean_pm25 is None or commute_minutes + outdoor_minutes == 0:
        return None
    travel_rate = breathing_m3h(age_band, COMMUTE_ACTIVITY[commute_mode])
    outdoor_rate = breathing_m3h(age_band, OUTDOOR_ACTIVITY)
    usual_credit = mask_credit(usual_mask, age_band)
    # Never plan a weaker mask than the one they already wear.
    planned_credit = max(usual_credit, mask_credit(planned_mask, age_band))

    usual = dose_ug(day_mean_pm25, commute_minutes, travel_rate, usual_credit) + dose_ug(
        day_mean_pm25, outdoor_minutes, outdoor_rate, usual_credit
    )
    moved = min(outdoor_minutes, MOVABLE_MINUTES) if window_mean_pm25 is not None else 0
    # The window is never worse than the average for planning purposes.
    window_pm25 = min(window_mean_pm25, day_mean_pm25) if window_mean_pm25 is not None else 0.0
    planned = (
        dose_ug(day_mean_pm25, commute_minutes, travel_rate, planned_credit)
        + dose_ug(window_pm25, moved, outdoor_rate, planned_credit)
        + dose_ug(day_mean_pm25, outdoor_minutes - moved, outdoor_rate, planned_credit)
    )
    avoided = max(usual - planned, 0.0)
    pct = round(100 * avoided / usual) if usual > 0 else 0
    return ExposureEstimate(
        usual_ug=round(usual),
        planned_ug=round(planned),
        avoided_ug=round(avoided),
        avoided_pct=pct,
    )
