"""Signed-in user's profile, consent, settings and account deletion. All routes need a login."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.api.deps import family_service
from app.auth import User
from app.models.family import ConsentIn, Me, SettingsIn
from app.services.family import FamilyService

router = APIRouter(prefix="/me", tags=["account"])

Service = Annotated[FamilyService, Depends(family_service)]


@router.get("")
async def get_me(user: User, service: Service) -> Me:
    """Profile, consent status and onboarding progress."""
    return await service.me(user.id)


@router.put("/consent")
async def put_consent(body: ConsentIn, user: User, service: Service) -> Me:
    """Agree to the current privacy terms; `health: false` deletes any stored health details."""
    return await service.give_consent(user.id, body)


@router.put("/settings")
async def put_settings(body: SettingsIn, user: User, service: Service) -> Me:
    """Language and home area. Coordinates are reduced to a ~11 km grid cell before storage."""
    return await service.update_settings(user.id, body)


@router.delete("", status_code=204)
async def delete_me(user: User, service: Service) -> Response:
    """Delete every stored row for this user, then the login itself."""
    await service.delete_account(user.id)
    return Response(status_code=204)
