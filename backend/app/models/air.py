"""Pydantic models for air-quality data (compute inputs/outputs and API responses).

Units are explicit: concentrations are µg/m³ except CO, which CPCB rates in mg/m³.
All datetimes are timezone-aware UTC.
"""

import datetime as dt
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Pollutant = Literal["pm2_5", "pm10", "no2", "so2", "co", "o3"]
POLLUTANTS: tuple[Pollutant, ...] = ("pm2_5", "pm10", "no2", "so2", "co", "o3")

Category = Literal["good", "satisfactory", "moderate", "poor", "very_poor", "severe"]
Source = Literal["openaq", "open_meteo"]
WhyCode = Literal["poor_ventilation"]
NoWindowReason = Literal["past", "no_data"]


class HourlySeries(BaseModel):
    """Hourly concentrations, ascending UTC hours. µg/m³ for all pollutants (CO included)."""

    times: list[datetime]
    values_ugm3: dict[Pollutant, list[float | None]]


class PollutantValue(BaseModel):
    pollutant: Pollutant
    concentration: float = Field(description="Averaged as CPCB requires (24 h, or 8 h max)")
    unit: Literal["ugm3", "mgm3"]
    sub_index: int


class AqiResult(BaseModel):
    aqi: int = Field(ge=0, le=500)
    category: Category
    dominant_pollutant: Pollutant
    pollutants: list[PollutantValue]


class WeatherNow(BaseModel):
    temperature_c: float | None
    wind_kmh: float | None
    boundary_layer_m: float | None


class AqiReading(BaseModel):
    """`GET /aqi/current`: Indian AQI now, with provenance."""

    aqi: int
    category: Category
    dominant_pollutant: Pollutant
    pollutants: list[PollutantValue]
    source: Source
    station_name: str | None = None
    station_distance_km: float | None = None
    observed_at: datetime
    is_stale: bool
    grid_cell: str
    weather: WeatherNow | None = None
    why_today: list[WhyCode] = []


class HourlyAqi(BaseModel):
    """Hourly estimate: that hour's concentrations on the CPCB scale (not 24-h averaged)."""

    time: datetime
    aqi: int | None
    category: Category | None
    dominant_pollutant: Pollutant | None
    pm25_ugm3: float | None = Field(
        default=None, description="That hour's PM2.5 (µg/m³), used for exposure estimates"
    )


class HourlyWeather(BaseModel):
    time: datetime
    temperature_c: float | None
    wind_kmh: float | None
    boundary_layer_m: float | None


class TimeWindow(BaseModel):
    start: datetime
    end: datetime
    mean_aqi: int
    category: Category


class DayOutlook(BaseModel):
    date: dt.date = Field(description="Local calendar date at the location")
    max_aqi: int | None
    max_category: Category | None
    best_window: TimeWindow | None = Field(description="Cleanest 2 h between 07:00 and 19:00 local")
    no_window_reason: NoWindowReason | None = Field(
        default=None, description="Why best_window is empty: daytime already over, or no data"
    )


class Forecast(BaseModel):
    """`GET /aqi/forecast`: next 72 hours of Indian AQI + weather."""

    grid_cell: str
    timezone: str
    utc_offset_seconds: int
    source: Source = "open_meteo"
    method: Literal["hourly_estimate"] = "hourly_estimate"
    fetched_at: datetime
    is_stale: bool
    hours: list[HourlyAqi]
    weather: list[HourlyWeather]
    days: list[DayOutlook]


class NearbyPlace(BaseModel):
    """Town or district for a ~11 km grid cell (OpenStreetMap). Names the area, not the user."""

    name: str
    region: str | None = None


class ReversePlace(BaseModel):
    """`GET /geo/reverse` result. `place` is null when no name is known or the lookup is down."""

    place: NearbyPlace | None
    grid_cell: str
    source: str = "OpenStreetMap"
    attribution: str = "© OpenStreetMap contributors"


class Place(BaseModel):
    """`GET /geo/search` result."""

    name: str
    admin1: str | None = None
    country: str | None = None
    country_code: str | None = None
    lat: float
    lon: float
