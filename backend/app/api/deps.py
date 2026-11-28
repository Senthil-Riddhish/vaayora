"""Shared FastAPI dependencies."""

from fastapi import Request

from app.services.air import AirService
from app.services.family import FamilyService
from app.services.plans import PlanService


def air_service(request: Request) -> AirService:
    service: AirService = request.app.state.air_service
    return service


def family_service(request: Request) -> FamilyService:
    service: FamilyService = request.app.state.family_service
    return service


def plan_service(request: Request) -> PlanService:
    service: PlanService = request.app.state.plan_service
    return service
