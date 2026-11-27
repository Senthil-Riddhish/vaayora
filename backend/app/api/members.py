"""Family members of the signed-in user. Health conditions are encrypted at rest."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response

from app.api.deps import family_service
from app.auth import User
from app.models.family import Member, MemberIn, MemberPatch
from app.services.family import FamilyService

router = APIRouter(prefix="/members", tags=["family"])

Service = Annotated[FamilyService, Depends(family_service)]


@router.get("")
async def list_members(user: User, service: Service) -> list[Member]:
    return await service.list_members(user.id)


@router.post("", status_code=201)
async def create_member(body: MemberIn, user: User, service: Service) -> Member:
    return await service.create_member(user.id, body)


@router.get("/{member_id}")
async def get_member(member_id: UUID, user: User, service: Service) -> Member:
    return await service.get_member(user.id, member_id)


@router.patch("/{member_id}")
async def update_member(member_id: UUID, body: MemberPatch, user: User, service: Service) -> Member:
    """Only the fields sent change. `conditions: []` removes stored health details."""
    return await service.update_member(user.id, member_id, body)


@router.delete("/{member_id}", status_code=204)
async def delete_member(member_id: UUID, user: User, service: Service) -> Response:
    await service.delete_member(user.id, member_id)
    return Response(status_code=204)
