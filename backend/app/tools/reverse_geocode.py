"""OpenStreetMap Nominatim reverse geocoding: grid-cell centre -> town/district name. No key.

Only a grid-cell centre is ever sent (never the user's exact position), at town level
(zoom 10). Usage policy: identify the app (shared client User-Agent), at most 1 request per
second (enforced by the caller), cache results. Data © OpenStreetMap contributors, ODbL.
"""

from typing import Any, Literal

import httpx

from app.models.air import NearbyPlace
from app.tools.base import RetryPolicy, ToolError, get_json

TOOL = "nominatim"
URL = "https://nominatim.openstreetmap.org/reverse"
# Most specific first; zoom 10 normally fills city/town, rural cells fall back to the district.
NAME_FIELDS = ("city", "town", "municipality", "county", "state_district", "village")


def parse(body: Any) -> NearbyPlace | None:
    if not isinstance(body, dict):
        raise ToolError(TOOL, "unexpected response shape")
    if "error" in body:  # e.g. "Unable to geocode" over the sea
        return None
    address = body.get("address")
    if not isinstance(address, dict):
        return None
    name = next(
        (str(address[f]).strip() for f in NAME_FIELDS if str(address.get(f) or "").strip()), None
    )
    if name is None:
        return None
    region = str(address.get("state") or "").strip() or None
    return NearbyPlace(name=name, region=region if region != name else None)


async def reverse(
    client: httpx.AsyncClient,
    lat: float,
    lon: float,
    language: Literal["en", "hi"],
    *,
    retry: RetryPolicy,
) -> NearbyPlace | None:
    params: dict[str, str | int | float] = {
        "format": "jsonv2",
        "lat": f"{lat:.2f}",
        "lon": f"{lon:.2f}",
        "zoom": 10,
        "addressdetails": 1,
        "accept-language": language,
    }
    return parse(await get_json(client, TOOL, URL, params=params, retry=retry))
