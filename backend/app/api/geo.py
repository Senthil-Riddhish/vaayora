"""Public place search (city names in English or Hindi)."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from app.api.deps import air_service
from app.models.air import Place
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
