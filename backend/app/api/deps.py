"""Shared FastAPI dependencies."""

from fastapi import Request

from app.orchestrator.service import ChatService
from app.services.air import AirService
from app.services.chat_history import ChatHistoryService
from app.services.family import FamilyService
from app.services.plans import PlanService
from app.services.stories import StoryService


def air_service(request: Request) -> AirService:
    service: AirService = request.app.state.air_service
    return service


def family_service(request: Request) -> FamilyService:
    service: FamilyService = request.app.state.family_service
    return service


def plan_service(request: Request) -> PlanService:
    service: PlanService = request.app.state.plan_service
    return service


def chat_service(request: Request) -> ChatService:
    service: ChatService = request.app.state.chat_service
    return service


def chat_history(request: Request) -> ChatHistoryService:
    service: ChatHistoryService = request.app.state.chat_history
    return service


def story_service(request: Request) -> StoryService:
    service: StoryService = request.app.state.story_service
    return service
