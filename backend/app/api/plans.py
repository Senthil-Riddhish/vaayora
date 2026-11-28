"""Daily plans for the signed-in family (home area forecast + profile -> compute)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.deps import plan_service
from app.auth import User
from app.models.plan import Day, MemberPlanResponse, PlansResponse
from app.services.plans import PlanService

router = APIRouter(prefix="/plans", tags=["plans"])

Service = Annotated[PlanService, Depends(plan_service)]
DayQuery = Annotated[Day, Query(description="today or tomorrow, at the home area")]


@router.get("")
async def plans(user: User, service: Service, day: DayQuery = "today") -> PlansResponse:
    """One plan per family member: mask, outdoor advice, best window, tips, exposure avoided."""
    return await service.plans(user.id, day)


@router.get("/{member_id}")
async def member_plan(
    member_id: UUID, user: User, service: Service, day: DayQuery = "today"
) -> MemberPlanResponse:
    """One member's plan with the hourly risk (for the chart)."""
    return await service.member_plan(user.id, member_id, day)
