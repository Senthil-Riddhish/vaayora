"""Shared FastAPI dependencies."""

from fastapi import Request

from app.services.air import AirService


def air_service(request: Request) -> AirService:
    service: AirService = request.app.state.air_service
    return service
