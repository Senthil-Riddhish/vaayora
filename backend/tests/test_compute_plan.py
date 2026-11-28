"""Phase 4 compute: risk, exposure, daily plan, impact, purifier. Pure functions, table-driven."""

import math
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest

from app.compute import daily_plan, exposure, impact, purifier, risk
from app.compute.aqi import category
from app.compute.factors import CO2_KG_PER_KM, DAYS_PER_MONTH
from app.compute.grid import from_id, to_cell
from app.models.air import HourlyAqi, TimeWindow
from app.models.family import Member

IST = 19800
# Local midnight 2026-11-28 in IST, as UTC.
MIDNIGHT = datetime(2026, 11, 27, 18, 30, tzinfo=UTC)
DAY = date(2026, 11, 28)


def member(**overrides: object) -> Member:
    base: dict[str, object] = {
        "id": uuid4(),
        "nickname": "Dad",
        "age_band": "18_59",
        "commute_mode": "none",
        "commute_minutes": 0,
        "outdoor_minutes": 0,
        "mask_type": "none",
        "conditions": [],
        "created_at": MIDNIGHT,
    }
    base.update(overrides)
    return Member.model_validate(base)


def day_hours(aqi_by_hour: dict[int, int], pm25: float | None = 100.0) -> list[HourlyAqi]:
    """24 local hours; hours not listed get AQI 150. pm25 scales with AQI when given."""
    hours = []
    for h in range(24):
        aqi = aqi_by_hour.get(h, 150)
        hours.append(
            HourlyAqi(
                time=MIDNIGHT + timedelta(hours=h),
                aqi=aqi,
                category=category(aqi),
                dominant_pollutant="pm2_5",
                pm25_ugm3=None if pm25 is None else pm25 * aqi / 150,
            )
        )
    return hours


def window(start_hour: int, aqi: int) -> TimeWindow:
    start = MIDNIGHT + timedelta(hours=start_hour)
    return TimeWindow(
        start=start, end=start + timedelta(hours=2), mean_aqi=aqi, category=category(aqi)
    )


def plan_for(m: Member, hours: list[HourlyAqi], best: TimeWindow | None, **kw: object):  # type: ignore[no-untyped-def]
    return daily_plan.member_plan(
        m,
        day=DAY,
        day_hours=hours,
        best_window=best,
        no_window_reason=None if best else "past",
        utc_offset_seconds=IST,
        **kw,  # type: ignore[arg-type]
    )


# ---------- risk ----------


@pytest.mark.parametrize(
    ("age_band", "conditions", "expected"),
    [
        ("18_59", [], "typical"),
        ("13_17", [], "raised"),
        ("18_59", ["allergies"], "raised"),
        ("0_5", [], "higher"),
        ("6_12", [], "higher"),
        ("60_plus", [], "higher"),
        ("18_59", ["asthma"], "higher"),
        ("18_59", ["copd"], "higher"),
        ("18_59", ["heart"], "higher"),
        ("18_59", ["pregnant"], "higher"),
        ("13_17", ["allergies", "asthma"], "higher"),
    ],
)
def test_sensitivity(age_band: str, conditions: list[str], expected: str) -> None:
    assert risk.sensitivity(age_band, conditions) == expected


@pytest.mark.parametrize(
    ("aqi", "typical", "raised", "higher"),
    [
        (0, "low", "low", "low"),
        (50, "low", "low", "low"),
        (51, "low", "low", "moderate"),
        (100, "low", "low", "moderate"),
        (101, "low", "moderate", "high"),
        (200, "low", "moderate", "high"),
        (201, "moderate", "high", "very_high"),
        (301, "high", "high", "very_high"),
        (401, "very_high", "very_high", "very_high"),
        (500, "very_high", "very_high", "very_high"),
    ],
)
def test_risk_table_at_cpcb_boundaries(aqi: int, typical: str, raised: str, higher: str) -> None:
    cat = category(aqi)
    assert risk.risk_level(cat, "typical") == typical
    assert risk.risk_level(cat, "raised") == raised
    assert risk.risk_level(cat, "higher") == higher


def test_risk_helpers() -> None:
    assert risk.risk_level(None, "higher") is None
    assert risk.worst([None, "low", "high", "moderate"]) == "high"
    assert risk.worst([None, None]) is None
    assert risk.at_least("high", "moderate")
    assert not risk.at_least(None, "low")
    hourly = risk.hourly_risk(day_hours({}), "typical")
    assert len(hourly) == 24 and hourly[0].risk == "low"


# ---------- exposure ----------


def test_dose_formula() -> None:
    # 100 µg/m³ x 1.62 m³/h x 1 h x (1 - 0.65)
    assert exposure.dose_ug(100, 60, 1.62, 0.65) == pytest.approx(56.7)
    assert exposure.dose_ug(0, 60, 1.62, 0) == 0
    with pytest.raises(ValueError):
        exposure.dose_ug(-1, 60, 1, 0)
    with pytest.raises(ValueError):
        exposure.dose_ug(10, 60, 1, 1.5)


@pytest.mark.parametrize(
    ("mask", "age_band", "credit"),
    [
        ("n95", "18_59", 0.65),
        ("n95", "6_12", 0.325),
        ("n95", "0_5", 0.0),  # masks not advised under 6
        ("surgical", "60_plus", 0.3),
        ("cloth", "13_17", 0.1),
        ("none", "18_59", 0.0),
    ],
)
def test_mask_credit(mask: str, age_band: str, credit: float) -> None:
    assert exposure.mask_credit(mask, age_band) == pytest.approx(credit)  # type: ignore[arg-type]


def test_breathing_rates_from_epa_table() -> None:
    assert exposure.breathing_m3h("18_59", "moderate") == 1.62
    assert exposure.breathing_m3h("0_5", "light") == 0.66


def test_exposure_avoided_by_window_and_mask() -> None:
    est = exposure.exposure_estimate(
        age_band="18_59",
        commute_mode="walk",
        commute_minutes=60,
        outdoor_minutes=60,
        usual_mask="none",
        planned_mask="n95",
        day_mean_pm25=200,
        window_mean_pm25=100,
    )
    assert est is not None
    usual = 200 * 1.62 * 1 + 200 * 1.62 * 1
    planned = 200 * 1.62 * 0.35 + 100 * 1.62 * 0.35
    assert est.usual_ug == round(usual)
    assert est.planned_ug == round(planned)
    assert est.avoided_ug == round(usual - planned)
    assert est.avoided_pct == round(100 * (usual - planned) / usual)


def test_exposure_only_two_hours_move_and_never_weaker_mask() -> None:
    est = exposure.exposure_estimate(
        age_band="18_59",
        commute_mode="none",
        commute_minutes=0,
        outdoor_minutes=240,
        usual_mask="n95",
        planned_mask="none",  # plan never lowers protection
        day_mean_pm25=100,
        window_mean_pm25=50,
    )
    assert est is not None
    credit = 0.35
    assert est.planned_ug == round((50 * 2 + 100 * 2) * 1.62 * credit)


def test_exposure_none_without_time_or_data() -> None:
    kwargs = {
        "age_band": "18_59",
        "commute_mode": "car",
        "usual_mask": "none",
        "planned_mask": "none",
        "window_mean_pm25": None,
    }
    assert (
        exposure.exposure_estimate(
            commute_minutes=0,
            outdoor_minutes=0,
            day_mean_pm25=100,
            **kwargs,  # type: ignore[arg-type]
        )
        is None
    )
    assert (
        exposure.exposure_estimate(
            commute_minutes=30,
            outdoor_minutes=0,
            day_mean_pm25=None,
            **kwargs,  # type: ignore[arg-type]
        )
        is None
    )
    same = exposure.exposure_estimate(
        commute_minutes=30,
        outdoor_minutes=0,
        day_mean_pm25=100,
        **kwargs,  # type: ignore[arg-type]
    )
    assert same is not None and same.avoided_ug == 0 and same.avoided_pct == 0


def test_window_worse_than_average_is_not_counted_as_better() -> None:
    est = exposure.exposure_estimate(
        age_band="18_59",
        commute_mode="none",
        commute_minutes=0,
        outdoor_minutes=60,
        usual_mask="none",
        planned_mask="none",
        day_mean_pm25=50,
        window_mean_pm25=80,
    )
    assert est is not None and est.avoided_ug == 0


# ---------- impact ----------


def test_distance_and_options_for_a_car_commute() -> None:
    assert impact.distance_km("car", 60) == 20.0
    options = impact.options_for("car", 60)
    codes = [o.option for o in options]
    assert codes == ["work_from_home", "to_metro", "to_bus", "carpool"]  # biggest saving first
    metro = next(o for o in options if o.option == "to_metro")
    expected = (CO2_KG_PER_KM["car"] - CO2_KG_PER_KM["metro"]) * 20
    assert metro.co2_kg_day == round(expected, 2)
    assert metro.co2_kg_month == round(expected * DAYS_PER_MONTH, 1)
    carpool = next(o for o in options if o.option == "carpool")
    assert carpool.co2_kg_day == round(CO2_KG_PER_KM["car"] / 2 * 20, 2)


@pytest.mark.parametrize(
    ("mode", "minutes", "expected"),
    [
        ("car", 15, ["work_from_home", "walk_or_cycle", "to_metro", "to_bus", "carpool"]),
        ("two_wheeler", 30, ["work_from_home", "to_metro", "to_bus"]),
        ("two_wheeler", 10, ["work_from_home", "walk_or_cycle", "to_metro", "to_bus"]),
        ("bus", 60, ["work_from_home", "to_metro"]),
        ("metro", 60, ["work_from_home"]),
        ("walk", 60, []),
        ("cycle", 30, []),
        ("none", 0, []),
        ("car", 0, []),
    ],
)
def test_options_by_mode(mode: str, minutes: int, expected: list[str]) -> None:
    got = [o.option for o in impact.options_for(mode, minutes)]  # type: ignore[arg-type]
    assert sorted(got) == sorted(expected)


def test_best_option_skips_work_from_home() -> None:
    assert impact.best_option("car", 60) == "to_metro"
    assert impact.best_option("metro", 60) is None
    assert impact.best_option("none", 0) is None


def test_tree_days_and_bad_input() -> None:
    assert impact.tree_days(21.8) == 365
    assert impact.tree_days(0) == 0
    with pytest.raises(ValueError):
        impact.distance_km("car", -1)


# ---------- purifier ----------


def test_purifier_clean_time() -> None:
    result = purifier.clean_time(15, 250, 2.8)
    ach = 250 / 42
    assert result.volume_m3 == 42.0
    assert result.air_changes_per_hour == round(ach, 1)
    assert result.minutes_to_clean == math.ceil(math.log(10) / ach * 60)
    assert result.rating == "good"


@pytest.mark.parametrize(
    ("room", "cadr", "rating"), [(10, 150, "good"), (25, 250, "ok"), (25, 100, "undersized")]
)
def test_purifier_rating(room: float, cadr: float, rating: str) -> None:
    assert purifier.clean_time(room, cadr).rating == rating


@pytest.mark.parametrize(("room", "cadr", "height"), [(1, 100, 2.8), (15, 5, 2.8), (15, 100, 9)])
def test_purifier_rejects_out_of_range(room: float, cadr: float, height: float) -> None:
    with pytest.raises(ValueError):
        purifier.clean_time(room, cadr, height)


# ---------- grid ids ----------


def test_grid_id_roundtrip() -> None:
    cell = to_cell(28.61, 77.21)
    assert from_id(cell.id) == cell
    assert from_id("-339_184").center == (-33.85, 18.45)
    with pytest.raises(ValueError):
        from_id("999_10")
    with pytest.raises(ValueError):
        from_id("abc")


# ---------- daily plan ----------


def test_clean_day_needs_nothing() -> None:
    hours = day_hours(dict.fromkeys(range(24), 40))
    plan = plan_for(member(outdoor_minutes=60), hours, window(9, 40))
    assert plan.max_risk == "low"
    assert plan.outdoor == "ok"
    assert plan.mask == "none_needed" and not plan.mask_upgrade
    assert plan.notes == [] and plan.indoor == []
    assert plan.disclaimer is True
    assert plan.hourly == []


def test_poor_day_for_an_older_adult() -> None:
    hours = day_hours({**dict.fromkeys(range(24), 250), 15: 180, 16: 180, 20: 350, 21: 350})
    m = member(age_band="60_plus", outdoor_minutes=45, mask_type="surgical")
    plan = plan_for(m, hours, window(15, 180), include_hourly=True)
    assert plan.sensitivity == "higher"
    assert plan.max_risk == "very_high"  # Poor for a sensitive person
    assert plan.outdoor == "shorten"  # judged in the cleanest window (Moderate -> high)
    assert plan.outdoor_scope == "best_window"
    assert plan.mask == "n95_advised" and plan.mask_upgrade
    assert plan.mask_caution  # 60+: wear it only if breathing stays comfortable
    assert plan.peak_window is not None and plan.peak_window.mean_aqi == 350
    # A "moderate" window is not clean enough to air out the home.
    assert plan.indoor == ["windows_closed_peak", "avoid_indoor_smoke", "run_purifier"]
    assert len(plan.hourly) == 24
    assert plan.exposure is not None and plan.exposure.avoided_ug > 0


def test_children_masks_and_notes() -> None:
    hours = day_hours(dict.fromkeys(range(24), 450))
    toddler = plan_for(member(age_band="0_5"), hours, window(9, 420))
    assert toddler.mask == "not_for_age" and not toddler.mask_upgrade
    assert toddler.notes == ["outdoor_play_indoors", "follow_school_advisory"]
    child = plan_for(
        member(age_band="6_12", commute_mode="bus", commute_minutes=40), hours, window(9, 420)
    )
    assert child.mask == "n95_child_fit" and child.mask_upgrade
    assert child.notes == ["outdoor_play_indoors", "follow_school_advisory", "mask_while_waiting"]
    assert child.outdoor == "avoid"


@pytest.mark.parametrize(
    ("mode", "note"),
    [
        ("walk", "commute_mask_quiet_roads"),
        ("cycle", "commute_mask_quiet_roads"),
        ("two_wheeler", "commute_mask_quiet_roads"),
        ("car", "car_windows_recirculate"),
        ("metro", "mask_while_waiting"),
    ],
)
def test_commute_notes_on_a_severe_day(mode: str, note: str) -> None:
    hours = day_hours(dict.fromkeys(range(24), 420))
    plan = plan_for(member(commute_mode=mode, commute_minutes=60), hours, None)
    assert plan.notes == ["work_from_home_if_possible", note]
    assert plan.no_window_reason == "past"
    assert plan.outdoor == "avoid"  # no window: the day's worst


def test_health_conditions_raise_the_risk() -> None:
    hours = day_hours(dict.fromkeys(range(24), 150))
    healthy = plan_for(member(), hours, window(9, 150))
    asthma = plan_for(member(conditions=["asthma"]), hours, window(9, 150))
    assert healthy.max_risk == "low" and healthy.mask == "none_needed"
    assert asthma.max_risk == "high" and asthma.mask == "n95_advised"
    assert asthma.mask_caution and not healthy.mask_caution


def test_only_daytime_counts_for_max_risk() -> None:
    hours = day_hours({**dict.fromkeys(range(24), 80), 2: 450, 3: 450})
    plan = plan_for(member(), hours, window(9, 80))
    assert plan.max_risk == "low"
    assert plan.peak_window is not None and plan.peak_window.mean_aqi == 450  # night peak


def test_missing_data() -> None:
    hours = [
        HourlyAqi(
            time=MIDNIGHT + timedelta(hours=h),
            aqi=None,
            category=None,
            dominant_pollutant=None,
        )
        for h in range(24)
    ]
    plan = daily_plan.member_plan(
        member(outdoor_minutes=30),
        day=DAY,
        day_hours=hours,
        best_window=None,
        no_window_reason="no_data",
        utc_offset_seconds=IST,
    )
    assert plan.max_risk is None and plan.outdoor is None and plan.outdoor_scope is None
    assert plan.mask == "unknown"  # missing data is never "no mask needed"
    assert plan.peak_window is None and plan.exposure is None
    assert plan.no_window_reason == "no_data"


def test_evening_plan_uses_remaining_hours() -> None:
    # Today after 19:00: no daytime hours left, so the rest of the evening counts.
    hours = [
        h
        for h in day_hours(dict.fromkeys(range(24), 320))
        if h.time >= MIDNIGHT + timedelta(hours=20)
    ]
    plan = plan_for(member(), hours, None)
    assert plan.max_risk == "high"


def test_hours_on_local_day() -> None:
    hours = day_hours({})
    extra = HourlyAqi(
        time=MIDNIGHT + timedelta(hours=24), aqi=10, category="good", dominant_pollutant=None
    )
    assert len(daily_plan.hours_on([*hours, extra], DAY, IST)) == 24
    assert daily_plan.peak_window([]) is None


def test_low_emission_tip_in_plan() -> None:
    hours = day_hours({})
    plan = plan_for(member(commute_mode="car", commute_minutes=60), hours, window(9, 150))
    assert plan.low_emission_tip == "to_metro"


@pytest.mark.parametrize(
    ("aqi", "age_band", "mask"),
    [
        (40, "18_59", "none_needed"),
        (250, "18_59", "optional"),  # Poor for a typical adult: moderate risk
        (250, "6_12", "n95_child_fit"),  # Poor for a child: very high risk
        (80, "0_5", "not_for_age"),  # Satisfactory for a toddler: moderate risk
        (40, "0_5", "none_needed"),
    ],
)
def test_mask_advice_levels(aqi: int, age_band: str, mask: str) -> None:
    hours = day_hours(dict.fromkeys(range(24), aqi))
    assert plan_for(member(age_band=age_band), hours, window(9, aqi)).mask == mask


def test_toddlers_never_get_mask_notes() -> None:
    hours = day_hours(dict.fromkeys(range(24), 350))
    for mode in ("walk", "bus", "metro", "two_wheeler"):
        plan = plan_for(
            member(age_band="0_5", commute_mode=mode, commute_minutes=20), hours, window(9, 320)
        )
        assert plan.mask == "not_for_age"
        assert "short_trip_away_from_traffic" in plan.notes
        assert not {"commute_mask_quiet_roads", "mask_while_waiting"} & set(plan.notes)


def test_outdoor_scope_without_window() -> None:
    hours = day_hours(dict.fromkeys(range(24), 150))
    plan = plan_for(member(), hours, None)
    assert plan.outdoor_scope == "day"


def test_work_from_home_for_sensitive_adults_on_very_poor_days() -> None:
    hours = day_hours(dict.fromkeys(range(24), 350))
    sensitive = plan_for(
        member(age_band="60_plus", commute_mode="bus", commute_minutes=40), hours, window(9, 320)
    )
    typical = plan_for(member(commute_mode="bus", commute_minutes=40), hours, window(9, 320))
    assert "work_from_home_if_possible" in sensitive.notes
    assert "work_from_home_if_possible" not in typical.notes


def test_a_severe_night_hour_does_not_close_schools() -> None:
    hours = day_hours({**dict.fromkeys(range(24), 150), 2: 450, 3: 450})
    plan = plan_for(member(age_band="6_12", commute_mode="bus", commute_minutes=30), hours, None)
    assert "follow_school_advisory" not in plan.notes
