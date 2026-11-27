"""Open-Meteo geocoding: city search in English or Hindi. No API key."""

from typing import Any, Literal

import httpx

from app.models.air import Place
from app.tools.base import DEFAULT_RETRY, RetryPolicy, ToolError, get_json

TOOL = "geocoding"
URL = "https://geocoding-api.open-meteo.com/v1/search"


def parse(body: Any) -> list[Place]:
    if not isinstance(body, dict):
        raise ToolError(TOOL, "unexpected response shape")
    places: list[Place] = []
    for item in body.get("results") or []:
        try:
            places.append(
                Place(
                    name=str(item["name"]),
                    admin1=item.get("admin1"),
                    country=item.get("country"),
                    country_code=item.get("country_code"),
                    lat=float(item["latitude"]),
                    lon=float(item["longitude"]),
                )
            )
        except (KeyError, TypeError, ValueError):
            continue  # skip malformed entries, keep the rest
    return places


async def search(
    client: httpx.AsyncClient,
    query: str,
    language: Literal["en", "hi"],
    *,
    count: int = 6,
    retry: RetryPolicy = DEFAULT_RETRY,
) -> list[Place]:
    params: dict[str, str | int | float] = {
        "name": query,
        "count": count,
        "language": language,
        "format": "json",
    }
    return parse(await get_json(client, TOOL, URL, params=params, retry=retry))
