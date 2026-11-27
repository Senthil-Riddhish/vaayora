"""Location → 0.1° grid cell (≈ 11 km). Used for privacy (exact coordinates are never
stored or sent onwards) and as the cache key. Queries use the cell centre."""

import math
from dataclasses import dataclass

CELL_DEG = 0.1


@dataclass(frozen=True)
class GridCell:
    lat_index: int
    lon_index: int

    @property
    def id(self) -> str:
        return f"{self.lat_index}_{self.lon_index}"

    @property
    def center(self) -> tuple[float, float]:
        lat = round((self.lat_index + 0.5) * CELL_DEG, 2)
        lon = round((self.lon_index + 0.5) * CELL_DEG, 2)
        return lat, lon


def to_cell(lat: float, lon: float) -> GridCell:
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("coordinates out of range")
    # The tiny epsilon stops float noise (28.6 / 0.1 = 285.999…) from shifting a cell.
    lat_index = min(math.floor(lat / CELL_DEG + 1e-9), 899)
    lon_index = min(math.floor(lon / CELL_DEG + 1e-9), 1799)
    return GridCell(lat_index, lon_index)
