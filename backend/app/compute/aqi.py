"""Indian AQI (CPCB National Air Quality Index) from pollutant concentrations.

Method (CPCB NAQI, 2014):
- Sub-index per pollutant by linear interpolation inside its breakpoint band.
- Averaging: PM2.5, PM10, NO₂, SO₂ use the 24-hour mean (needs ≥ 16 valid hours);
  CO and O₃ use the maximum 8-hour running mean within those 24 hours (each 8-h mean
  needs ≥ 6 valid hours).
- AQI = the highest sub-index, reported only when ≥ 3 pollutants are available and one of
  them is PM2.5 or PM10. The pollutant with the highest sub-index is "dominant".
- CO is rated in mg/m³; every other pollutant in µg/m³.

Bands are treated as continuous (each band starts where the previous ends), so values such
as 30.5 µg/m³ PM2.5 do not fall into the gaps of the printed integer table.
The Severe band is open-ended in the CPCB table; our extension continues the slope of the
Very Poor band and caps the index at 500.
Values above physical plausibility limits (sensor glitches such as 999) count as missing.
"""

import math
from collections.abc import Sequence

from app.models.air import POLLUTANTS, AqiResult, Category, HourlySeries, Pollutant, PollutantValue

# (upper concentration, upper index) per band; the first band starts at (0, 0).
BREAKPOINTS: dict[Pollutant, tuple[tuple[float, int], ...]] = {
    "pm10": ((50, 50), (100, 100), (250, 200), (350, 300), (430, 400), (510, 500)),
    "pm2_5": ((30, 50), (60, 100), (90, 200), (120, 300), (250, 400), (380, 500)),
    "no2": ((40, 50), (80, 100), (180, 200), (280, 300), (400, 400), (520, 500)),
    "so2": ((40, 50), (80, 100), (380, 200), (800, 300), (1600, 400), (2400, 500)),
    "co": ((1.0, 50), (2.0, 100), (10, 200), (17, 300), (34, 400), (51, 500)),  # mg/m³
    "o3": ((50, 50), (100, 100), (168, 200), (208, 300), (748, 400), (1288, 500)),
}

CATEGORY_UPPER: tuple[tuple[int, Category], ...] = (
    (50, "good"),
    (100, "satisfactory"),
    (200, "moderate"),
    (300, "poor"),
    (400, "very_poor"),
    (500, "severe"),
)

# µg/m³ (CO included). Above these, a reading is treated as a sensor glitch, i.e. missing.
MAX_PLAUSIBLE_UGM3: dict[Pollutant, float] = {
    "pm2_5": 1000,
    "pm10": 2000,
    "no2": 1000,
    "so2": 2000,
    "co": 50_000,
    "o3": 1000,
}

EIGHT_HOUR: frozenset[Pollutant] = frozenset({"co", "o3"})
MIN_VALID_24H = 16
MIN_VALID_8H = 6
MIN_POLLUTANTS = 3


def _round_half_up(value: float) -> int:
    return math.floor(value + 0.5)


def to_cpcb_unit(pollutant: Pollutant, value_ugm3: float) -> float:
    """CPCB rates CO in mg/m³; everything else stays in µg/m³."""
    return value_ugm3 / 1000 if pollutant == "co" else value_ugm3


def sub_index(pollutant: Pollutant, concentration: float) -> int:
    """Sub-index (0 to 500) for a concentration in CPCB units (CO mg/m³, others µg/m³)."""
    if concentration < 0:
        raise ValueError("concentration must be ≥ 0")
    lo_c, lo_i = 0.0, 0
    for hi_c, hi_i in BREAKPOINTS[pollutant]:
        if concentration <= hi_c:
            value = lo_i + (hi_i - lo_i) * (concentration - lo_c) / (hi_c - lo_c)
            return min(_round_half_up(value), 500)
        lo_c, lo_i = hi_c, hi_i
    return 500


def category(aqi: int) -> Category:
    for upper, name in CATEGORY_UPPER:
        if aqi <= upper:
            return name
    return "severe"


def _plausible(pollutant: Pollutant, value: float | None) -> float | None:
    if value is None or value < 0 or value > MAX_PLAUSIBLE_UGM3[pollutant]:
        return None
    return value


def _mean(values: Sequence[float | None], minimum: int) -> float | None:
    valid = [v for v in values if v is not None and v >= 0]
    return sum(valid) / len(valid) if len(valid) >= minimum else None


def _max_8h_mean(values: Sequence[float | None]) -> float | None:
    means = [_mean(values[i : i + 8], MIN_VALID_8H) for i in range(0, len(values) - 7)]
    valid = [m for m in means if m is not None]
    return max(valid) if valid else None


def averaged_concentrations(
    values_ugm3: dict[Pollutant, list[float | None]], end_index: int
) -> dict[Pollutant, float]:
    """CPCB averages over the 24 hours ending at `end_index` (inclusive), in CPCB units."""
    start = end_index - 23
    if start < 0:
        return {}
    result: dict[Pollutant, float] = {}
    for pollutant in POLLUTANTS:
        series = values_ugm3.get(pollutant)
        if series is None or len(series) <= end_index:
            continue
        window = [_plausible(pollutant, v) for v in series[start : end_index + 1]]
        avg = _max_8h_mean(window) if pollutant in EIGHT_HOUR else _mean(window, MIN_VALID_24H)
        if avg is not None:
            result[pollutant] = to_cpcb_unit(pollutant, avg)
    return result


def aqi_from_averages(averages: dict[Pollutant, float]) -> AqiResult | None:
    """AQI from already-averaged concentrations (CPCB units). None if CPCB rules not met."""
    if len(averages) < MIN_POLLUTANTS or not ({"pm2_5", "pm10"} & averages.keys()):
        return None
    values = [
        PollutantValue(
            pollutant=p,
            concentration=round(c, 2),
            unit="mgm3" if p == "co" else "ugm3",
            sub_index=sub_index(p, c),
        )
        for p in POLLUTANTS
        if (c := averages.get(p)) is not None
    ]
    dominant = max(values, key=lambda v: v.sub_index)  # ties keep POLLUTANTS order
    return AqiResult(
        aqi=dominant.sub_index,
        category=category(dominant.sub_index),
        dominant_pollutant=dominant.pollutant,
        pollutants=values,
    )


def aqi_at(series: HourlySeries, end_index: int) -> AqiResult | None:
    """Official Indian AQI for the hour at `end_index`, using the preceding 24 hours."""
    return aqi_from_averages(averaged_concentrations(series.values_ugm3, end_index))


def hourly_estimate_at(series: HourlySeries, index: int) -> AqiResult | None:
    """Hourly estimate: that single hour's concentrations rated on the CPCB scale.

    Not the official (24-h averaged) AQI. Used for the hour-by-hour forecast and for timing
    advice, where the 24-h average would hide the daily cycle (decision 2026-11-27).
    """
    hour: dict[Pollutant, float] = {}
    for pollutant, values in series.values_ugm3.items():
        if index < len(values) and (value := _plausible(pollutant, values[index])) is not None:
            hour[pollutant] = to_cpcb_unit(pollutant, value)
    return aqi_from_averages(hour)
