"""Phase 7b: the air map (5 x 5 block, per-hour summary, wind, nearby monitors)."""

import json
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import respx

from app.compute import area
from app.compute.grid import GridCell, to_cell
from app.db.cache import MemoryCache
from app.services.air import AirService, DataUnavailable
from app.tools import openaq, openmeteo
from tests import air_fixtures as fx
from tests.test_air_service import FAST

CELL = to_cell(28.6139, 77.2090)  # New Delhi
CENTRE = CELL.center


# ---- pure area maths ------------------------------------------------------------------------


def test_block_is_5x5_around_the_centre() -> None:
    cells = area.block(CELL)
    assert len(cells) == 25
    assert cells[0][1:] == (-2, -2) and cells[-1][1:] == (2, 2)
    assert [c for c, row, col in cells if row == col == 0] == [CELL]
    assert area.bounds(GridCell(286, 772)) == (28.6, 77.2, 28.7, 77.3)


def test_block_skips_cells_past_the_edge() -> None:
    assert len(area.block(GridCell(899, 0))) == 15  # no rows north of the last band


@pytest.mark.parametrize(
    ("to", "expected"),
    [((28.85, 77.25), "n"), ((28.85, 77.45), "ne"), ((28.65, 77.05), "w"), ((28.45, 77.05), "sw")],
)
def test_directions(to: tuple[float, float], expected: str) -> None:
    assert area.direction(CENTRE, to) == expected


def test_distance_and_same_point() -> None:
    assert area.distance_km(CENTRE, (28.85, 77.25)) == pytest.approx(22.2, abs=0.2)
    assert area.direction(CENTRE, CENTRE) is None


def test_wind_carries_smoke_the_other_way() -> None:
    assert area.towards(315) == "se"  # from the north-west
    assert area.towards(0) == "s"
    assert area.towards(None) is None


def test_hour_summary() -> None:
    got = area.hour_summary([300, None, 120, 300], ["very_poor", None, "moderate", "very_poor"])
    assert (got.worst, got.cleanest, got.same_category) == (0, 2, False)
    even = area.hour_summary([310, 320], ["very_poor", "very_poor"])
    assert even.same_category
    empty = area.hour_summary([None, None], [None, None])
    assert (empty.worst, empty.cleanest, empty.same_category) == (None, None, False)


# ---- tools ------------------------------------------------------------------------------------


def _air_for(lat: float, lon: float, now: datetime) -> dict[str, Any]:
    """North-east cells are dirtier, south-west cleaner: PM2.5 rises with lat + lon."""
    pm = 120.0 + (lat - CENTRE[0]) * 400 + (lon - CENTRE[1]) * 400
    return fx.air_body(now, values={**fx.WINTER, "pm2_5": max(pm, 5.0)})


def mock_map_air(router: respx.MockRouter, *, fail: bool = False) -> respx.Route:
    now = datetime.now(UTC)

    def handle(request: httpx.Request) -> httpx.Response:
        if fail:
            return httpx.Response(503)
        query = parse_qs(urlparse(str(request.url)).query)
        lats = [float(v) for v in query["latitude"][0].split(",")]
        lons = [float(v) for v in query["longitude"][0].split(",")]
        bodies = [_air_for(lat, lon, now) for lat, lon in zip(lats, lons, strict=True)]
        return httpx.Response(200, json=bodies if len(bodies) > 1 else bodies[0])

    return router.get(url__startswith=openmeteo.AIR_URL).mock(side_effect=handle)


def mock_weather(router: respx.MockRouter) -> None:
    body = fx.weather_body()
    body["hourly"]["wind_direction_10m"] = [315.0] * len(body["hourly"]["time"])
    router.get(url__startswith=openmeteo.WEATHER_URL).respond(json=body)


def stations_body(now: datetime) -> dict[str, Any]:
    def loc(i: int, name: str, km: float, lat: float, lon: float, minutes: int) -> dict[str, Any]:
        return {
            "id": i,
            "name": name,
            "distance": km * 1000,
            "coordinates": {"latitude": lat, "longitude": lon},
            "datetimeLast": {"utc": fx.iso(now - timedelta(minutes=minutes))},
            "sensors": [
                {"id": i * 10, "parameter": {"name": "pm25", "units": "µg/m³"}},
                {"id": i * 10 + 1, "parameter": {"name": "no2", "units": "ppb"}},
            ],
        }

    results = [
        loc(1, "ITO, Delhi - CPCB", 3.1, 28.63, 77.24, 20),
        loc(2, "Far but active", 22.0, 28.8, 77.3, 30),
        loc(3, "Dead since 2019", 1.0, 28.65, 77.25, 60 * 24 * 365),
        {"id": 4, "name": "No coordinates", "distance": 500, "sensors": []},
    ]
    return {"results": results}


def mock_stations(router: respx.MockRouter, *, fail: bool = False) -> respx.Route:
    now = datetime.now(UTC)
    locations = router.get(url__startswith=f"{openaq.BASE}/locations?")
    if fail:
        return locations.respond(500)
    locations.respond(json=stations_body(now))
    old = now - timedelta(hours=2, minutes=30)  # shown, but marked out of date
    router.get(f"{openaq.BASE}/locations/1/latest").respond(
        json={"results": [{"sensorsId": 10, "datetime": {"utc": fx.iso(now)}, "value": 212.4}]}
    )
    router.get(f"{openaq.BASE}/locations/2/latest").respond(
        json={"results": [{"sensorsId": 20, "datetime": {"utc": fx.iso(old)}, "value": 150.0}]}
    )
    return locations


async def test_fetch_air_many_sends_one_request(block_network: respx.MockRouter) -> None:
    route = mock_map_air(block_network)
    async with httpx.AsyncClient() as client:
        points = await openmeteo.fetch_air_many(
            client, [(28.65, 77.25), (28.75, 77.25)], retry=FAST
        )
    assert len(points) == 2 and route.call_count == 1
    assert points[0].air.values_ugm3["pm2_5"][0] != points[1].air.values_ugm3["pm2_5"][0]


async def test_fetch_air_many_rejects_a_short_answer(block_network: respx.MockRouter) -> None:
    block_network.get(url__startswith=openmeteo.AIR_URL).respond(json=[fx.air_body()])
    async with httpx.AsyncClient() as client:
        with pytest.raises(openmeteo.ToolError):
            await openmeteo.fetch_air_many(client, [(1.0, 1.0), (2.0, 2.0)], retry=FAST)


def test_weather_without_wind_direction_still_parses() -> None:
    data = openmeteo.parse(fx.air_body(), fx.weather_body())
    assert data.weather[0].wind_from_deg is None


# ---- the service -------------------------------------------------------------------------------


@pytest.fixture
def cache() -> MemoryCache:
    return MemoryCache()


def service(cache: MemoryCache, key: str | None = "openaq-key") -> AirService:
    return AirService(client=httpx.AsyncClient(), cache=cache, openaq_key=key, retry=FAST)


async def test_area_map(block_network: respx.MockRouter, cache: MemoryCache) -> None:
    air = mock_map_air(block_network)
    mock_weather(block_network)
    locations = mock_stations(block_network)
    got = await service(cache).area_map(CELL)

    assert len(got.cells) == 25 and got.cells[got.center_index].grid_cell == CELL.id
    assert 60 <= len(got.times) <= 72 and len(got.summaries) == len(got.wind) == len(got.times)
    first = got.summaries[0]
    assert first.worst is not None and first.cleanest is not None
    assert got.cells[first.worst].direction == "ne" and got.cells[first.cleanest].direction == "sw"
    assert all(len(c.aqi) == len(got.times) for c in got.cells)
    assert got.wind[0].from_deg == 315.0 and got.wind[0].towards == "se"
    assert [s.name for s in got.stations] == ["ITO, Delhi - CPCB", "Far but active"]
    assert got.stations[0].pm25_ugm3 == 212.4 and not got.stations[0].is_stale
    assert got.stations[1].is_stale  # 2.5 hours old
    assert got.stations_available and not got.is_stale

    # Cached: no new upstream calls within the hour (stations within 30 min). The first visit
    # made two air calls: the 25-cell block and the centre's own forecast (for the wind).
    calls = air.call_count
    await service(cache).area_map(CELL)
    assert air.call_count == calls == 2 and locations.call_count == 1


async def test_stations_down_or_unconfigured(
    block_network: respx.MockRouter, cache: MemoryCache
) -> None:
    mock_map_air(block_network)
    mock_weather(block_network)
    mock_stations(block_network, fail=True)
    got = await service(cache).area_map(CELL)
    assert got.stations == [] and not got.stations_available and len(got.cells) == 25
    plain = await service(MemoryCache(), key=None).area_map(CELL)
    assert plain.stations == [] and not plain.stations_available


async def test_map_down_without_cache_is_unavailable(
    block_network: respx.MockRouter, cache: MemoryCache
) -> None:
    mock_map_air(block_network, fail=True)
    mock_weather(block_network)
    with pytest.raises(DataUnavailable):
        await service(cache, key=None).area_map(CELL)


async def test_map_down_serves_the_last_map_marked_stale(
    block_network: respx.MockRouter, cache: MemoryCache
) -> None:
    mock_map_air(block_network)
    mock_weather(block_network)
    await service(cache, key=None).area_map(CELL)
    for entry in cache._items.values():  # everything expired 3 hours ago
        entry.expires_at = datetime.now(UTC) - timedelta(hours=3)
    key = next(k for k in cache._items if k.startswith("map:"))
    stored = cache._items[key].value
    stored["fetched_at"] = (datetime.now(UTC) - timedelta(hours=3)).isoformat()
    block_network.routes.clear()
    mock_map_air(block_network, fail=True)
    mock_weather(block_network)
    got = await service(cache, key=None).area_map(CELL)
    assert got.is_stale and len(got.cells) == 25


# ---- the endpoint --------------------------------------------------------------------------------


async def test_map_endpoint(app: Any, block_network: respx.MockRouter) -> None:
    mock_map_air(block_network)
    mock_weather(block_network)
    async with httpx.AsyncClient() as http:
        app.state.air_service = AirService(
            client=http, cache=MemoryCache(), openaq_key=None, retry=FAST
        )
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            r = await client.get("/aqi/map", params={"lat": 28.6139, "lon": 77.2090})
            assert r.status_code == 200, r.text
            body = r.json()
            assert body["center_cell"] == CELL.id and body["source"] == "open_meteo"
            assert body["station_source"] == "openaq" and len(body["cells"]) == 25
            # The exact coordinates never come back, only cell centres.
            assert "28.6139" not in json.dumps(body)
            bad = await client.get("/aqi/map", params={"lat": 95, "lon": 0})
            assert bad.status_code == 422


# ---- review fixes ------------------------------------------------------------------------------


def test_ties_prefer_your_area_and_close_values_count_as_the_same() -> None:
    got = area.hour_summary([300, 300, 300], ["very_poor"] * 3, centre=1)
    assert (got.worst, got.cleanest, got.same_category) == (1, 1, True)
    close = area.hour_summary([290, 302], ["poor", "very_poor"], centre=0)
    assert close.same_category  # 12 points apart: within the model's noise
    apart = area.hour_summary([250, 330], ["poor", "very_poor"], centre=0)
    assert not apart.same_category and (apart.worst, apart.cleanest) == (1, 0)


def test_calm_wind() -> None:
    assert area.is_calm(2.0) and not area.is_calm(3.0) and not area.is_calm(None)


def test_rate_limiter_checks_every_window_before_spending() -> None:
    from app.ratelimit import RateLimiter, allow_all

    small, big = RateLimiter(2, 60), RateLimiter(100, 60)
    assert allow_all([small, big], "x", 2)
    assert not allow_all([small, big], "x", 1)
    assert big.fits("x", 98) and not big.fits("x", 99)  # the refused call spent nothing


def test_station_names_lose_control_characters() -> None:
    assert openaq._clean_name("Anand‮ Vihar\n") == "Anand Vihar"
    assert openaq._clean_name(None) == "Station"
    assert len(openaq._clean_name("x" * 200)) == 80


async def test_old_pm25_and_a_failing_monitor_are_skipped(
    block_network: respx.MockRouter, cache: MemoryCache
) -> None:
    mock_map_air(block_network)
    mock_weather(block_network)
    now = datetime.now(UTC)
    block_network.get(url__startswith=f"{openaq.BASE}/locations?").respond(json=stations_body(now))
    block_network.get(f"{openaq.BASE}/locations/1/latest").respond(503)
    block_network.get(f"{openaq.BASE}/locations/2/latest").respond(
        json={
            "results": [
                {
                    "sensorsId": 20,
                    "datetime": {"utc": fx.iso(now - timedelta(hours=5))},
                    "value": 150.0,
                }
            ]
        }
    )
    got = await service(cache).area_map(CELL)
    # Monitor 1 failed and monitor 2's reading is 5 hours old: none shown, but the lookup worked.
    assert got.stations == [] and got.stations_available


async def test_map_without_wind_still_works_and_calm_wind_has_no_direction(
    block_network: respx.MockRouter, cache: MemoryCache
) -> None:
    mock_map_air(block_network)
    block_network.get(url__startswith=openmeteo.WEATHER_URL).respond(503)
    got = await service(cache, key=None).area_map(CELL)
    assert len(got.cells) == 25 and got.wind[0].speed_kmh is None and not got.wind[0].calm

    calm_cache = MemoryCache()
    block_network.routes.clear()
    mock_map_air(block_network)
    body = fx.weather_body()
    body["hourly"]["wind_speed_10m"] = [1.5] * len(body["hourly"]["time"])
    body["hourly"]["wind_direction_10m"] = [90.0] * len(body["hourly"]["time"])
    block_network.get(url__startswith=openmeteo.WEATHER_URL).respond(json=body)
    calm = await service(calm_cache, key=None).area_map(CELL)
    assert calm.wind[0].calm and calm.wind[0].towards is None


async def test_build_cap_serves_old_maps_and_refuses_new_ones(
    block_network: respx.MockRouter, cache: MemoryCache
) -> None:
    from app.ratelimit import RateLimiter

    air = mock_map_air(block_network)
    mock_weather(block_network)
    svc = service(cache, key=None)
    await svc.area_map(CELL)
    for entry in cache._items.values():
        entry.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    calls = air.call_count
    svc.map_minute = RateLimiter(0, 60)
    old = await svc.area_map(CELL)  # cap reached: the expired map, no new upstream call
    assert len(old.cells) == 25 and air.call_count == calls
    with pytest.raises(DataUnavailable):
        await svc.area_map(to_cell(19.07, 72.88))  # a new place while capped: refused


async def test_map_openaq_share_protects_the_main_budget(
    block_network: respx.MockRouter, cache: MemoryCache
) -> None:
    from app.ratelimit import RateLimiter

    mock_map_air(block_network)
    mock_weather(block_network)
    locations = mock_stations(block_network)
    svc = service(cache)
    svc.map_openaq_minute = RateLimiter(0, 60)
    got = await svc.area_map(CELL)
    assert got.stations == [] and not got.stations_available and locations.call_count == 0
    assert svc.openaq_minute.fits("all", 48)  # nothing taken from "Air now"'s budget


async def test_hours_that_passed_are_dropped(
    block_network: respx.MockRouter, cache: MemoryCache
) -> None:
    from app.services.air import _from_this_hour

    mock_map_air(block_network)
    mock_weather(block_network)
    got = await service(cache, key=None).area_map(CELL)
    later = _from_this_hour(got, got.times[0] + timedelta(hours=3, minutes=10))
    assert later.times[0] == got.times[3]
    assert len(later.summaries) == len(later.wind) == len(later.times)
    assert all(len(c.aqi) == len(later.times) for c in later.cells)


async def test_map_endpoint_covers_india_and_has_its_own_limit(
    app: Any, block_network: respx.MockRouter
) -> None:
    from app.ratelimit import RateLimiter

    mock_map_air(block_network)
    mock_weather(block_network)
    async with httpx.AsyncClient() as http:
        app.state.air_service = AirService(
            client=http, cache=MemoryCache(), openaq_key=None, retry=FAST
        )
        app.state.limiters["aqi_map"] = RateLimiter(limit=2, window_s=60)  # London counts too
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            london = await client.get("/aqi/map", params={"lat": 51.5, "lon": -0.12})
            assert london.status_code == 422
            assert london.json()["error"]["code"] == "outside_coverage"
            ok = await client.get("/aqi/map", params={"lat": 28.61, "lon": 77.21})
            assert ok.status_code == 200
            again = await client.get("/aqi/map", params={"lat": 28.61, "lon": 77.21})
            assert again.status_code == 429
