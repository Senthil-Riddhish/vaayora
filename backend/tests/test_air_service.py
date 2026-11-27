"""AirService: cache → station → model → stale fallbacks, and the public endpoints."""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx
from fastapi import FastAPI

from app.compute.grid import to_cell
from app.db.cache import CacheEntry, MemoryCache
from app.ratelimit import RateLimiter
from app.services.air import AirService, DataUnavailable
from app.tools import geocode, openaq, openmeteo
from app.tools.base import RetryPolicy
from tests import air_fixtures as fx


async def _no_sleep(_: float) -> None:
    return None


FAST = RetryPolicy(attempts=2, base_delay_s=0.0, sleep=_no_sleep)
DELHI = to_cell(28.6139, 77.2090)


def mock_open_meteo(router: respx.MockRouter, ok: bool = True) -> respx.Route:
    air = router.get(url__startswith=openmeteo.AIR_URL)
    weather = router.get(url__startswith=openmeteo.WEATHER_URL)
    if ok:
        air.respond(json=fx.air_body())
        weather.respond(json=fx.weather_body())
    else:
        air.respond(503)
        weather.respond(503)
    return air


def mock_station(
    router: respx.MockRouter, hours: int = 24, fail: bool = False, pm_lag_h: int = 0
) -> None:
    now = datetime.now(UTC)
    locations = router.get(url__startswith=f"{openaq.BASE}/locations?")
    if fail:
        locations.respond(500)
        return
    locations.respond(json=fx.openaq_locations(now))
    router.get(f"{openaq.BASE}/locations/235/latest").respond(json=fx.openaq_latest(now))
    end = now - timedelta(minutes=40)
    pm_end = end - timedelta(hours=pm_lag_h)  # PM sensors lag the others by whole hours
    for sid, value in ((9610, 90.0), (9609, 298.0), (9608, 20.0), (9605, 1.2)):
        last = pm_end if sid in (9610, 9609) else end
        router.get(url__startswith=f"{openaq.BASE}/sensors/{sid}/hours").respond(
            json=fx.openaq_hours(last, value, count=hours)
        )


@pytest.fixture
def cache() -> MemoryCache:
    return MemoryCache()


@pytest.fixture
def service(cache: MemoryCache) -> AirService:
    return AirService(client=httpx.AsyncClient(), cache=cache, openaq_key=None, retry=FAST)


def expire(cache: MemoryCache, hours_old: float) -> None:
    for key, entry in list(cache._items.items()):
        updated = datetime.now(UTC) - timedelta(hours=hours_old)
        cache._items[key] = CacheEntry(entry.value, updated + timedelta(minutes=1), updated)


# ---------- forecast ----------


async def test_forecast_72_hours_with_outlook_and_cache(
    block_network: respx.MockRouter, service: AirService
) -> None:
    air = mock_open_meteo(block_network)
    forecast = await service.forecast(DELHI)
    assert forecast.method == "hourly_estimate"
    assert len(forecast.hours) == 72
    assert len(forecast.weather) == 72
    assert forecast.hours[0].aqi == 351
    assert forecast.hours[0].category == "very_poor"
    assert forecast.hours[0].time <= datetime.now(UTC) < forecast.hours[1].time
    assert 2 <= len(forecast.days) <= 3
    assert forecast.timezone == "Asia/Kolkata"
    assert forecast.grid_cell == "286_772"
    assert not forecast.is_stale
    await service.forecast(DELHI)
    assert air.call_count == 1  # second call served from cache
    assert dict(air.calls.last.request.url.params)["latitude"] == "28.65"  # cell centre only


async def test_forecast_unavailable_without_cache(
    block_network: respx.MockRouter, service: AirService
) -> None:
    mock_open_meteo(block_network, ok=False)
    with pytest.raises(DataUnavailable):
        await service.forecast(DELHI)


async def test_forecast_serves_expired_cache_as_stale(
    block_network: respx.MockRouter, service: AirService, cache: MemoryCache
) -> None:
    mock_open_meteo(block_network)
    await service.forecast(DELHI)
    expire(cache, hours_old=3)
    block_network.routes.clear()
    mock_open_meteo(block_network, ok=False)
    forecast = await service.forecast(DELHI)
    assert forecast.is_stale


# ---------- current ----------


async def test_current_from_model_without_openaq_key(
    block_network: respx.MockRouter, service: AirService
) -> None:
    mock_open_meteo(block_network)
    reading = await service.current(DELHI)
    assert reading.source == "open_meteo"
    assert reading.aqi == 351  # official 24-h average
    assert reading.dominant_pollutant == "pm2_5"
    assert reading.station_name is None
    assert not reading.is_stale
    assert reading.weather is not None
    assert reading.why_today == ["poor_ventilation"]


async def test_current_prefers_active_station(
    block_network: respx.MockRouter, service: AirService
) -> None:
    service.openaq_key = "k"
    mock_station(block_network)
    mock_open_meteo(block_network)
    reading = await service.current(DELHI)
    assert reading.source == "openaq"
    assert reading.station_name is not None
    assert reading.station_name.startswith("Anand Vihar")
    assert reading.station_distance_km == 6.5
    assert reading.aqi == 248  # PM10 298 -> 248 beats PM2.5 90 -> 200
    assert reading.dominant_pollutant == "pm10"
    assert reading.category == "poor"
    assert not reading.is_stale
    assert reading.weather is not None


async def test_current_falls_back_when_station_lacks_16_hours(
    block_network: respx.MockRouter, service: AirService
) -> None:
    service.openaq_key = "k"
    mock_station(block_network, hours=10)
    mock_open_meteo(block_network)
    assert (await service.current(DELHI)).source == "open_meteo"


async def test_current_falls_back_when_openaq_fails(
    block_network: respx.MockRouter, service: AirService
) -> None:
    service.openaq_key = "k"
    mock_station(block_network, fail=True)
    mock_open_meteo(block_network)
    assert (await service.current(DELHI)).source == "open_meteo"


async def test_current_station_without_weather_still_works(
    block_network: respx.MockRouter, service: AirService
) -> None:
    service.openaq_key = "k"
    mock_station(block_network)
    mock_open_meteo(block_network, ok=False)
    reading = await service.current(DELHI)
    assert reading.source == "openaq"
    assert reading.weather is None
    assert reading.why_today == []


async def test_current_uses_cache(block_network: respx.MockRouter, service: AirService) -> None:
    air = mock_open_meteo(block_network)
    first = await service.current(DELHI)
    second = await service.current(DELHI)
    assert first.aqi == second.aqi
    assert air.call_count == 1


async def test_current_serves_expired_cache_as_stale(
    block_network: respx.MockRouter, service: AirService, cache: MemoryCache
) -> None:
    mock_open_meteo(block_network)
    await service.current(DELHI)
    expire(cache, hours_old=3)
    now_key = next(k for k in cache._items if k.startswith("now:"))
    entry = cache._items[now_key]
    entry.value["observed_at"] = (datetime.now(UTC) - timedelta(hours=3)).isoformat()
    for key in [k for k in cache._items if k != now_key]:
        del cache._items[key]  # forecast cache gone too
    block_network.routes.clear()
    mock_open_meteo(block_network, ok=False)
    reading = await service.current(DELHI)
    assert reading.is_stale


async def test_current_unavailable_without_any_data(
    block_network: respx.MockRouter, service: AirService
) -> None:
    mock_open_meteo(block_network, ok=False)
    with pytest.raises(DataUnavailable):
        await service.current(DELHI)


async def test_current_unavailable_when_model_has_no_history(
    block_network: respx.MockRouter, service: AirService
) -> None:
    body = fx.air_body()
    for key in fx.WINTER:
        body["hourly"][key] = [None] * len(body["hourly"]["time"])
    block_network.get(url__startswith=openmeteo.AIR_URL).respond(json=body)
    block_network.get(url__startswith=openmeteo.WEATHER_URL).respond(json=fx.weather_body())
    with pytest.raises(DataUnavailable):
        await service.current(DELHI)


# ---------- places ----------

PLACES = {"results": [{"name": "Noida", "latitude": 28.58, "longitude": 77.33}]}


async def test_search_places_caches_normalised_query(
    block_network: respx.MockRouter, service: AirService
) -> None:
    route = block_network.get(url__startswith=geocode.URL).respond(json=PLACES)
    assert [p.name for p in await service.search_places("  Noida ", "en")] == ["Noida"]
    await service.search_places("noida", "en")
    assert route.call_count == 1


async def test_search_places_fallbacks(
    block_network: respx.MockRouter, service: AirService, cache: MemoryCache
) -> None:
    block_network.get(url__startswith=geocode.URL).respond(json=PLACES)
    await service.search_places("noida", "en")
    expire(cache, hours_old=20)
    block_network.routes.clear()
    block_network.get(url__startswith=geocode.URL).respond(503)
    assert [p.name for p in await service.search_places("noida", "en")] == ["Noida"]
    with pytest.raises(DataUnavailable):
        await service.search_places("pune", "en")


# ---------- endpoints ----------


@pytest.fixture
def api_app(app: FastAPI, service: AirService) -> FastAPI:
    app.state.air_service = service
    return app


@pytest.fixture
async def api(api_app: FastAPI) -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=api_app, raise_app_exceptions=False)
    return httpx.AsyncClient(transport=transport, base_url="http://test")


async def test_current_endpoint(block_network: respx.MockRouter, api: httpx.AsyncClient) -> None:
    mock_open_meteo(block_network)
    response = await api.get("/aqi/current", params={"lat": 28.6139, "lon": 77.2090})
    assert response.status_code == 200
    body = response.json()
    assert body["aqi"] == 351
    assert body["grid_cell"] == "286_772"
    assert body["source"] == "open_meteo"
    assert "28.6139" not in response.text  # exact location never echoed


async def test_forecast_endpoint(block_network: respx.MockRouter, api: httpx.AsyncClient) -> None:
    mock_open_meteo(block_network)
    response = await api.get("/aqi/forecast", params={"lat": 28.6, "lon": 77.2})
    assert response.status_code == 200
    assert len(response.json()["hours"]) == 72


async def test_endpoint_validation(api: httpx.AsyncClient) -> None:
    response = await api.get("/aqi/current", params={"lat": 100, "lon": 77})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert (await api.get("/geo/search", params={"q": "a"})).status_code == 422
    assert (await api.get("/geo/search", params={"q": "delhi", "lang": "fr"})).status_code == 422


async def test_unavailable_maps_to_503(
    block_network: respx.MockRouter, api: httpx.AsyncClient
) -> None:
    mock_open_meteo(block_network, ok=False)
    response = await api.get("/aqi/forecast", params={"lat": 28.6, "lon": 77.2})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "air_data_unavailable"


async def test_geo_endpoint(block_network: respx.MockRouter, api: httpx.AsyncClient) -> None:
    block_network.get(url__startswith=geocode.URL).respond(json=PLACES)
    response = await api.get("/geo/search", params={"q": "noida", "lang": "hi"})
    assert response.status_code == 200
    assert response.json()[0]["name"] == "Noida"


async def test_rate_limit(
    block_network: respx.MockRouter, api_app: FastAPI, api: httpx.AsyncClient
) -> None:
    mock_open_meteo(block_network)
    api_app.state.limiters["aqi"] = RateLimiter(limit=1, window_s=60)
    params = {"lat": 28.6, "lon": 77.2}
    assert (await api.get("/aqi/current", params=params)).status_code == 200
    limited = await api.get("/aqi/current", params=params)
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "rate_limited"


# ---------- review fixes ----------


async def test_station_with_old_pm_data_falls_back_to_model(
    block_network: respx.MockRouter, service: AirService
) -> None:
    service.openaq_key = "k"
    mock_station(block_network, pm_lag_h=4)  # O3/CO 40 min old, PM ~4.7 h old
    mock_open_meteo(block_network)
    assert (await service.current(DELHI)).source == "open_meteo"


async def test_station_freshness_is_taken_from_pm_sensors(
    block_network: respx.MockRouter, service: AirService
) -> None:
    service.openaq_key = "k"
    mock_station(block_network, pm_lag_h=2)  # PM ~2.7 h old
    mock_open_meteo(block_network)
    reading = await service.current(DELHI)
    assert reading.source == "openaq"
    assert reading.is_stale  # PM 2.7 h old, even though O3 reported 40 min ago


async def test_openaq_budget_exhausted_uses_model_without_calling_openaq(
    block_network: respx.MockRouter, service: AirService
) -> None:
    service.openaq_key = "k"
    service.openaq_minute = RateLimiter(limit=4, window_s=60)  # less than one lookup (8)
    locations = block_network.get(url__startswith=f"{openaq.BASE}/locations?")
    mock_open_meteo(block_network)
    assert (await service.current(DELHI)).source == "open_meteo"
    assert locations.call_count == 0


async def test_malformed_openaq_data_falls_back(
    block_network: respx.MockRouter, service: AirService
) -> None:
    service.openaq_key = "k"
    bad = {"results": [None, {"id": "x"}, {"id": 5, "sensors": None, "parameter": None}]}
    block_network.get(url__startswith=f"{openaq.BASE}/locations?").respond(json=bad)
    mock_open_meteo(block_network)
    assert (await service.current(DELHI)).source == "open_meteo"


async def test_concurrent_requests_for_one_cell_share_a_fetch(
    block_network: respx.MockRouter, service: AirService
) -> None:
    import asyncio

    air = mock_open_meteo(block_network)
    await asyncio.gather(*(service.forecast(DELHI) for _ in range(5)))
    assert air.call_count == 1


async def test_search_cache_key_does_not_contain_the_query(
    block_network: respx.MockRouter, service: AirService, cache: MemoryCache
) -> None:
    block_network.get(url__startswith=geocode.URL).respond(json=PLACES)
    await service.search_places("12 Some Street Noida", "en")
    assert all("street" not in key for key in cache._items)


async def test_access_log_never_contains_coordinates(caplog: pytest.LogCaptureFixture) -> None:
    import logging

    from app.logging import configure_logging

    configure_logging([])
    access = logging.getLogger("uvicorn.access")
    access.addHandler(caplog.handler)
    try:
        access.info(
            '%s - "%s %s HTTP/%s" %d',
            "1.2.3.4",
            "GET",
            "/aqi/current?lat=28.6139&lon=77.2090",
            "1.1",
            200,
        )
    finally:
        access.removeHandler(caplog.handler)
    assert "/aqi/current" in caplog.text
    assert "lat=" not in caplog.text
    assert "28.6139" not in caplog.text
