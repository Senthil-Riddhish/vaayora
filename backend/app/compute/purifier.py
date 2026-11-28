"""Time for an air purifier to clean a room (well-mixed room model; see factors.py)."""

import math

from app.compute.factors import DEFAULT_CEILING_M, GOOD_ACH, OK_ACH
from app.models.plan import PurifierResult

MIN_ROOM_M2, MAX_ROOM_M2 = 3.0, 200.0
MIN_HEIGHT_M, MAX_HEIGHT_M = 2.0, 6.0
MIN_CADR, MAX_CADR = 10.0, 3000.0


def clean_time(
    room_m2: float, cadr_m3h: float, height_m: float = DEFAULT_CEILING_M
) -> PurifierResult:
    if not MIN_ROOM_M2 <= room_m2 <= MAX_ROOM_M2:
        raise ValueError("room size out of range")
    if not MIN_HEIGHT_M <= height_m <= MAX_HEIGHT_M:
        raise ValueError("ceiling height out of range")
    if not MIN_CADR <= cadr_m3h <= MAX_CADR:
        raise ValueError("CADR out of range")
    volume = room_m2 * height_m
    ach = cadr_m3h / volume
    minutes = math.ceil(math.log(10) / ach * 60)
    rating = "good" if ach >= GOOD_ACH else "ok" if ach >= OK_ACH else "undersized"
    return PurifierResult(
        room_m2=room_m2,
        height_m=height_m,
        cadr_m3h=cadr_m3h,
        volume_m3=round(volume, 1),
        air_changes_per_hour=round(ach, 1),
        minutes_to_clean=minutes,
        rating=rating,
    )
