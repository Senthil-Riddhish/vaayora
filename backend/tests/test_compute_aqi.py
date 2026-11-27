"""CPCB NAQI tests: every band edge, worked examples, averaging rules, CPCB minimums."""

from datetime import UTC, datetime, timedelta

import pytest

from app.compute.aqi import (
    BREAKPOINTS,
    aqi_at,
    aqi_from_averages,
    averaged_concentrations,
    category,
    sub_index,
    to_cpcb_unit,
)
from app.compute.grid import to_cell
from app.models.air import HourlySeries, Pollutant


@pytest.mark.parametrize("pollutant", list(BREAKPOINTS))
def test_every_band_edge_maps_to_its_upper_index(pollutant: Pollutant) -> None:
    for upper_c, upper_i in BREAKPOINTS[pollutant]:
        assert sub_index(pollutant, upper_c) == upper_i


@pytest.mark.parametrize(
    ("pollutant", "concentration", "expected"),
    [
        ("pm2_5", 0, 0),
        ("pm2_5", 15, 25),
        ("pm2_5", 45, 75),
        ("pm2_5", 75, 150),
        ("pm2_5", 186, 351),  # Delhi winter: 300 + (186-120) * 100/130 = 350.8
        ("pm2_5", 30.5, 51),  # between printed bands -> no gap
        ("pm10", 290, 240),  # 200 + (290-250) * 100/100
        ("no2", 61, 76),  # 50 + 21 * 50/40 = 76.25
        ("so2", 12, 15),
        ("co", 1.9, 95),  # mg/m³
        ("o3", 18, 18),
        ("pm2_5", 1000, 500),  # capped
        ("pm10", 600, 500),
    ],
)
def test_worked_examples(pollutant: Pollutant, concentration: float, expected: int) -> None:
    assert sub_index(pollutant, concentration) == expected


def test_negative_concentration_rejected() -> None:
    with pytest.raises(ValueError):
        sub_index("pm2_5", -1)


@pytest.mark.parametrize(
    ("aqi", "name"),
    [
        (0, "good"),
        (50, "good"),
        (51, "satisfactory"),
        (100, "satisfactory"),
        (101, "moderate"),
        (200, "moderate"),
        (201, "poor"),
        (300, "poor"),
        (301, "very_poor"),
        (400, "very_poor"),
        (401, "severe"),
        (500, "severe"),
        (999, "severe"),
    ],
)
def test_categories(aqi: int, name: str) -> None:
    assert category(aqi) == name


def test_co_is_converted_to_mg() -> None:
    assert to_cpcb_unit("co", 1900) == 1.9
    assert to_cpcb_unit("pm2_5", 1900) == 1900


def test_overall_aqi_is_max_sub_index_and_names_dominant() -> None:
    result = aqi_from_averages({"pm2_5": 186, "pm10": 290, "no2": 61, "co": 1.9})
    assert result is not None
    assert result.aqi == 351
    assert result.category == "very_poor"
    assert result.dominant_pollutant == "pm2_5"
    co = next(p for p in result.pollutants if p.pollutant == "co")
    assert co.unit == "mgm3"


def test_needs_three_pollutants() -> None:
    assert aqi_from_averages({"pm2_5": 100, "pm10": 100}) is None


def test_needs_a_particulate() -> None:
    assert aqi_from_averages({"no2": 50, "so2": 20, "o3": 30}) is None


def _series(values: dict[Pollutant, list[float | None]]) -> HourlySeries:
    start = datetime(2026, 11, 27, tzinfo=UTC)
    n = len(next(iter(values.values())))
    return HourlySeries(times=[start + timedelta(hours=i) for i in range(n)], values_ugm3=values)


def test_24h_mean_and_8h_max() -> None:
    o3 = [10.0] * 16 + [100.0] * 8  # max 8-h mean = 100
    co = [1000.0] * 24  # 1000 µg/m³ = 1 mg/m³
    s = _series({"pm2_5": [60.0] * 24, "pm10": [100.0] * 24, "o3": o3, "co": co})
    avg = averaged_concentrations(s.values_ugm3, 23)
    assert avg == {"pm2_5": 60.0, "pm10": 100.0, "co": 1.0, "o3": 100.0}
    result = aqi_at(s, 23)
    assert result is not None
    assert result.aqi == 100


def test_needs_16_valid_hours_for_24h_pollutants() -> None:
    fifteen: list[float | None] = [50.0] * 15 + [None] * 9
    sixteen: list[float | None] = [50.0] * 16 + [None] * 8
    assert "pm2_5" not in averaged_concentrations({"pm2_5": fifteen}, 23)
    assert averaged_concentrations({"pm2_5": sixteen}, 23)["pm2_5"] == 50.0


def test_needs_6_of_8_hours_for_8h_pollutants() -> None:
    sparse: list[float | None] = [40.0, None, None, None] * 6
    assert "o3" not in averaged_concentrations({"o3": sparse}, 23)


def test_not_enough_history_returns_empty() -> None:
    assert averaged_concentrations({"pm2_5": [50.0] * 30}, 10) == {}


def test_missing_or_short_series_is_skipped() -> None:
    assert averaged_concentrations({"pm2_5": [50.0] * 10}, 23) == {}


def test_implausible_spikes_count_as_missing() -> None:
    values: list[float | None] = [999_999.0] * 4 + [60.0] * 20
    assert averaged_concentrations({"pm2_5": values}, 23)["pm2_5"] == 60.0
    from app.compute.aqi import hourly_estimate_at

    s = _series({"pm2_5": [5000.0], "pm10": [100.0], "no2": [20.0], "o3": [10.0]})
    result = hourly_estimate_at(s, 0)
    assert result is not None
    assert result.dominant_pollutant == "pm10"  # the 5000 spike was ignored


def test_negative_values_are_ignored() -> None:
    values: list[float | None] = [-1.0] * 8 + [30.0] * 16
    assert averaged_concentrations({"pm2_5": values}, 23)["pm2_5"] == 30.0


@pytest.mark.parametrize(
    ("lat", "lon", "cell_id", "center"),
    [
        (28.6139, 77.2090, "286_772", (28.65, 77.25)),
        (28.6, 77.2, "286_772", (28.65, 77.25)),
        (19.0760, 72.8777, "190_728", (19.05, 72.85)),
        (-33.87, 151.21, "-339_1512", (-33.85, 151.25)),
        (90, 180, "899_1799", (89.95, 179.95)),
    ],
)
def test_grid_cell(lat: float, lon: float, cell_id: str, center: tuple[float, float]) -> None:
    cell = to_cell(lat, lon)
    assert cell.id == cell_id
    assert cell.center == center


def test_grid_rejects_out_of_range() -> None:
    with pytest.raises(ValueError):
        to_cell(91, 0)


def test_hourly_estimate_uses_only_that_hour() -> None:
    from app.compute.aqi import hourly_estimate_at

    s = _series(
        {
            "pm2_5": [186.0, 45.0],
            "pm10": [290.0, 90.0],
            "co": [1900.0, None],
            "no2": [-1.0, 20.0],
        }
    )
    first = hourly_estimate_at(s, 0)
    second = hourly_estimate_at(s, 1)
    assert first is not None
    assert first.aqi == 351
    assert {p.pollutant for p in first.pollutants} == {"pm2_5", "pm10", "co"}
    assert second is not None
    assert second.aqi == 90  # PM10 90 -> 90 beats PM2.5 45 -> 75
    assert hourly_estimate_at(s, 5) is None  # out of range -> nothing
