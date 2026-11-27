from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx

from app.tools import geocode, openaq, openmeteo
from app.tools.base import RetryPolicy, ToolError, ToolUnavailable, get_json
from tests import air_fixtures as fx

URL = "https://example.test/data"


async def _no_sleep(_: float) -> None:
    return None


FAST = RetryPolicy(attempts=3, base_delay_s=0.0, sleep=_no_sleep)


@pytest.fixture
async def client() -> httpx.AsyncClient:
    return httpx.AsyncClient()


# ---------- base.get_json ----------


async def test_get_json_success(block_network: respx.MockRouter, client: httpx.AsyncClient) -> None:
    block_network.get(URL).respond(json={"ok": True})
    assert await get_json(client, "t", URL, retry=FAST) == {"ok": True}


async def test_retries_on_429_then_succeeds(
    block_network: respx.MockRouter, client: httpx.AsyncClient
) -> None:
    route = block_network.get(URL)
    route.side_effect = [httpx.Response(429), httpx.Response(503), httpx.Response(200, json=[1])]
    assert await get_json(client, "t", URL, retry=FAST) == [1]
    assert route.call_count == 3


async def test_backoff_delays_double(
    block_network: respx.MockRouter, client: httpx.AsyncClient
) -> None:
    delays: list[float] = []

    async def record(seconds: float) -> None:
        delays.append(seconds)

    block_network.get(URL).respond(500)
    with pytest.raises(ToolUnavailable):
        await get_json(client, "t", URL, retry=RetryPolicy(3, 0.5, record))
    assert delays == [0.5, 1.0]


async def test_timeout_becomes_unavailable(
    block_network: respx.MockRouter, client: httpx.AsyncClient
) -> None:
    block_network.get(URL).mock(side_effect=httpx.ReadTimeout("slow"))
    with pytest.raises(ToolUnavailable) as err:
        await get_json(client, "t", URL, retry=FAST)
    assert err.value.reason == "ReadTimeout"


async def test_client_error_is_not_retried(
    block_network: respx.MockRouter, client: httpx.AsyncClient
) -> None:
    route = block_network.get(URL).respond(401)
    with pytest.raises(ToolError) as err:
        await get_json(client, "t", URL, retry=FAST)
    assert not isinstance(err.value, ToolUnavailable)
    assert route.call_count == 1


async def test_invalid_json(block_network: respx.MockRouter, client: httpx.AsyncClient) -> None:
    block_network.get(URL).respond(200, text="<html>")
    with pytest.raises(ToolError, match="invalid JSON"):
        await get_json(client, "t", URL, retry=FAST)


# ---------- Open-Meteo ----------


async def test_openmeteo_fetch_parses_and_converts_to_utc(
    block_network: respx.MockRouter, client: httpx.AsyncClient
) -> None:
    now = datetime(2026, 11, 27, 6, 0, tzinfo=UTC)
    air = block_network.get(url__startswith=openmeteo.AIR_URL).respond(json=fx.air_body(now))
    block_network.get(url__startswith=openmeteo.WEATHER_URL).respond(json=fx.weather_body(now))
    data = await openmeteo.fetch(client, 28.65, 77.25, retry=FAST)
    # yesterday 00:00 IST == 2026-11-25 18:30 UTC
    assert data.air.times[0] == datetime(2026, 11, 25, 18, 30, tzinfo=UTC)
    assert data.air.values_ugm3["pm2_5"][0] == 186.0
    assert data.air.values_ugm3["co"][0] == 1900.0
    assert data.weather[-1].boundary_layer_m is None
    assert data.timezone == "Asia/Kolkata"
    params = dict(air.calls.last.request.url.params)
    assert params["latitude"] == "28.65"
    assert params["past_days"] == "1"
    assert "pm2_5" in params["hourly"]


def test_openmeteo_parse_rejects_bad_shapes() -> None:
    with pytest.raises(ToolError):
        openmeteo.parse({}, {})
    body = fx.air_body()
    body["hourly"]["pm10"] = [1.0]  # wrong length
    with pytest.raises(ToolError, match="missing column pm10"):
        openmeteo.parse(body, fx.weather_body())
    bad_time = fx.air_body()
    bad_time["hourly"]["time"] = ["not-a-time"]
    with pytest.raises(ToolError, match="bad time axis"):
        openmeteo.parse(bad_time, fx.weather_body())


# ---------- Geocoding ----------


async def test_geocode_search(block_network: respx.MockRouter, client: httpx.AsyncClient) -> None:
    route = block_network.get(url__startswith=geocode.URL).respond(
        json={
            "results": [
                {
                    "name": "नोएडा",
                    "latitude": 28.58,
                    "longitude": 77.33,
                    "admin1": "उत्तर प्रदेश",
                    "country": "भारत",
                    "country_code": "IN",
                },
                {"name": "broken"},  # skipped
            ]
        }
    )
    places = await geocode.search(client, "noida", "hi", retry=FAST)
    assert [p.name for p in places] == ["नोएडा"]
    assert places[0].lat == 28.58
    assert dict(route.calls.last.request.url.params)["language"] == "hi"


def test_geocode_parse_empty_and_bad() -> None:
    assert geocode.parse({}) == []
    with pytest.raises(ToolError):
        geocode.parse([])


# ---------- OpenAQ ----------

NOW = datetime(2026, 11, 27, 3, 0, tzinfo=UTC)


def test_pick_station_skips_dead_and_prefers_nearest_active() -> None:
    station = openaq.pick_station(fx.openaq_locations(NOW), NOW)
    assert station is not None
    assert station["id"] == 235


def test_pick_station_none_when_all_dead() -> None:
    body = {"results": [fx.openaq_locations(NOW)["results"][0]]}
    assert openaq.pick_station(body, NOW) is None
    with pytest.raises(ToolError):
        openaq.pick_station({"results": "x"}, NOW)


def test_pick_sensors_uses_recent_mass_unit_sensors() -> None:
    location = fx.openaq_locations(NOW)["results"][1]
    sensors = openaq.pick_sensors(location, fx.openaq_latest(NOW), NOW)
    assert sensors == {
        "pm2_5": (9610, 1.0),
        "pm10": (9609, 1.0),
        "o3": (9608, 1.0),
        "co": (9605, 1000.0),  # mg/m³ -> µg/m³
    }


def test_parse_hours_ignores_bad_rows() -> None:
    end = datetime(2026, 11, 27, 2, 30, tzinfo=UTC)
    body = fx.openaq_hours(end, 90.0, count=2)
    body["results"].append({"value": -5, "period": {"datetimeTo": {"utc": fx.iso(end)}}})
    body["results"].append({"value": 3, "period": {"datetimeTo": {"utc": "garbage"}}})
    body["results"].append({"value": 3, "period": {}})
    parsed = openaq.parse_hours(body, 2.0)
    assert parsed == {end - timedelta(hours=1): 180.0, end: 180.0}


async def test_nearest_station_hours_end_to_end(
    block_network: respx.MockRouter, client: httpx.AsyncClient
) -> None:
    end = datetime(2026, 11, 27, 2, 30, tzinfo=UTC)
    block_network.get(url__startswith=f"{openaq.BASE}/locations?").respond(
        json=fx.openaq_locations(NOW)
    )
    block_network.get(f"{openaq.BASE}/locations/235/latest").respond(json=fx.openaq_latest(NOW))
    for sid, value in ((9610, 90.0), (9609, 298.0), (9608, 20.0), (9605, 1.2)):
        block_network.get(url__startswith=f"{openaq.BASE}/sensors/{sid}/hours").respond(
            json=fx.openaq_hours(end, value)
        )
    station = await openaq.nearest_station_hours(client, "k", 28.65, 77.25, now=NOW, retry=FAST)
    assert station is not None
    assert station.name.startswith("Anand Vihar")
    assert station.distance_km == 6.5
    assert station.provider == "CPCB"
    assert station.latest == end
    assert station.hourly_ugm3["co"][end] == 1200.0
    assert block_network.calls.last.request.headers["X-API-Key"] == "k"


async def test_nearest_station_none_without_active_station(
    block_network: respx.MockRouter, client: httpx.AsyncClient
) -> None:
    block_network.get(url__startswith=f"{openaq.BASE}/locations?").respond(json={"results": []})
    assert await openaq.nearest_station_hours(client, "k", 1, 2, now=NOW, retry=FAST) is None


async def test_nearest_station_none_without_usable_sensors(
    block_network: respx.MockRouter, client: httpx.AsyncClient
) -> None:
    block_network.get(url__startswith=f"{openaq.BASE}/locations?").respond(
        json=fx.openaq_locations(NOW)
    )
    block_network.get(f"{openaq.BASE}/locations/235/latest").respond(json={"results": []})
    assert await openaq.nearest_station_hours(client, "k", 1, 2, now=NOW, retry=FAST) is None


def test_station_latest_empty() -> None:
    station = openaq.StationHours(1, "x", 1.0, None, {})
    assert station.latest is None
