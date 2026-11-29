"""Air-quality service: cache → live sources → compute → cache, with fallbacks.

Order for "now": OpenAQ ground station within 10 km (if it meets CPCB's data minimums)
→ Open-Meteo model → last cached reading marked stale. Forecast: Open-Meteo → stale cache.
Only grid-cell centres are ever sent to external APIs, never the user's exact location.
"""

import asyncio
import hashlib
import logging
import weakref
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Literal

import httpx

from app.compute import advice, area
from app.compute.aqi import aqi_at, hourly_estimate_at
from app.compute.grid import GridCell
from app.db.cache import Cache
from app.errors import AppError
from app.models.air import (
    POLLUTANTS,
    AirMap,
    AqiReading,
    Forecast,
    HourlyAqi,
    HourlySeries,
    HourlyWeather,
    MapCell,
    MapStation,
    MapWind,
    NearbyPlace,
    Place,
    WeatherNow,
)
from app.ratelimit import RateLimiter, allow_all
from app.tools import geocode, openaq, openmeteo, reverse_geocode
from app.tools.base import DEFAULT_RETRY, RetryPolicy, ToolError

logger = logging.getLogger(__name__)

STALE_AFTER = timedelta(hours=2)
STATION_MAX_AGE = timedelta(hours=3)  # older PM data -> use the model instead
# Shared free OpenAQ quota (~60 calls/min, ~2000/h) for ALL users: one lookup costs up to 8 calls.
OPENAQ_CALLS_PER_LOOKUP = 8
OPENAQ_BUDGET_PER_MIN = 48
OPENAQ_BUDGET_PER_HOUR = 1600
CURRENT_TTL = timedelta(minutes=30)
FORECAST_TTL = timedelta(minutes=60)
GEO_TTL = timedelta(hours=24)
REVERSE_TTL = timedelta(days=30)  # town names for a cell rarely change
REVERSE_MISS_TTL = timedelta(hours=6)  # retry unnamed cells later
FORECAST_HOURS = 72
CACHE_VERSION = "v1"
MAP_TTL = timedelta(minutes=60)
MAP_STATIONS_TTL = timedelta(minutes=30)
MAP_HOURS = 72
OPENAQ_CALLS_PER_MAP = 1 + openaq.MAP_STATIONS
# Open-Meteo counts every point of a multi-point request: one new map = 25 calls (+2 for the
# centre). App-wide caps on NEW map builds keep the shared free quota (~600/min, 5,000/h,
# 10,000/day) for "Air now", plans and chat; cached maps are always served.
MAP_BUILDS_PER_MIN = 8
MAP_BUILDS_PER_HOUR = 120
# The map's share of the OpenAQ budget, so map lookups can never starve "Air now".
MAP_OPENAQ_PER_MIN = 18
MAP_OPENAQ_PER_HOUR = 450
# The map covers India (the app's area; it also bounds what a scraper can sweep).
INDIA_LAT = (6.0, 37.5)
INDIA_LON = (68.0, 97.5)


class DataUnavailable(AppError):
    status_code = 503
    code = "air_data_unavailable"


@dataclass
class AirService:
    client: httpx.AsyncClient
    cache: Cache
    openaq_key: str | None
    retry: RetryPolicy = DEFAULT_RETRY
    openaq_minute: RateLimiter = field(
        default_factory=lambda: RateLimiter(OPENAQ_BUDGET_PER_MIN, 60)
    )
    openaq_hour: RateLimiter = field(
        default_factory=lambda: RateLimiter(OPENAQ_BUDGET_PER_HOUR, 3600)
    )
    map_minute: RateLimiter = field(default_factory=lambda: RateLimiter(MAP_BUILDS_PER_MIN, 60))
    map_hour: RateLimiter = field(default_factory=lambda: RateLimiter(MAP_BUILDS_PER_HOUR, 3600))
    map_openaq_minute: RateLimiter = field(
        default_factory=lambda: RateLimiter(MAP_OPENAQ_PER_MIN, 60)
    )
    map_openaq_hour: RateLimiter = field(
        default_factory=lambda: RateLimiter(MAP_OPENAQ_PER_HOUR, 3600)
    )
    # Nominatim usage policy: at most 1 request per second for the whole app.
    nominatim_rate: RateLimiter = field(default_factory=lambda: RateLimiter(1, 1))
    # One fetch per key at a time: concurrent misses for the same cell wait and reuse it.
    _locks: weakref.WeakValueDictionary[str, asyncio.Lock] = field(
        default_factory=weakref.WeakValueDictionary
    )

    def _lock(self, key: str) -> asyncio.Lock:
        lock = self._locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[key] = lock
        return lock

    def _openaq_budget_allows(self) -> bool:
        cost = OPENAQ_CALLS_PER_LOOKUP
        return self.openaq_minute.allow("all", cost) and self.openaq_hour.allow("all", cost)

    # ---------- Open-Meteo (shared by forecast and the "now" fallback) ----------

    async def _open_meteo(self, cell: GridCell) -> tuple[openmeteo.OpenMeteoData, datetime, bool]:
        """(data, fetched_at, served_from_expired_cache)."""
        key = f"om:{CACHE_VERSION}:{cell.id}"
        async with self._lock(key):
            return await self._open_meteo_locked(cell, key)

    async def _open_meteo_locked(
        self, cell: GridCell, key: str
    ) -> tuple[openmeteo.OpenMeteoData, datetime, bool]:
        now = datetime.now(UTC)
        entry = await self.cache.get(key)
        if entry is not None and entry.is_fresh(now):
            return openmeteo.OpenMeteoData.model_validate(entry.value), entry.updated_at, False
        try:
            lat, lon = cell.center
            data = await openmeteo.fetch(self.client, lat, lon, retry=self.retry)
        except ToolError:
            if entry is not None:
                return openmeteo.OpenMeteoData.model_validate(entry.value), entry.updated_at, True
            raise DataUnavailable("Air-quality data is unavailable right now.") from None
        await self.cache.set(key, data.model_dump(mode="json"), FORECAST_TTL)
        return data, now, False

    # ---------- Forecast ----------

    async def forecast(
        self, cell: GridCell, *, hours: int = FORECAST_HOURS, days: int = 3
    ) -> Forecast:
        """The public forecast is 72 h / 3 days; plans ask for more for their 5-day outlook."""
        data, fetched_at, from_expired = await self._open_meteo(cell)
        now = datetime.now(UTC)
        ahead = _hourly_aqi(data.air, now)[:hours]
        start = ahead[0].time if ahead else now
        weather = [w for w in data.weather if w.time >= start][:hours]
        return Forecast(
            grid_cell=cell.id,
            timezone=data.timezone,
            utc_offset_seconds=data.utc_offset_seconds,
            fetched_at=fetched_at,
            is_stale=from_expired and now - fetched_at > STALE_AFTER,
            hours=ahead,
            weather=weather,
            days=advice.day_outlooks(ahead, data.utc_offset_seconds, days=days),
        )

    # ---------- Air map ----------

    async def area_map(self, cell: GridCell) -> AirMap:
        """The 5 x 5 block around the cell: hourly AQI estimate per cell (CPCB method, same as
        the forecast), the hour's worst / cleanest cell, the centre's wind, nearby monitors."""
        key = f"map:{CACHE_VERSION}:{cell.id}"
        async with self._lock(key):
            now = datetime.now(UTC)
            entry = await self.cache.get(key)
            if entry is not None and entry.is_fresh(now):
                base = AirMap.model_validate(entry.value)
            elif not allow_all([self.map_minute, self.map_hour], "all"):
                # Busy: an older map beats spending the shared quota.
                if entry is None:
                    raise DataUnavailable("The air map is busy. Please try again in a minute.")
                base = AirMap.model_validate(entry.value)
            else:
                try:
                    base = await self._build_map(cell, now)
                except (ToolError, DataUnavailable):
                    if entry is None:
                        raise DataUnavailable(
                            "Air-quality data is unavailable right now."
                        ) from None
                    base = AirMap.model_validate(entry.value)
                else:
                    await self.cache.set(key, base.model_dump(mode="json"), MAP_TTL)
        base = _from_this_hour(base, now)
        if not base.times:
            raise DataUnavailable("Air-quality data is unavailable right now.")
        stations, available = await self._map_stations(cell, now)
        return base.model_copy(
            update={
                "stations": stations,
                "stations_available": available,
                "is_stale": now - base.fetched_at > STALE_AFTER,
            }
        )

    async def _build_map(self, cell: GridCell, now: datetime) -> AirMap:
        cells = area.block(cell)
        points = await openmeteo.fetch_air_many(
            self.client, [c.center for c, _, _ in cells], retry=self.retry
        )
        centre_index = next(i for i, (_, row, col) in enumerate(cells) if row == col == 0)
        series = [_hourly_aqi(point.air, now) for point in points]
        times = [h.time for h in series[centre_index]][:MAP_HOURS]
        if not times:
            raise DataUnavailable("Air-quality data is unavailable right now.")
        centre = cell.center
        map_cells = []
        for (c, row, col), hours in zip(cells, series, strict=True):
            by_time = {h.time: h for h in hours}
            aqi = [by_time[t].aqi if t in by_time else None for t in times]
            categories = [by_time[t].category if t in by_time else None for t in times]
            map_cells.append(
                MapCell(
                    grid_cell=c.id,
                    lat=c.center[0],
                    lon=c.center[1],
                    bounds=area.bounds(c),
                    row=row,
                    col=col,
                    direction=area.direction(centre, c.center),
                    distance_km=area.distance_km(centre, c.center),
                    aqi=aqi,
                    category=categories,
                )
            )
        summaries = [
            area.hour_summary(
                [mc.aqi[i] for mc in map_cells],
                [mc.category[i] for mc in map_cells],
                centre=centre_index,
            )
            for i in range(len(times))
        ]
        # Wind is a bonus: without it the map still shows the air.
        try:
            data, _, _ = await self._open_meteo(cell)
            weather = {w.time: w for w in data.weather}
        except (ToolError, DataUnavailable):
            weather = {}
        wind = []
        for t in times:
            w = weather.get(t)
            speed = w.wind_kmh if w else None
            calm = area.is_calm(speed)
            wind.append(
                MapWind(
                    time=t,
                    speed_kmh=speed,
                    from_deg=w.wind_from_deg if w else None,
                    towards=None if calm else area.towards(w.wind_from_deg if w else None),
                    calm=calm,
                )
            )
        return AirMap(
            center_cell=cell.id,
            center_index=centre_index,
            timezone=points[centre_index].timezone,
            utc_offset_seconds=points[centre_index].utc_offset_seconds,
            times=times,
            cells=map_cells,
            summaries=summaries,
            wind=wind,
            stations=[],
            stations_available=False,
            fetched_at=now,
            is_stale=False,
        )

    async def _map_stations(self, cell: GridCell, now: datetime) -> tuple[list[MapStation], bool]:
        """Nearby monitors (cached 30 min). ([], False) when OpenAQ can't be used right now."""
        if not self.openaq_key:
            return [], False
        key = f"stations:{CACHE_VERSION}:{cell.id}"
        async with self._lock(key):  # one lookup per area at a time
            return await self._map_stations_locked(cell, now, key, self.openaq_key)

    async def _map_stations_locked(
        self, cell: GridCell, now: datetime, key: str, api_key: str
    ) -> tuple[list[MapStation], bool]:
        entry = await self.cache.get(key)
        raw: list[dict[str, object]] | None = None
        if entry is not None and entry.is_fresh(now):
            raw = list(entry.value)
        elif allow_all(
            [self.map_openaq_minute, self.map_openaq_hour, self.openaq_minute, self.openaq_hour],
            "all",
            OPENAQ_CALLS_PER_MAP,
        ):
            lat, lon = cell.center
            try:
                readings = await openaq.stations_near(
                    self.client, api_key, lat, lon, now=now, retry=self.retry
                )
            except ToolError:
                readings = None
            if readings is not None:
                raw = [
                    {
                        "id": r.location_id,
                        "name": r.name,
                        "lat": r.lat,
                        "lon": r.lon,
                        "pm25_ugm3": r.pm25_ugm3,
                        "observed_at": r.observed_at.isoformat(),
                    }
                    for r in readings
                ]
                await self.cache.set(key, raw, MAP_STATIONS_TTL)
        if raw is None:
            if entry is None:
                return [], False
            raw = list(entry.value)  # older stations beat none; staleness is shown
        centre = cell.center
        stations = []
        for item in raw:
            point = (float(item["lat"]), float(item["lon"]))  # type: ignore[arg-type]
            observed = datetime.fromisoformat(str(item["observed_at"]))
            stations.append(
                MapStation(
                    id=int(item["id"]),  # type: ignore[call-overload]
                    name=str(item["name"]),
                    lat=point[0],
                    lon=point[1],
                    distance_km=area.distance_km(centre, point),
                    direction=area.direction(centre, point),
                    pm25_ugm3=float(item["pm25_ugm3"]),  # type: ignore[arg-type]
                    observed_at=observed,
                    is_stale=now - observed > STALE_AFTER,
                )
            )
        stations.sort(key=lambda st: st.distance_km)
        return stations, True

    # ---------- Now ----------

    async def current(self, cell: GridCell) -> AqiReading:
        key = f"now:{CACHE_VERSION}:{cell.id}"
        async with self._lock(key):
            return await self._current_locked(cell, key)

    async def _current_locked(self, cell: GridCell, key: str) -> AqiReading:
        now = datetime.now(UTC)
        entry = await self.cache.get(key)
        if entry is not None and entry.is_fresh(now):
            return _restale(AqiReading.model_validate(entry.value), now)

        reading = await self._station_reading(cell, now)
        if reading is None:
            try:
                reading = await self._model_reading(cell, now)
            except DataUnavailable:
                if entry is not None:
                    return _restale(AqiReading.model_validate(entry.value), now)
                raise
        await self.cache.set(key, reading.model_dump(mode="json"), CURRENT_TTL)
        return reading

    async def _station_reading(self, cell: GridCell, now: datetime) -> AqiReading | None:
        if not self.openaq_key or not self._openaq_budget_allows():
            return None
        lat, lon = cell.center
        try:
            station = await openaq.nearest_station_hours(
                self.client, self.openaq_key, lat, lon, now=now, retry=self.retry
            )
        except ToolError:
            return None
        latest = station.pm_latest if station is not None else None
        if station is None or latest is None or now - latest > STATION_MAX_AGE:
            return None
        times = [latest - timedelta(hours=23 - i) for i in range(24)]
        series = HourlySeries(
            times=times,
            values_ugm3={
                p: [station.hourly_ugm3.get(p, {}).get(t) for t in times] for p in POLLUTANTS
            },
        )
        result = aqi_at(series, 23)
        if result is None:
            return None  # not enough hours for CPCB's rules -> use the model instead
        weather = await self._weather_now(cell, now)
        return AqiReading(
            **result.model_dump(),
            source="openaq",
            station_name=station.name,
            station_distance_km=station.distance_km,
            observed_at=latest,
            is_stale=now - latest > STALE_AFTER,
            grid_cell=cell.id,
            weather=weather,
            why_today=advice.why_today(weather, result.category),
        )

    async def _model_reading(self, cell: GridCell, now: datetime) -> AqiReading:
        data, fetched_at, from_expired = await self._open_meteo(cell)
        index = _index_at_or_before(data.air.times, now)
        result = aqi_at(data.air, index) if index is not None else None
        if result is None or index is None:
            raise DataUnavailable("Air-quality data is unavailable right now.")
        observed_at = data.air.times[index]
        weather = _weather_at(data.weather, observed_at)
        return AqiReading(
            **result.model_dump(),
            source="open_meteo",
            observed_at=observed_at,
            is_stale=now - observed_at > STALE_AFTER
            or (from_expired and now - fetched_at > STALE_AFTER),
            grid_cell=cell.id,
            weather=weather,
            why_today=advice.why_today(weather, result.category),
        )

    async def _weather_now(self, cell: GridCell, now: datetime) -> WeatherNow | None:
        try:
            data, _, _ = await self._open_meteo(cell)
        except DataUnavailable:
            return None
        return _weather_at(data.weather, now)

    # ---------- Geocoding ----------

    async def search_places(self, query: str, language: Literal["en", "hi"]) -> list[Place]:
        normalised = " ".join(query.split()).lower()
        # Hashed: search text (possibly an address) is never stored in readable form.
        digest = hashlib.sha256(normalised.encode("utf-8")).hexdigest()
        key = f"geo:{CACHE_VERSION}:{language}:{digest}"
        entry = await self.cache.get(key)
        if entry is not None and entry.is_fresh(datetime.now(UTC)):
            return [Place.model_validate(p) for p in entry.value]
        try:
            places = await geocode.search(self.client, normalised, language, retry=self.retry)
        except ToolError:
            if entry is not None:
                return [Place.model_validate(p) for p in entry.value]
            raise DataUnavailable("Place search is unavailable right now.") from None
        await self.cache.set(key, [p.model_dump(mode="json") for p in places], GEO_TTL)
        return places

    async def nearby_place(
        self, cell: GridCell, language: Literal["en", "hi"]
    ) -> NearbyPlace | None:
        """Town/district name for a cell, or None (unknown, busy or down: UI says "Near you")."""
        key = f"rgeo:{CACHE_VERSION}:{language}:{cell.id}"
        async with self._lock(key):
            entry = await self.cache.get(key)
            if entry is not None and entry.is_fresh(datetime.now(UTC)):
                return NearbyPlace.model_validate(entry.value) if entry.value else None
            stale = NearbyPlace.model_validate(entry.value) if entry and entry.value else None
            if not self.nominatim_rate.allow("all"):
                return stale
            lat, lon = cell.center
            # One attempt only: never retry-hammer a volunteer-run service.
            once = RetryPolicy(attempts=1, sleep=self.retry.sleep)
            try:
                place = await reverse_geocode.reverse(self.client, lat, lon, language, retry=once)
            except ToolError:
                return stale
            ttl = REVERSE_TTL if place else REVERSE_MISS_TTL
            await self.cache.set(key, place.model_dump(mode="json") if place else None, ttl)
            return place


def _index_at_or_before(times: list[datetime], moment: datetime) -> int | None:
    index = None
    for i, t in enumerate(times):
        if t <= moment:
            index = i
        else:
            break
    return index


def _hourly_aqi(series: HourlySeries, now: datetime) -> list[HourlyAqi]:
    """Hourly estimate (that hour's air on the CPCB scale) from the current hour onwards."""
    start = _index_at_or_before(series.times, now) or 0
    hours: list[HourlyAqi] = []
    for i in range(start, len(series.times)):
        result = hourly_estimate_at(series, i)
        pm25 = series.values_ugm3.get("pm2_5", [])
        pm25_value = pm25[i] if i < len(pm25) else None
        hours.append(
            HourlyAqi(
                time=series.times[i],
                aqi=result.aqi if result else None,
                category=result.category if result else None,
                dominant_pollutant=result.dominant_pollutant if result else None,
                pm25_ugm3=(
                    round(pm25_value, 1)
                    if pm25_value is not None and 0 <= pm25_value <= 2000
                    else None
                ),
            )
        )
    return hours


def _weather_at(weather: list[HourlyWeather], moment: datetime) -> WeatherNow | None:
    index = _index_at_or_before([w.time for w in weather], moment)
    if index is None:
        return None
    w = weather[index]
    return WeatherNow(
        temperature_c=w.temperature_c, wind_kmh=w.wind_kmh, boundary_layer_m=w.boundary_layer_m
    )


def _restale(reading: AqiReading, now: datetime) -> AqiReading:
    """Recompute the stale flag for a cached reading (time has moved on)."""
    return reading.model_copy(update={"is_stale": now - reading.observed_at > STALE_AFTER})


def in_india(lat: float, lon: float) -> bool:
    return INDIA_LAT[0] <= lat <= INDIA_LAT[1] and INDIA_LON[0] <= lon <= INDIA_LON[1]


def _from_this_hour(base: AirMap, now: datetime) -> AirMap:
    """Drop hours that have already passed (a cached map can be up to an hour old, or older when
    served as a fallback), so the slider's first step is really "now"."""
    start = 0
    while start < len(base.times) and base.times[start] + timedelta(hours=1) <= now:
        start += 1
    if start == 0:
        return base
    return base.model_copy(
        update={
            "times": base.times[start:],
            "summaries": base.summaries[start:],
            "wind": base.wind[start:],
            "cells": [
                c.model_copy(update={"aqi": c.aqi[start:], "category": c.category[start:]})
                for c in base.cells
            ],
        }
    )
