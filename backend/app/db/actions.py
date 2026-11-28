"""Low-emission actions marked as done. Every query is scoped to the caller's user id."""

from datetime import date
from decimal import Decimal
from uuid import UUID

import asyncpg

from app.db.family import FamilyRepo, MemberNotFound
from app.errors import AppError


class AlreadyDone(AppError):
    status_code = 409
    code = "already_done"


class ActionRepo(FamilyRepo):
    async def add_action(
        self,
        user_id: UUID,
        action_id: UUID,
        member_id: UUID,
        option: str,
        local_date: date,
        co2_kg: float,
    ) -> asyncpg.Record:
        async with self._tx() as conn:
            row: asyncpg.Record | None = await conn.fetchrow(
                """
                insert into public.actions (id, family_id, member_id, option, local_date, co2_kg)
                select $1, f.id, m.id, $4, $5, $6
                  from public.members m
                  join public.families f on f.id = m.family_id
                 where m.id = $3 and f.owner_user_id = $2
                on conflict (member_id, option, local_date) do nothing
                returning id, member_id, option, local_date, co2_kg
                """,
                action_id,
                user_id,
                member_id,
                option,
                local_date,
                Decimal(str(round(co2_kg, 3))),
            )
            if row is not None:
                return row
            owned = await conn.fetchval(
                "select 1 from public.members m join public.families f on f.id = m.family_id "
                "where m.id = $1 and f.owner_user_id = $2",
                member_id,
                user_id,
            )
        if owned is None:
            raise MemberNotFound("This family member was not found.")
        raise AlreadyDone("This was already marked as done today.")

    async def done_on(self, user_id: UUID, local_date: date) -> list[asyncpg.Record]:
        async with self._tx() as conn:
            rows: list[asyncpg.Record] = await conn.fetch(
                """
                select a.member_id, a.option
                  from public.actions a
                  join public.families f on f.id = a.family_id
                 where f.owner_user_id = $1 and a.local_date = $2
                """,
                user_id,
                local_date,
            )
            return rows

    async def totals(self, user_id: UUID, first: date, last: date) -> tuple[float, int]:
        """CO₂ saved and number of actions between two dates (inclusive)."""
        async with self._tx() as conn:
            row = await conn.fetchrow(
                """
                select coalesce(sum(a.co2_kg), 0) as co2_kg, count(*) as actions
                  from public.actions a
                  join public.families f on f.id = a.family_id
                 where f.owner_user_id = $1 and a.local_date between $2 and $3
                """,
                user_id,
                first,
                last,
            )
        if row is None:  # an aggregate always returns one row; keep mypy honest
            return 0.0, 0
        return float(row["co2_kg"]), int(row["actions"])
