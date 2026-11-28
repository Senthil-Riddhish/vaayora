"""Phase 7 compute: the person's usual day, the two health answers, purifier timing, outlook."""

from datetime import date, timedelta

import pytest

from app.compute import daily_plan, routine
from app.compute.factors import BREATHING_M3H, EFFORT_ACTIVITY
from app.compute.risk import sensitivity
from app.models.air import DayOutlook
from app.models.family import HomePurifier, RoutineItem
from tests.test_compute_plan import DAY, IST, MIDNIGHT, day_hours, member, plan_for, window


def item(kind: str, start_hour: int, minutes: int = 60, effort: str = "moderate") -> RoutineItem:
    return RoutineItem.model_validate(
        {"kind": kind, "start_hour": start_hour, "minutes": minutes, "effort": effort}
    )


def advise(m_kwargs: dict[str, object], it: RoutineItem, hours: list) -> routine.RoutineAdvice:  # type: ignore[type-arg]
    m = member(**m_kwargs)
    return routine.advise(
        it,
        day=DAY,
        day_hours=hours,
        group=daily_plan.member_group(m),
        utc_offset_seconds=IST,
    )


OLDER = {"age_band": "60_plus"}  # "higher" sensitivity: Moderate AQI is already high risk


# ---------- sensitivity from the two yes/no answers ----------


@pytest.mark.parametrize(
    ("age_band", "conditions", "inhaler", "breathless", "expected"),
    [
        ("18_59", [], False, False, "typical"),
        ("18_59", [], True, False, "raised"),  # inhaler alone: at least raised
        ("18_59", ["asthma"], True, False, "higher"),  # never lowered
        ("18_59", [], False, True, "raised"),  # one step stricter
        ("13_17", [], False, True, "higher"),
        ("60_plus", [], False, True, "higher"),  # capped
        ("18_59", [], True, True, "higher"),  # inhaler → raised, then one step
    ],
)
def test_sensitivity_with_health_answers(
    age_band: str, conditions: list[str], inhaler: bool, breathless: bool, expected: str
) -> None:
    got = sensitivity(age_band, conditions, reliever_inhaler=inhaler, breathless_easily=breathless)
    assert got == expected


# ---------- routine advice ----------


def test_walk_moves_to_a_cleaner_time() -> None:
    # 06:00 is Poor (very high for 60+); 15:00 is Satisfactory (moderate); the rest Moderate.
    hours = day_hours({6: 250, 15: 80})
    got = advise(OLDER, item("walk", 6), hours)
    assert (got.risk, got.action) == ("very_high", "move")
    assert got.move_to is not None and got.move_to.start == MIDNIGHT + timedelta(hours=15)
    assert got.move_to.end - got.move_to.start == timedelta(minutes=60)
    assert got.move_to_risk == "moderate"
    assert got.start == MIDNIGHT + timedelta(hours=6)


def test_a_moved_item_must_end_by_19() -> None:
    hours = day_hours({6: 250, 17: 80, 18: 80})
    got = advise(OLDER, item("walk", 6, minutes=120), hours)
    assert got.action == "move" and got.move_to is not None
    assert got.move_to.start == MIDNIGHT + timedelta(hours=17)  # 18:00 + 2 h would pass 19:00


def test_hard_effort_on_a_high_day_goes_indoors() -> None:
    got = advise(OLDER, item("exercise", 6, effort="hard"), day_hours({6: 150, 15: 80}))
    assert (got.risk, got.action) == ("high", "indoors")


@pytest.mark.parametrize(
    ("aqi", "action"),
    [(40, "keep"), (80, "take_it_easy"), (150, "shorten"), (250, "indoors")],
)
def test_no_cleaner_time_falls_back_by_risk(aqi: int, action: str) -> None:
    hours = day_hours({h: aqi for h in range(24)})
    assert advise(OLDER, item("walk", 8), hours).action == action


@pytest.mark.parametrize("kind", ["school", "office", "travel_out", "travel_back"])
def test_fixed_items_are_never_moved(kind: str) -> None:
    got = advise(OLDER, item(kind, 8, minutes=360), day_hours({8: 250, 15: 40}))
    assert got.action == "fixed" and got.move_to is None and got.risk == "very_high"


def test_past_and_unknown() -> None:
    later = [h for h in day_hours({}) if h.time >= MIDNIGHT + timedelta(hours=12)]
    assert advise(OLDER, item("walk", 6), later).action == "past"
    blank = [h.model_copy(update={"aqi": None, "category": None}) for h in day_hours({})]
    assert advise(OLDER, item("walk", 6), blank).action == "unknown"


def test_routine_items_come_in_order_of_the_day() -> None:
    m = member(routine=[item("play", 17).model_dump(), item("walk", 6).model_dump()])
    plan = plan_for(m, day_hours({}), window(15, 150))
    assert [r.kind for r in plan.routine] == ["walk", "play"]


# ---------- plan additions ----------


@pytest.mark.parametrize(("aqi", "expected"), [(40, False), (150, True)])
def test_inhaler_reminder_only_on_moderate_or_worse_days(aqi: int, expected: bool) -> None:
    m = member(reliever_inhaler=True)
    plan = plan_for(m, day_hours({h: aqi for h in range(24)}), None)
    assert plan.inhaler_reminder is expected


def test_no_inhaler_no_reminder() -> None:
    plan = plan_for(member(), day_hours({h: 450 for h in range(24)}), None)
    assert plan.inhaler_reminder is False


def test_bedroom_purifier_advice() -> None:
    purifier = HomePurifier(cadr_m3h=300, room_m2=12)
    bad = day_hours({h: 250 for h in range(24)})
    plan = plan_for(member(sleeps_in_purifier_room=True), bad, None, purifier=purifier)
    assert plan.purifier is not None
    assert plan.purifier.minutes_to_clean == 16 and plan.purifier.rating == "good"
    # Not in that room, no purifier, or a clean day: no line.
    assert plan_for(member(), bad, None, purifier=purifier).purifier is None
    assert plan_for(member(sleeps_in_purifier_room=True), bad, None).purifier is None
    clean = day_hours({h: 40 for h in range(24)})
    assert (
        plan_for(member(sleeps_in_purifier_room=True), clean, None, purifier=purifier).purifier
        is None
    )


def test_outlook_gives_windows_only_for_the_first_three_days() -> None:
    hours = []
    days = []
    for offset in range(6):
        shifted = [
            h.model_copy(update={"time": h.time + timedelta(days=offset)})
            for h in day_hours({12: 80})
        ]
        hours.extend(shifted)
        days.append(
            DayOutlook(
                date=DAY + timedelta(days=offset),
                max_aqi=150,
                max_category="moderate",
                best_window=window(12, 80).model_copy(
                    update={
                        "start": window(12, 80).start + timedelta(days=offset),
                        "end": window(12, 80).end + timedelta(days=offset),
                    }
                ),
            )
        )
    got = daily_plan.outlook("higher", hours, days, IST)
    assert [d.date for d in got] == [DAY + timedelta(days=i) for i in range(5)]
    assert [d.less_certain for d in got] == [False, False, False, True, True]
    assert all(d.best_window is not None for d in got[:3])
    assert all(d.best_window is None for d in got[3:])
    assert got[0].max_risk == "high" and got[0].max_category == "moderate"
    assert got[0].date == date(2026, 11, 28)


# ---------- exposure from the routine ----------


def test_hard_effort_breathes_more() -> None:
    for band, rates in BREATHING_M3H.items():
        assert rates["light"] < rates["moderate"] < rates["high"], band
    assert EFFORT_ACTIVITY == {"light": "light", "moderate": "moderate", "hard": "high"}


def test_moving_the_walk_cuts_exposure() -> None:
    m = member(age_band="60_plus", routine=[item("walk", 6).model_dump()])
    plan = plan_for(m, day_hours({6: 250, 15: 80}), window(15, 80))
    assert plan.routine[0].action == "move"
    assert plan.exposure is not None
    assert plan.exposure.planned_ug < plan.exposure.usual_ug
    # 1 h at PM2.5 250/150*100 vs 80/150*100, moderate breathing for 60+ (1.56 m³/h); the plan
    # also advises an N95 (65 % credit as worn) on this high-risk day.
    assert plan.exposure.usual_ug == round(100 * 250 / 150 * 1.56)
    assert plan.exposure.planned_ug == round(100 * 80 / 150 * 1.56 * (1 - 0.65))


def test_indoors_avoids_that_exposure_and_travel_keeps_it() -> None:
    m = member(
        age_band="60_plus",
        commute_mode="bus",
        routine=[
            item("exercise", 7, effort="hard").model_dump(),
            item("travel_out", 9, minutes=30).model_dump(),
        ],
    )
    plan = plan_for(m, day_hours({h: 150 for h in range(24)}), None)
    assert [r.action for r in plan.routine] == ["indoors", "fixed"]
    assert plan.exposure is not None
    travel = 100 * 1.0 * 0.72 * 0.5  # PM2.5 100, light breathing, 30 min
    exercise = 100 * 2.82 * 1.0  # hard effort for 60+, 1 h
    # N95 advised for the travel (60+ on a high day), none usually.
    assert plan.exposure.usual_ug == round(travel + exercise)
    assert plan.exposure.planned_ug == round(travel * (1 - 0.65))


def test_indoor_only_routine_uses_the_usual_estimate() -> None:
    m = member(outdoor_minutes=60, routine=[item("office", 9, minutes=480).model_dump()])
    plain = member(outdoor_minutes=60)
    hours = day_hours({})
    assert plan_for(m, hours, None).exposure == plan_for(plain, hours, None).exposure


# ---- review fixes ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("age_band", "aqi", "expected"),
    [
        ("0_5", 250, "not_for_age"),  # never a mask for under-6s, even on the way
        ("18_59", 40, "none_needed"),  # a clean day: no mask
        ("60_plus", 250, "n95_advised"),
    ],
)
def test_travel_items_carry_the_plans_mask_advice(age_band: str, aqi: int, expected: str) -> None:
    m = member(age_band=age_band, routine=[item("travel_out", 8, minutes=30).model_dump()])
    plan = plan_for(m, day_hours({h: aqi for h in range(24)}), None)
    assert plan.routine[0].action == "fixed"
    assert plan.routine[0].travel_mask == plan.mask == expected


def test_school_carries_no_travel_mask() -> None:
    m = member(age_band="6_12", routine=[item("school", 8, minutes=360).model_dump()])
    plan = plan_for(m, day_hours({h: 250 for h in range(24)}), None)
    assert plan.routine[0].travel_mask is None


def test_a_move_into_a_still_high_slot_says_keep_it_short_and_counts_half() -> None:
    # 06:00 is Poor (very high for 60+), the rest Moderate (high): the best slot is still high.
    m = member(age_band="60_plus", routine=[item("walk", 6).model_dump()])
    plan = plan_for(m, day_hours({6: 250}), None)
    walk = plan.routine[0]
    assert (walk.action, walk.move_to_risk, walk.keep_short) == ("move", "high", True)
    assert plan.exposure is not None
    # Half the minutes at the new time (PM2.5 100), N95 advised on this high-risk day.
    assert plan.exposure.planned_ug == round(100 * 1.56 * 0.5 * (1 - 0.65))
    clean = plan_for(m, day_hours({6: 250, 15: 80}), None).routine[0]
    assert clean.keep_short is False


def test_purifier_advice_counts_bad_nights() -> None:
    purifier = HomePurifier(cadr_m3h=300, room_m2=12)
    m = member(sleeps_in_purifier_room=True)
    # A clean day (Good 07-19) but a Severe night.
    night = day_hours({h: (40 if 7 <= h < 19 else 450) for h in range(24)})
    plan = plan_for(m, night, None, purifier=purifier)
    assert plan.max_risk == "low" and plan.purifier is not None


def test_todays_move_never_starts_in_an_hour_already_under_way() -> None:
    hours = day_hours({6: 250, 14: 80, 16: 90})
    not_before = MIDNIGHT + timedelta(hours=14, minutes=40)
    got = routine.advise(
        item("walk", 6),
        day=DAY,
        day_hours=hours,
        group="higher",
        utc_offset_seconds=IST,
        not_before=not_before,
    )
    assert got.move_to is not None and got.move_to.start == MIDNIGHT + timedelta(hours=16)


def test_slot_crossing_midnight_and_partial_hours() -> None:
    late = routine.item_slot(item("walk", 23, minutes=120), DAY, IST)
    covered = routine.hours_in(day_hours({}), late)
    assert [h.time for h in covered] == [MIDNIGHT + timedelta(hours=23)]
    part = routine.Slot(
        MIDNIGHT + timedelta(hours=6, minutes=30), MIDNIGHT + timedelta(hours=7, minutes=15)
    )
    assert len(routine.hours_in(day_hours({}), part)) == 2
    exact = routine.Slot(MIDNIGHT + timedelta(hours=6), MIDNIGHT + timedelta(hours=7))
    assert len(routine.hours_in(day_hours({}), exact)) == 1


def test_outlook_with_fewer_days() -> None:
    days = [
        DayOutlook(date=DAY, max_aqi=150, max_category="moderate", best_window=None),
        DayOutlook(date=DAY + timedelta(days=1), max_aqi=None, max_category=None, best_window=None),
    ]
    got = daily_plan.outlook("typical", day_hours({}), days, IST)
    assert len(got) == 2 and got[1].max_risk is None and got[1].max_category is None
