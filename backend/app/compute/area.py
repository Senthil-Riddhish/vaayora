"""The block of grid cells around a place, for the air map. Pure functions, no I/O.

- A 5 x 5 block of 0.1° cells (about 55 km across) centred on the chosen place's cell.
- Directions are 8-point compass bearings from the centre cell; distances are great-circle
  kilometres between cell centres (stations: from the centre cell, not from the person).
- Per hour, the worst and cleanest cell (by AQI estimate) and whether every cell with data is
  in the same CPCB category ("about the same everywhere").
"""

import math
from collections.abc import Sequence

from app.compute.grid import CELL_DEG, GridCell
from app.models.air import Category, Direction, MapHourSummary

RADIUS_CELLS = 2  # 5 x 5
# The model behind the squares (CAMS global) has ~0.4° (~44 km) detail, so values within this
# many AQI points are treated as "about the same" rather than a real difference.
SAME_SPREAD_AQI = 15
CALM_KMH = 3.0  # below this, wind moves little: pollution tends to build up
EARTH_KM = 6371.0
DIRECTIONS: tuple[Direction, ...] = ("n", "ne", "e", "se", "s", "sw", "w", "nw")


def block(center: GridCell, radius: int = RADIUS_CELLS) -> list[tuple[GridCell, int, int]]:
    """(cell, row, col) from south-west to north-east; row/col are offsets from the centre.
    Cells past the poles or the date line are skipped."""
    cells = []
    for row in range(-radius, radius + 1):
        for col in range(-radius, radius + 1):
            lat_index, lon_index = center.lat_index + row, center.lon_index + col
            if -900 <= lat_index <= 899 and -1800 <= lon_index <= 1799:
                cells.append((GridCell(lat_index, lon_index), row, col))
    return cells


def bounds(cell: GridCell) -> tuple[float, float, float, float]:
    south = round(cell.lat_index * CELL_DEG, 2)
    west = round(cell.lon_index * CELL_DEG, 2)
    return south, west, round(south + CELL_DEG, 2), round(west + CELL_DEG, 2)


def distance_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return round(2 * EARTH_KM * math.asin(math.sqrt(h)), 1)


def bearing_deg(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    x = math.sin(lon2 - lon1) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(lon2 - lon1)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def compass(degrees: float) -> Direction:
    return DIRECTIONS[round((degrees % 360) / 45) % 8]


def direction(a: tuple[float, float], b: tuple[float, float]) -> Direction | None:
    """Compass direction from a to b; None when they are the same point (under 1 km)."""
    if distance_km(a, b) < 1:
        return None
    return compass(bearing_deg(a, b))


def towards(from_deg: float | None) -> Direction | None:
    """Wind is reported as where it blows FROM; polluted air moves the opposite way."""
    return None if from_deg is None else compass(from_deg + 180)


def is_calm(speed_kmh: float | None) -> bool:
    return speed_kmh is not None and speed_kmh < CALM_KMH


def hour_summary(
    aqi: Sequence[int | None],
    categories: Sequence[Category | None],
    centre: int | None = None,
) -> MapHourSummary:
    """Worst and cleanest cell for one hour. Ties go to the centre (your own area), then to the
    nearest-to-first cell, so a tie never sends people looking elsewhere for no reason."""
    known = [(value, i) for i, value in enumerate(aqi) if value is not None]
    if not known:
        return MapHourSummary(worst=None, cleanest=None, same_category=False)

    def tie(i: int) -> int:
        return 0 if i == centre else 1

    worst = max(known, key=lambda pair: (pair[0], -tie(pair[1]), -pair[1]))[1]
    cleanest = min(known, key=lambda pair: (pair[0], tie(pair[1]), pair[1]))[1]
    present = {c for c in categories if c is not None}
    values = [value for value, _ in known]
    same = len(present) == 1 or max(values) - min(values) < SAME_SPREAD_AQI
    return MapHourSummary(worst=worst, cleanest=cleanest, same_category=same)
