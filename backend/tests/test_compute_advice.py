from datetime import UTC, datetime, timedelta

from app.compute.advice import best_window, day_outlooks, why_today
from app.models.air import HourlyAqi, WeatherNow

IST = 19800  # +05:30


def _hours(aqis: list[int | None], start_utc: datetime) -> list[HourlyAqi]:
    return [
        HourlyAqi(
            time=start_utc + timedelta(hours=i), aqi=a, category=None, dominant_pollutant=None
        )
        for i, a in enumerate(aqis)
    ]


# 2026-11-27 00:00 IST == 2026-11-26 18:30 UTC
MIDNIGHT_IST = datetime(2026, 11, 26, 18, 30, tzinfo=UTC)


def test_best_window_is_cleanest_daytime_pair() -> None:
    aqis: list[int | None] = [300] * 24
    aqis[3] = aqis[4] = 50  # 03:00-05:00 local: clean but at night -> ignored
    aqis[15] = 120  # 15:00 local
    aqis[16] = 140  # 16:00 local
    window = best_window(_hours(aqis, MIDNIGHT_IST), IST)
    assert window is not None
    assert window.start == MIDNIGHT_IST + timedelta(hours=15)
    assert window.end == MIDNIGHT_IST + timedelta(hours=17)
    assert window.mean_aqi == 130
    assert window.category == "moderate"


def test_best_window_skips_gaps_and_returns_none_without_data() -> None:
    assert best_window(_hours([None] * 24, MIDNIGHT_IST), IST) is None


def test_best_window_window_must_end_by_19_local() -> None:
    aqis: list[int | None] = [300] * 24
    aqis[18] = aqis[19] = 10  # 18:00-20:00 local, starts after 17:00 -> not allowed
    window = best_window(_hours(aqis, MIDNIGHT_IST), IST)
    assert window is not None
    # The 18:00 start (mean 10) is not allowed; the latest allowed start is 17:00 -> (300+10)/2.
    assert window.start == MIDNIGHT_IST + timedelta(hours=17)
    assert window.mean_aqi == 155


def test_day_outlooks_group_by_local_date() -> None:
    aqis: list[int | None] = [100] * 24 + [250] * 24 + [None] * 24 + [80] * 24
    outlooks = day_outlooks(_hours(aqis, MIDNIGHT_IST), IST)
    assert [o.date.isoformat() for o in outlooks] == ["2026-11-27", "2026-11-28", "2026-11-29"]
    assert outlooks[0].max_aqi == 100
    assert outlooks[1].max_category == "poor"
    assert outlooks[2].max_aqi is None
    assert outlooks[2].best_window is None
    assert outlooks[2].no_window_reason == "no_data"
    assert outlooks[0].no_window_reason is None


def test_no_window_left_today_is_reported_as_past() -> None:
    evening = MIDNIGHT_IST + timedelta(hours=19)  # 19:00 IST: daytime slots are over
    outlooks = day_outlooks(_hours([200] * 5 + [150] * 24, evening), IST)
    assert outlooks[0].best_window is None
    assert outlooks[0].no_window_reason == "past"
    assert outlooks[1].best_window is not None


def test_why_today_uses_ventilation_index_only_when_air_is_bad() -> None:
    calm = WeatherNow(temperature_c=12, wind_kmh=3, boundary_layer_m=150)  # VI 125 m2/s
    breezy = WeatherNow(temperature_c=20, wind_kmh=20, boundary_layer_m=1500)  # VI 8333
    unknown = WeatherNow(temperature_c=None, wind_kmh=None, boundary_layer_m=None)
    assert why_today(None, "severe") == []
    assert why_today(calm, "very_poor") == ["poor_ventilation"]
    assert why_today(calm, "good") == []  # clean night: nothing to explain
    assert why_today(calm, "satisfactory") == []
    assert why_today(breezy, "poor") == []
    assert why_today(unknown, "poor") == []
