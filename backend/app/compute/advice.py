"""Public, non-personal advice derived from the forecast (no member data).

- Cleanest window: the 2-hour window starting between 07:00 and 17:00 local time (so it
  ends by 19:00) with the lowest mean AQI, per local calendar day.
- "Why today" codes explain meteorology that traps pollution (ventilation index); the frontend
  turns them into sentences in English or Hindi.
- When no window is left today, `no_window_reason` says whether daytime is over or data is missing.
"""

from collections import defaultdict
from datetime import date, timedelta

from app.compute.aqi import category
from app.models.air import (
    Category,
    DayOutlook,
    HourlyAqi,
    NoWindowReason,
    TimeWindow,
    WeatherNow,
    WhyCode,
)

WINDOW_HOURS = 2
FIRST_START_HOUR = 7
LAST_START_HOUR = 17

POOR_VENTILATION_M2S = 6000.0


def _local_date(hour: HourlyAqi, offset: timedelta) -> date:
    return (hour.time + offset).date()


def best_window(hours: list[HourlyAqi], utc_offset_seconds: int) -> TimeWindow | None:
    """Cleanest consecutive 2 h within the daytime slot of the given hours (one day)."""
    offset = timedelta(seconds=utc_offset_seconds)
    by_time = {h.time: h for h in hours}
    best: TimeWindow | None = None
    for start in hours:
        local_hour = (start.time + offset).hour
        if not FIRST_START_HOUR <= local_hour <= LAST_START_HOUR:
            continue
        window = [by_time.get(start.time + timedelta(hours=i)) for i in range(WINDOW_HOURS)]
        aqis = [h.aqi for h in window if h is not None and h.aqi is not None]
        if len(aqis) < WINDOW_HOURS:
            continue
        mean = round(sum(aqis) / len(aqis))
        if best is None or mean < best.mean_aqi:
            best = TimeWindow(
                start=start.time,
                end=start.time + timedelta(hours=WINDOW_HOURS),
                mean_aqi=mean,
                category=category(mean),
            )
    return best


def day_outlooks(
    hours: list[HourlyAqi], utc_offset_seconds: int, days: int = 3
) -> list[DayOutlook]:
    """Per local day: highest AQI and the cleanest daytime window still ahead."""
    offset = timedelta(seconds=utc_offset_seconds)
    grouped: dict[date, list[HourlyAqi]] = defaultdict(list)
    for hour in hours:
        grouped[_local_date(hour, offset)].append(hour)
    outlooks: list[DayOutlook] = []
    for day in sorted(grouped)[:days]:
        day_hours = grouped[day]
        aqis = [h.aqi for h in day_hours if h.aqi is not None]
        max_aqi = max(aqis) if aqis else None
        window = best_window(day_hours, utc_offset_seconds)
        reason: NoWindowReason | None = None
        if window is None:
            first_local_hour = (day_hours[0].time + offset).hour
            reason = "past" if first_local_hour > LAST_START_HOUR else "no_data"
        outlooks.append(
            DayOutlook(
                date=day,
                max_aqi=max_aqi,
                max_category=category(max_aqi) if max_aqi is not None else None,
                best_window=window,
                no_window_reason=reason,
            )
        )
    return outlooks


def why_today(weather: WeatherNow | None, aqi_category: Category) -> list[WhyCode]:
    """Explain trapped pollution with the ventilation index (mixing height x wind speed),
    the measure IITM/SAFAR use; below 6000 m2/s dispersion is poor. Only shown when the air
    is moderate or worse, so clean nights are not flagged."""
    if weather is None or aqi_category in ("good", "satisfactory"):
        return []
    if weather.boundary_layer_m is None or weather.wind_kmh is None:
        return []
    ventilation_m2s = weather.boundary_layer_m * weather.wind_kmh / 3.6
    return ["poor_ventilation"] if ventilation_m2s < POOR_VENTILATION_M2S else []
