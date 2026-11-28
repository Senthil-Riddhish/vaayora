"""Signed-in user's profile, consent, settings and account deletion. All routes need a login."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.api.deps import family_service
from app.auth import User
from app.errors import AppError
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


class ReauthRequired(AppError):
    status_code = 403
    code = "reauth_required"


REAUTH_WINDOW_S = 300


@router.delete("", status_code=204)
async def delete_me(user: User, service: Service) -> Response:
    """Delete every stored row for this user, then the login itself. Needs a fresh sign-in
    (password entered again within the last 5 minutes). This makes deleting from a device that
    was merely left signed in harder; it is not a hard barrier against someone who can also
    change the password from that session (see README, Supabase settings)."""
    if not user.recently_authenticated(REAUTH_WINDOW_S):
        raise ReauthRequired("Please enter your password again to delete your account.")
    await service.delete_account(user.id)
    return Response(status_code=204)
