"""Public place search (city names in English or Hindi)."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from app.api.deps import air_service
from app.compute.grid import to_cell
from app.models.air import Place, ReversePlace
from app.ratelimit import rate_limit
from app.services.air import AirService

router = APIRouter(prefix="/geo", tags=["places"])


@router.get("/search", dependencies=[Depends(rate_limit("geo"))])
async def search(
    q: Annotated[str, Query(min_length=2, max_length=80, description="City or place name")],
    service: Annotated[AirService, Depends(air_service)],
    lang: Annotated[Literal["en", "hi"], Query()] = "en",
) -> list[Place]:
    return await service.search_places(q, lang)


@router.get("/reverse", dependencies=[Depends(rate_limit("geo"))])
async def reverse(
    lat: Annotated[float, Query(ge=-90, le=90, description="Latitude")],
    lon: Annotated[float, Query(ge=-180, le=180, description="Longitude")],
    service: Annotated[AirService, Depends(air_service)],
    lang: Annotated[Literal["en", "hi"], Query()] = "en",
) -> ReversePlace:
    """Town or district for the ~11 km grid cell around a point (the point is never stored)."""
    cell = to_cell(lat, lon)
    return ReversePlace(place=await service.nearby_place(cell, lang), grid_cell=cell.id)
