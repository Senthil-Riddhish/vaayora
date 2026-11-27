"""Family service: consent rules, health-data encryption and account deletion.

Rules enforced here (not in the browser):
  * nothing is stored before the user agrees to the privacy terms (current version);
  * health conditions need the separate, optional health consent, and are encrypted;
  * withdrawing health consent deletes every stored health record;
  * "pregnant" is not accepted for children's age bands;
  * deleting the account removes every row first, then the Supabase login.
"""

import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import asyncpg
import httpx

from app.compute.grid import GridCell, to_cell
from app.crypto import HealthCipher, HealthStorageUnavailable
from app.db.family import FamilyRepo
from app.errors import AppError
from app.models.family import (
    CHILD_BANDS,
    CONSENT_VERSION,
    MAX_MEMBERS,
    Condition,
    Consent,
    ConsentIn,
    HomeLocation,
    Me,
    Member,
    MemberIn,
    MemberPatch,
    SettingsIn,
)
from app.tools import supabase_admin
from app.tools.base import DEFAULT_RETRY, RetryPolicy, ToolError

logger = logging.getLogger(__name__)


class ConditionNotApplicable(AppError):
    status_code = 422
    code = "condition_not_applicable"


class AccountDeletePartial(AppError):
    status_code = 502
    code = "account_delete_partial"


class AccountDeleteUnavailable(AppError):
    status_code = 503
    code = "account_delete_unavailable"


class IncompleteLocation(AppError):
    status_code = 422
    code = "validation_error"


def _cell_from_id(cell_id: str) -> GridCell:
    lat_index, lon_index = (int(part) for part in cell_id.split("_"))
    return GridCell(lat_index, lon_index)


def _check_conditions(age_band: str, conditions: Sequence[str]) -> None:
    if "pregnant" in conditions and age_band in CHILD_BANDS:
        raise ConditionNotApplicable("This option doesn't apply to this age group.")


@dataclass
class FamilyService:
    repo: FamilyRepo
    cipher: HealthCipher
    client: httpx.AsyncClient
    supabase_url: str | None
    service_key: str | None
    retry: RetryPolicy = DEFAULT_RETRY

    # ---- profile -----------------------------------------------------------------------

    async def me(self, user_id: UUID) -> Me:
        row = await self.repo.profile(user_id)
        if row is None:
            return Me(
                user_id=user_id,
                language="en",
                home=None,
                consent=None,
                member_count=0,
                onboarding_complete=False,
                consent_version=CONSENT_VERSION,
            )
        home = None
        if row.home_grid_cell:
            lat, lon = _cell_from_id(row.home_grid_cell).center
            home = HomeLocation(
                label=row.home_label, grid_cell=row.home_grid_cell, lat=lat, lon=lon
            )
        consent = Consent(
            version=row.consent_version,
            current_version=CONSENT_VERSION,
            given_at=row.consent_at,
            health=row.health_consent_at is not None,
            is_current=row.consent_version == CONSENT_VERSION,
        )
        return Me(
            user_id=user_id,
            language=row.language,  # DB constraint: en or hi
            home=home,
            consent=consent,
            member_count=row.member_count,
            onboarding_complete=consent.is_current and home is not None and row.member_count > 0,
            consent_version=CONSENT_VERSION,
        )

    async def give_consent(self, user_id: UUID, body: ConsentIn) -> Me:
        if body.health and not self.cipher.available:
            raise HealthStorageUnavailable("Health details can't be saved right now.")
        await self.repo.give_consent(user_id, CONSENT_VERSION, body.health)
        return await self.me(user_id)

    async def update_settings(self, user_id: UUID, body: SettingsIn) -> Me:
        if (body.lat is None) != (body.lon is None) or (
            body.home_label is not None and body.lat is None
        ):
            raise IncompleteLocation("Invalid input: lat and lon (and home_label) go together")
        home = None
        if body.lat is not None and body.lon is not None:
            # Only the ~11 km grid cell is stored, never the coordinates themselves.
            home = (body.home_label, to_cell(body.lat, body.lon).id)
        await self.repo.update_settings(user_id, body.language, home)
        return await self.me(user_id)

    # ---- members ------------------------------------------------------------------------

    def _to_member(self, row: asyncpg.Record) -> Member:
        enc = row["conditions_enc"]
        conditions: list[Any] = [] if enc is None else self.cipher.decrypt(row["id"], enc)
        return Member(
            id=row["id"],
            nickname=row["nickname"],
            age_band=row["age_band"],
            commute_mode=row["commute_mode"],
            commute_minutes=row["commute_minutes"],
            outdoor_minutes=row["outdoor_minutes"],
            mask_type=row["mask_type"],
            conditions=conditions,
            created_at=row["created_at"],
        )

    def _encrypt(self, member_id: UUID, conditions: list[Condition]) -> bytes:
        return self.cipher.encrypt(member_id, list(conditions))

    async def list_members(self, user_id: UUID) -> list[Member]:
        return [self._to_member(r) for r in await self.repo.list_members(user_id)]

    async def get_member(self, user_id: UUID, member_id: UUID) -> Member:
        return self._to_member(await self.repo.get_member(user_id, member_id))

    async def create_member(self, user_id: UUID, body: MemberIn) -> Member:
        _check_conditions(body.age_band, body.conditions)
        member_id = uuid.uuid4()
        enc = self._encrypt(member_id, body.conditions) if body.conditions else None
        fields = body.model_dump(exclude={"conditions"})
        row = await self.repo.create_member(user_id, member_id, fields, enc, MAX_MEMBERS)
        return self._to_member(row)

    async def update_member(self, user_id: UUID, member_id: UUID, body: MemberPatch) -> Member:
        def validate(row: asyncpg.Record) -> None:
            current = self._to_member(row)
            age_band = body.age_band or current.age_band
            conditions = current.conditions if body.conditions is None else body.conditions
            _check_conditions(age_band, conditions)

        enc = self._encrypt(member_id, body.conditions) if body.conditions else None
        fields = body.model_dump(exclude={"conditions"}, exclude_none=True)
        row = await self.repo.update_member(
            user_id,
            member_id,
            fields,
            enc,
            clear_conditions=body.conditions == [],
            validate=validate,
        )
        return self._to_member(row)

    async def delete_member(self, user_id: UUID, member_id: UUID) -> None:
        await self.repo.delete_member(user_id, member_id)

    # ---- account ------------------------------------------------------------------------

    async def delete_account(self, user_id: UUID) -> None:
        if not self.supabase_url or not self.service_key:
            raise AccountDeleteUnavailable("Account deletion isn't available right now.")
        await self.repo.delete_all(user_id)  # data first: gone even if the next step fails
        try:
            await supabase_admin.delete_user(
                self.client, self.supabase_url, self.service_key, user_id, self.retry
            )
        except ToolError as exc:
            logger.warning("login removal failed after data deletion: %s", exc.reason)
            raise AccountDeletePartial(
                "Your data was deleted, but your sign-in could not be removed. Please try again."
            ) from exc
