"""Reverse geocoding: only grid-cell centres leave the server; names are cached per cell."""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx
from fastapi import FastAPI

from app.compute.grid import to_cell
from app.db.cache import CacheEntry, MemoryCache
from app.models.air import NearbyPlace
from app.ratelimit import RateLimiter
from app.services.air import AirService
from app.tools import reverse_geocode
from app.tools.base import RetryPolicy, ToolError


async def _no_sleep(_: float) -> None:
    return None


FAST = RetryPolicy(attempts=3, base_delay_s=0, sleep=_no_sleep)

# Shape verified against the live API on 2026-11-27 (lat 28.45, lon 77.05, zoom 10).
GURUGRAM_EN = {
    "name": "Gurugram",
    "address": {
        "city": "Gurugram",
        "county": "Gurugram",
        "state_district": "Gurugram",
        "state": "Haryana",
        "postcode": "122001",
        "country": "India",
        "country_code": "in",
    },
}
GURUGRAM_HI = {
    "address": {"city": "गुरुग्राम", "county": "Gurugram", "state": "हरियाणा", "country": "भारत"}
}


@pytest.fixture
def cache() -> MemoryCache:
    return MemoryCache()


@pytest.fixture
def service(cache: MemoryCache) -> AirService:
    client = httpx.AsyncClient()
    return AirService(client=client, cache=cache, openaq_key=None, retry=FAST)


# ---------- parsing ----------


def test_parse_city_and_state() -> None:
    assert reverse_geocode.parse(GURUGRAM_EN) == NearbyPlace(name="Gurugram", region="Haryana")
    assert reverse_geocode.parse(GURUGRAM_HI) == NearbyPlace(name="गुरुग्राम", region="हरियाणा")


@pytest.mark.parametrize(
    ("address", "expected"),
    [
        ({"town": "Sohna", "state": "Haryana"}, NearbyPlace(name="Sohna", region="Haryana")),
        (
            {"state_district": "Mewat", "state": "Haryana"},
            NearbyPlace(name="Mewat", region="Haryana"),
        ),
        ({"village": "Kheda"}, NearbyPlace(name="Kheda")),
        ({"city": "Delhi", "state": "Delhi"}, NearbyPlace(name="Delhi")),  # no "Delhi, Delhi"
        ({"city": "  ", "county": "Rohtak"}, NearbyPlace(name="Rohtak")),
    ],
)
def test_parse_picks_most_specific_name(address: dict[str, str], expected: NearbyPlace) -> None:
    assert reverse_geocode.parse({"address": address}) == expected


def test_parse_no_name() -> None:
    assert reverse_geocode.parse({"error": "Unable to geocode"}) is None
    assert reverse_geocode.parse({"address": {"state": "Haryana"}}) is None
    assert reverse_geocode.parse({}) is None
    with pytest.raises(ToolError):
        reverse_geocode.parse([])


async def test_reverse_sends_rounded_point_town_level(block_network: respx.MockRouter) -> None:
    route = block_network.get(url__startswith=reverse_geocode.URL).respond(json=GURUGRAM_HI)
    async with httpx.AsyncClient() as client:
        place = await reverse_geocode.reverse(client, 28.45, 77.05, "hi", retry=FAST)
    assert place is not None and place.name == "गुरुग्राम"
    params = dict(route.calls.last.request.url.params)
    assert params["lat"] == "28.45" and params["lon"] == "77.05"
    assert params["zoom"] == "10" and params["accept-language"] == "hi"


# ---------- service ----------


async def test_only_the_cell_centre_is_sent_and_result_cached(
    block_network: respx.MockRouter, service: AirService
) -> None:
    route = block_network.get(url__startswith=reverse_geocode.URL).respond(json=GURUGRAM_EN)
    cell = to_cell(28.4321987, 77.0412345)  # exact point stays here
    assert await service.nearby_place(cell, "en") == NearbyPlace(name="Gurugram", region="Haryana")
    params = dict(route.calls.last.request.url.params)
    assert (params["lat"], params["lon"]) == ("28.45", "77.05")
    assert "28.4321987" not in str(route.calls.last.request.url)

    service.nominatim_rate = RateLimiter(100, 1)
    await service.nearby_place(cell, "en")
    assert route.call_count == 1  # cached
    await service.nearby_place(cell, "hi")
    assert route.call_count == 2  # cached per language


async def test_failure_is_one_attempt_and_falls_back(
    block_network: respx.MockRouter, service: AirService, cache: MemoryCache
) -> None:
    cell = to_cell(28.45, 77.05)
    route = block_network.get(url__startswith=reverse_geocode.URL).respond(503)
    assert await service.nearby_place(cell, "en") is None
    assert route.call_count == 1  # never retry a volunteer-run service

    # An expired name is still better than nothing when the lookup is down.
    old = datetime.now(UTC) - timedelta(days=30, hours=2)  # expired 2 h ago
    cache.put(
        f"rgeo:v1:en:{cell.id}",
        CacheEntry({"name": "Gurugram", "region": "Haryana"}, old + timedelta(days=30), old),
    )
    service.nominatim_rate = RateLimiter(100, 1)
    assert await service.nearby_place(cell, "en") == NearbyPlace(name="Gurugram", region="Haryana")


async def test_rate_limit_skips_the_lookup(
    block_network: respx.MockRouter, service: AirService
) -> None:
    route = block_network.get(url__startswith=reverse_geocode.URL).respond(json=GURUGRAM_EN)
    assert await service.nearby_place(to_cell(28.45, 77.05), "en") is not None
    assert await service.nearby_place(to_cell(19.05, 72.85), "en") is None  # same second
    assert route.call_count == 1


async def test_unnamed_cell_is_cached_briefly(
    block_network: respx.MockRouter, service: AirService, cache: MemoryCache
) -> None:
    route = block_network.get(url__startswith=reverse_geocode.URL).respond(
        json={"error": "Unable to geocode"}
    )
    cell = to_cell(15.05, 65.05)  # Arabian Sea
    assert await service.nearby_place(cell, "en") is None
    entry = await cache.get(f"rgeo:v1:en:{cell.id}")
    assert entry is not None and entry.value is None
    assert entry.expires_at - entry.updated_at == timedelta(hours=6)
    service.nominatim_rate = RateLimiter(100, 1)
    assert await service.nearby_place(cell, "en") is None
    assert route.call_count == 1


# ---------- endpoint ----------


@pytest.fixture
async def api(app: FastAPI, service: AirService) -> httpx.AsyncClient:
    app.state.air_service = service
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    return httpx.AsyncClient(transport=transport, base_url="http://test")


async def test_reverse_endpoint(block_network: respx.MockRouter, api: httpx.AsyncClient) -> None:
    block_network.get(url__startswith=reverse_geocode.URL).respond(json=GURUGRAM_HI)
    response = await api.get(
        "/geo/reverse", params={"lat": 28.4321987, "lon": 77.0412, "lang": "hi"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["place"] == {"name": "गुरुग्राम", "region": "हरियाणा"}
    assert body["grid_cell"] == "284_770"
    assert body["source"] == "OpenStreetMap"
    assert "28.4321987" not in response.text  # exact location never echoed


async def test_reverse_endpoint_down_still_answers(
    block_network: respx.MockRouter, api: httpx.AsyncClient
) -> None:
    block_network.get(url__startswith=reverse_geocode.URL).respond(500)
    response = await api.get("/geo/reverse", params={"lat": 28.45, "lon": 77.05})
    assert response.status_code == 200
    assert response.json()["place"] is None


async def test_reverse_endpoint_validation(api: httpx.AsyncClient) -> None:
    assert (await api.get("/geo/reverse", params={"lat": 91, "lon": 77})).status_code == 422
    assert (
        await api.get("/geo/reverse", params={"lat": 28, "lon": 77, "lang": "fr"})
    ).status_code == 422
