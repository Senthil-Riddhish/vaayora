"""Public air-quality endpoints. Coordinates are rounded to a grid cell immediately and are
never logged or stored; responses describe the cell, not the exact location."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import air_service
from app.compute.grid import to_cell
from app.models.air import AqiReading, Forecast
from app.ratelimit import rate_limit
from app.services.air import AirService

router = APIRouter(prefix="/aqi", tags=["air quality"])

Lat = Annotated[float, Query(ge=-90, le=90, description="Latitude")]
Lon = Annotated[float, Query(ge=-180, le=180, description="Longitude")]


@router.get("/current", dependencies=[Depends(rate_limit("aqi"))])
async def current(
    lat: Lat, lon: Lon, service: Annotated[AirService, Depends(air_service)]
) -> AqiReading:
    """Indian AQI now, with source, station, observation time and stale flag."""
    return await service.current(to_cell(lat, lon))


@router.get("/forecast", dependencies=[Depends(rate_limit("aqi"))])
async def forecast(
    lat: Lat, lon: Lon, service: Annotated[AirService, Depends(air_service)]
) -> Forecast:
    """Next 72 hours of Indian AQI and weather, plus a daily outlook with the cleanest window."""
    return await service.forecast(to_cell(lat, lon))
