"""Open-Meteo: hourly pollutant concentrations (CAMS model) and weather. No API key.

Times come back in the location's local time (`timezone=auto`) and are converted to UTC here.
One call each to the air-quality and weather APIs, run concurrently.
"""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from pydantic import BaseModel

from app.models.air import HourlySeries, HourlyWeather, Pollutant
from app.tools.base import DEFAULT_RETRY, RetryPolicy, ToolError, get_json

TOOL = "open_meteo"
AIR_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
WEATHER_URL = "https://api.open-meteo.com/v1/forecast"

# Open-Meteo variable -> our pollutant name. All are µg/m³ (CO included).
AIR_VARIABLES: dict[str, Pollutant] = {
    "pm2_5": "pm2_5",
    "pm10": "pm10",
    "nitrogen_dioxide": "no2",
    "sulphur_dioxide": "so2",
    "carbon_monoxide": "co",
    "ozone": "o3",
}
WEATHER_VARIABLES = ("temperature_2m", "wind_speed_10m", "boundary_layer_height")
OPTIONAL_WEATHER = ("wind_direction_10m",)  # older cached responses may lack it


class OpenMeteoData(BaseModel):
    timezone: str
    utc_offset_seconds: int
    air: HourlySeries
    weather: list[HourlyWeather]


def _times_utc(hourly: dict[str, Any], offset: int) -> list[datetime]:
    try:
        return [
            datetime.fromisoformat(t).replace(tzinfo=UTC) - timedelta(seconds=offset)
            for t in hourly["time"]
        ]
    except (KeyError, TypeError, ValueError) as exc:
        raise ToolError(TOOL, "bad time axis") from exc


def _column(hourly: dict[str, Any], name: str, length: int) -> list[float | None]:
    values = hourly.get(name)
    if not isinstance(values, list) or len(values) != length:
        raise ToolError(TOOL, f"missing column {name}")
    return [float(v) if isinstance(v, int | float) else None for v in values]


def parse(air_body: Any, weather_body: Any) -> OpenMeteoData:
    try:
        offset = int(air_body["utc_offset_seconds"])
        timezone = str(air_body["timezone"])
        air_hourly = air_body["hourly"]
        weather_hourly = weather_body["hourly"]
        weather_offset = int(weather_body["utc_offset_seconds"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ToolError(TOOL, "unexpected response shape") from exc

    air_times = _times_utc(air_hourly, offset)
    values = {
        pollutant: _column(air_hourly, variable, len(air_times))
        for variable, pollutant in AIR_VARIABLES.items()
    }
    weather_times = _times_utc(weather_hourly, weather_offset)
    columns = {
        name: _column(weather_hourly, name, len(weather_times)) for name in WEATHER_VARIABLES
    }
    for name in OPTIONAL_WEATHER:
        present = isinstance(weather_hourly.get(name), list)
        columns[name] = (
            _column(weather_hourly, name, len(weather_times))
            if present
            else [None] * len(weather_times)
        )
    weather = [
        HourlyWeather(
            time=t,
            temperature_c=columns["temperature_2m"][i],
            wind_kmh=columns["wind_speed_10m"][i],
            boundary_layer_m=columns["boundary_layer_height"][i],
            wind_from_deg=columns["wind_direction_10m"][i],
        )
        for i, t in enumerate(weather_times)
    ]
    return OpenMeteoData(
        timezone=timezone,
        utc_offset_seconds=offset,
        air=HourlySeries(times=air_times, values_ugm3=values),
        weather=weather,
    )


async def fetch(
    client: httpx.AsyncClient, lat: float, lon: float, *, retry: RetryPolicy = DEFAULT_RETRY
) -> OpenMeteoData:
    """Past 24 h + 6 forecast days (today and 5 more, for the plans' 5-day outlook), so
    every forecast hour has a full 24-h CPCB window."""
    common: dict[str, str | int | float] = {
        "latitude": lat,
        "longitude": lon,
        "past_days": 1,
        "forecast_days": 6,
        "timezone": "auto",
    }
    air_body, weather_body = await asyncio.gather(
        get_json(
            client, TOOL, AIR_URL, params={**common, "hourly": ",".join(AIR_VARIABLES)}, retry=retry
        ),
        get_json(
            client,
            TOOL,
            WEATHER_URL,
            params={
                **common,
                "hourly": ",".join((*WEATHER_VARIABLES, *OPTIONAL_WEATHER)),
                "wind_speed_unit": "kmh",
            },
            retry=retry,
        ),
    )
    return parse(air_body, weather_body)


class AirPoint(BaseModel):
    timezone: str
    utc_offset_seconds: int
    air: HourlySeries


def parse_air(body: Any) -> AirPoint:
    try:
        offset = int(body["utc_offset_seconds"])
        timezone = str(body["timezone"])
        hourly = body["hourly"]
    except (KeyError, TypeError, ValueError) as exc:
        raise ToolError(TOOL, "unexpected response shape") from exc
    times = _times_utc(hourly, offset)
    values = {
        pollutant: _column(hourly, variable, len(times))
        for variable, pollutant in AIR_VARIABLES.items()
    }
    return AirPoint(
        timezone=timezone,
        utc_offset_seconds=offset,
        air=HourlySeries(times=times, values_ugm3=values),
    )


async def fetch_air_many(
    client: httpx.AsyncClient,
    points: list[tuple[float, float]],
    *,
    retry: RetryPolicy = DEFAULT_RETRY,
) -> list[AirPoint]:
    """Air quality for several points in ONE request (comma-separated coordinates); the answer
    is a list in the same order. Past 24 h + 4 forecast days, like `fetch`."""
    if not points:
        return []
    body = await get_json(
        client,
        TOOL,
        AIR_URL,
        params={
            "latitude": ",".join(f"{lat}" for lat, _ in points),
            "longitude": ",".join(f"{lon}" for _, lon in points),
            "past_days": 1,
            "forecast_days": 4,
            "timezone": "auto",
            "hourly": ",".join(AIR_VARIABLES),
        },
        retry=retry,
    )
    bodies = body if isinstance(body, list) else [body]
    if len(bodies) != len(points):
        raise ToolError(TOOL, "point count mismatch")
    return [parse_air(b) for b in bodies]
