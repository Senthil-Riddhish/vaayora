"""Daily plans for the signed-in family (home area forecast + profile -> compute)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from app.api.deps import plan_service, story_service
from app.auth import User
from app.models.chat import Language
from app.models.plan import Day, MemberPlanResponse, PlansResponse
from app.models.story import StoryResponse
from app.ratelimit import RateLimiter
from app.services.plans import PlanService
from app.services.stories import StoryService

router = APIRouter(prefix="/plans", tags=["plans"])

Service = Annotated[PlanService, Depends(plan_service)]
Stories = Annotated[StoryService, Depends(story_service)]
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


@router.get("/{member_id}/story")
async def member_story(
    request: Request,
    member_id: UUID,
    user: User,
    service: Stories,
    day: DayQuery = "today",
    language: Annotated[Language, Query(description="en or hi")] = "en",
) -> StoryResponse:
    """AI-written explanations of this member's plan (Groq only, anonymised, checked; saved for
    the day). `source` says whether they came from the AI or are off / unavailable."""
    limiter: RateLimiter = request.app.state.limiters["story"]
    limiter.check(str(user.id))
    return await service.story(user.id, member_id, day, language)
