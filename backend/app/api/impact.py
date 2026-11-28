"""Low-emission options, "mark as done" and monthly totals. The purifier calculator is public."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import plan_service
from app.auth import User
from app.compute import purifier
from app.compute.factors import DEFAULT_CEILING_M
from app.models.plan import ActionIn, ActionLog, ImpactOptions, ImpactSummary, PurifierResult
from app.ratelimit import rate_limit
from app.services.plans import PlanService

router = APIRouter(tags=["impact"])

Service = Annotated[PlanService, Depends(plan_service)]


@router.get("/impact/options")
async def options(
    user: User,
    service: Service,
    local_date: Annotated[date, Query(description="The user's local date")],
) -> ImpactOptions:
    return await service.impact_options(user.id, local_date)


@router.post("/impact/actions", status_code=201)
async def record_action(body: ActionIn, user: User, service: Service) -> ActionLog:
    """Saves the action; the CO₂ saving is recomputed by the server from the profile."""
    return await service.record_action(user.id, body)


@router.get("/impact/summary")
async def summary(
    user: User,
    service: Service,
    month: Annotated[str, Query(pattern=r"^\d{4}-\d{2}$", description="e.g. 2026-11")],
) -> ImpactSummary:
    return await service.summary(user.id, month)


@router.get("/purifier", dependencies=[Depends(rate_limit("calc"))])
async def purifier_time(
    room_m2: Annotated[float, Query(ge=purifier.MIN_ROOM_M2, le=purifier.MAX_ROOM_M2)],
    cadr_m3h: Annotated[float, Query(ge=purifier.MIN_CADR, le=purifier.MAX_CADR)],
    height_m: Annotated[
        float, Query(ge=purifier.MIN_HEIGHT_M, le=purifier.MAX_HEIGHT_M)
    ] = DEFAULT_CEILING_M,
) -> PurifierResult:
    """Minutes for a purifier (CADR, m³/h) to remove ~90 % of particles from a room."""
    return purifier.clean_time(room_m2, cadr_m3h, height_m)
