"""OpenAQ v3: nearest ground station (incl. CPCB/DPCC) and its last 24 hourly values.

Real-world data is messy, so:
- Only stations that reported within the last `RECENT` are considered (many stopped years ago).
- Stations often have duplicate sensors per pollutant; we use the one with a recent reading.
- Only mass units are used (µg/m³, or mg/m³ for CO converted to µg/m³). ppb/ppm sensors are
  skipped: their unit labels are unreliable in the CPCB feed.
Calls per lookup: 1 (locations) + 1 (latest) + 1 per pollutant (hours) ≤ 8.
"""

import asyncio
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from app.models.air import Pollutant
from app.tools.base import DEFAULT_RETRY, RetryPolicy, ToolError, get_json

TOOL = "openaq"
BASE = "https://api.openaq.org/v3"
RADIUS_M = 10_000
RECENT = timedelta(hours=3)

PARAMETERS: dict[str, Pollutant] = {
    "pm25": "pm2_5",
    "pm10": "pm10",
    "no2": "no2",
    "so2": "so2",
    "o3": "o3",
    "co": "co",
}
UGM3 = {"µg/m³", "μg/m³", "ug/m3"}
MGM3 = {"mg/m³", "mg/m3"}


@dataclass(frozen=True)
class StationHours:
    """Hourly values keyed by the hour's end time (UTC), µg/m³."""

    location_id: int
    name: str
    distance_km: float
    provider: str | None
    hourly_ugm3: dict[Pollutant, dict[datetime, float]]

    @property
    def latest(self) -> datetime | None:
        ends = [t for series in self.hourly_ugm3.values() for t in series]
        return max(ends) if ends else None

    @property
    def pm_latest(self) -> datetime | None:
        """How fresh the reading really is: the OLDEST last hour among the PM sensors present
        (a recent NO2 value must not make a 6-hour-old PM reading look current)."""
        lasts = [max(self.hourly_ugm3[p]) for p in ("pm2_5", "pm10") if self.hourly_ugm3.get(p)]
        return min(lasts) if lasts else None


def _utc(value: Any) -> datetime | None:
    if not isinstance(value, dict) or not isinstance(value.get("utc"), str):
        return None
    try:
        return datetime.fromisoformat(value["utc"].replace("Z", "+00:00"))
    except ValueError:
        return None


def _unit_factor(units: str, pollutant: Pollutant) -> float | None:
    if units in UGM3:
        return 1.0
    if pollutant == "co" and units in MGM3:
        return 1000.0
    return None


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def pick_station(body: Any, now: datetime) -> dict[str, Any] | None:
    """Nearest location that reported recently and has a PM sensor."""
    results = body.get("results") if isinstance(body, dict) else None
    if not isinstance(results, list):
        raise ToolError(TOOL, "unexpected locations shape")
    candidates = []
    for loc in results:
        if not isinstance(loc, dict) or not isinstance(loc.get("id"), int):
            continue
        last = _utc(loc.get("datetimeLast"))
        sensors = _list(loc.get("sensors"))
        names = {_dict(_dict(s).get("parameter")).get("name") for s in sensors}
        if last and now - last <= RECENT and names & {"pm25", "pm10"}:
            candidates.append(loc)
    candidates.sort(key=lambda loc: _distance_m(loc.get("distance")))
    return candidates[0] if candidates else None


def _distance_m(value: Any) -> float:
    return float(value) if isinstance(value, int | float) else float(RADIUS_M)


def pick_sensors(
    location: dict[str, Any], latest_body: Any, now: datetime
) -> dict[Pollutant, tuple[int, float]]:
    """pollutant -> (sensor id, unit factor) for sensors with a recent reading in mass units."""
    recent_ids = set()
    for item in _list(_dict(latest_body).get("results")):
        item = _dict(item)
        when = _utc(item.get("datetime"))
        if when and now - when <= RECENT and isinstance(item.get("sensorsId"), int):
            recent_ids.add(item["sensorsId"])
    chosen: dict[Pollutant, tuple[int, float]] = {}
    for sensor in _list(location.get("sensors")):
        sensor = _dict(sensor)
        parameter = _dict(sensor.get("parameter"))
        pollutant = PARAMETERS.get(str(parameter.get("name")))
        if pollutant is None or pollutant in chosen or sensor.get("id") not in recent_ids:
            continue
        factor = _unit_factor(str(parameter.get("units")), pollutant)
        if factor is not None:
            chosen[pollutant] = (int(sensor["id"]), factor)
    return chosen


# CO labelled µg/m³ but below this is really mg/m³ (known CPCB feed glitch): drop it.
CO_MISLABEL_UGM3 = 20.0


def parse_hours(
    body: Any, factor: float, pollutant: Pollutant | None = None
) -> dict[datetime, float]:
    values: dict[datetime, float] = {}
    for item in _list(_dict(body).get("results")):
        item = _dict(item)
        end = _utc(_dict(item.get("period")).get("datetimeTo"))
        value = item.get("value")
        if end is None or not isinstance(value, int | float) or value < 0:
            continue
        if pollutant == "co" and factor == 1.0 and value < CO_MISLABEL_UGM3:
            continue
        values[end] = float(value) * factor
    return values


async def nearest_station_hours(
    client: httpx.AsyncClient,
    api_key: str,
    lat: float,
    lon: float,
    *,
    now: datetime | None = None,
    retry: RetryPolicy = DEFAULT_RETRY,
) -> StationHours | None:
    """None when no recent station is within 10 km. Raises ToolError on API failure."""
    now = now or datetime.now(UTC)
    headers = {"X-API-Key": api_key}
    locations = await get_json(
        client,
        TOOL,
        f"{BASE}/locations",
        params={"coordinates": f"{lat},{lon}", "radius": RADIUS_M, "limit": 25},
        headers=headers,
        retry=retry,
    )
    location = pick_station(locations, now)
    if location is None:
        return None
    location_id = int(location["id"])
    latest = await get_json(
        client, TOOL, f"{BASE}/locations/{location_id}/latest", headers=headers, retry=retry
    )
    sensors = pick_sensors(location, latest, now)
    if not sensors:
        return None
    since = (now - timedelta(hours=26)).strftime("%Y-%m-%dT%H:%M:%SZ")
    bodies = await asyncio.gather(
        *(
            get_json(
                client,
                TOOL,
                f"{BASE}/sensors/{sensor_id}/hours",
                params={"datetime_from": since, "limit": 48},
                headers=headers,
                retry=retry,
            )
            for sensor_id, _ in sensors.values()
        )
    )
    hourly = {
        pollutant: parse_hours(body, factor, pollutant)
        for (pollutant, (_, factor)), body in zip(sensors.items(), bodies, strict=True)
    }
    provider = _dict(location.get("provider")).get("name")
    return StationHours(
        location_id=location_id,
        name=str(location.get("name") or "Station"),
        distance_km=round(_distance_m(location.get("distance")) / 1000, 1),
        provider=str(provider) if provider else None,
        hourly_ugm3=hourly,
    )


MAP_RADIUS_M = 25_000  # OpenAQ's maximum search radius
# Control and direction-override characters a crafted name could use to reorder nearby text.
_UNSAFE_CHARS = re.compile(r"[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]")


def _clean_name(value: Any) -> str:
    name = _UNSAFE_CHARS.sub("", str(value or "")).strip()
    return name[:80] or "Station"


MAP_STATIONS = 8


@dataclass(frozen=True)
class StationReading:
    location_id: int
    name: str
    lat: float
    lon: float
    distance_km: float
    pm25_ugm3: float
    observed_at: datetime


def _pm25_sensor_ids(location: dict[str, Any]) -> set[int]:
    ids = set()
    for sensor in _list(location.get("sensors")):
        sensor = _dict(sensor)
        parameter = _dict(sensor.get("parameter"))
        units = str(parameter.get("units"))
        if parameter.get("name") == "pm25" and units in UGM3 and isinstance(sensor.get("id"), int):
            ids.add(sensor["id"])
    return ids


def map_candidates(body: Any, now: datetime, limit: int = MAP_STATIONS) -> list[dict[str, Any]]:
    """Nearest locations that reported recently, with a PM2.5 sensor in µg/m³ and coordinates."""
    results = body.get("results") if isinstance(body, dict) else None
    if not isinstance(results, list):
        raise ToolError(TOOL, "unexpected locations shape")
    found = []
    for loc in results:
        if not isinstance(loc, dict) or not isinstance(loc.get("id"), int):
            continue
        last = _utc(loc.get("datetimeLast"))
        coords = _dict(loc.get("coordinates"))
        lat, lon = coords.get("latitude"), coords.get("longitude")
        if not (isinstance(lat, int | float) and isinstance(lon, int | float)):
            continue
        if last and now - last <= RECENT and _pm25_sensor_ids(loc):
            found.append(loc)
    found.sort(key=lambda loc: _distance_m(loc.get("distance")))
    return found[:limit]


def latest_pm25(
    location: dict[str, Any], latest_body: Any, now: datetime
) -> tuple[float, datetime] | None:
    """The newest PM2.5 reading (µg/m³) from the last 3 hours; older ones are not shown."""
    ids = _pm25_sensor_ids(location)
    best: tuple[float, datetime] | None = None
    for item in _list(_dict(latest_body).get("results")):
        item = _dict(item)
        when = _utc(item.get("datetime"))
        value = item.get("value")
        if item.get("sensorsId") not in ids or when is None or now - when > RECENT:
            continue
        if not isinstance(value, int | float) or not 0 <= value <= 2000:
            continue
        if best is None or when > best[1]:
            best = (float(value), when)
    return best


async def stations_near(
    client: httpx.AsyncClient,
    api_key: str,
    lat: float,
    lon: float,
    *,
    now: datetime | None = None,
    retry: RetryPolicy = DEFAULT_RETRY,
) -> list[StationReading]:
    """Up to 8 recent PM2.5 monitors within 25 km. Calls: 1 + one per station."""
    now = now or datetime.now(UTC)
    headers = {"X-API-Key": api_key}
    body = await get_json(
        client,
        TOOL,
        f"{BASE}/locations",
        params={"coordinates": f"{lat},{lon}", "radius": MAP_RADIUS_M, "limit": 100},
        headers=headers,
        retry=retry,
    )
    chosen = map_candidates(body, now)
    latests = await asyncio.gather(
        *(
            get_json(
                client, TOOL, f"{BASE}/locations/{loc['id']}/latest", headers=headers, retry=retry
            )
            for loc in chosen
        ),
        return_exceptions=True,  # one monitor failing must not hide the others
    )
    readings = []
    for loc, latest in zip(chosen, latests, strict=True):
        if isinstance(latest, BaseException):
            if not isinstance(latest, ToolError):
                raise latest
            continue
        value = latest_pm25(loc, latest, now)
        if value is None:
            continue
        coords = _dict(loc.get("coordinates"))
        readings.append(
            StationReading(
                location_id=int(loc["id"]),
                name=_clean_name(loc.get("name")),
                lat=float(coords["latitude"]),
                lon=float(coords["longitude"]),
                distance_km=round(_distance_m(loc.get("distance")) / 1000, 1),
                pm25_ugm3=round(value[0], 1),
                observed_at=value[1],
            )
        )
    return readings
