"""Profile / family / member storage. Every query is scoped to the caller's user id.

The backend connects as the table owner (RLS does not apply to it), so scoping here is the
primary access control: no method takes a member or family id without also taking the user id.
Health data arrives and leaves as ciphertext; this module never sees plaintext.
"""

import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import asyncpg

from app.errors import AppError

logger = logging.getLogger(__name__)


class DatabaseUnavailable(AppError):
    status_code = 503
    code = "database_unavailable"


class ConsentRequired(AppError):
    status_code = 403
    code = "consent_required"


class HealthConsentRequired(AppError):
    status_code = 403
    code = "health_consent_required"


class MemberLimitReached(AppError):
    status_code = 409
    code = "member_limit"


class MemberNotFound(AppError):
    status_code = 404
    code = "member_not_found"


class AccountGone(AppError):
    status_code = 401
    code = "unauthorized"


@dataclass(frozen=True)
class ProfileRow:
    language: str
    home_label: str | None
    home_grid_cell: str | None
    consent_version: str
    consent_at: Any
    health_consent_at: Any
    member_count: int


MEMBER_COLUMNS = (
    "m.id, m.nickname, m.age_band, m.commute_mode, m.commute_minutes, m.outdoor_minutes, "
    "m.mask_type, "
    "m.created_at, h.conditions_enc"
)
EDITABLE = (
    "nickname",
    "age_band",
    "commute_mode",
    "commute_minutes",
    "outdoor_minutes",
    "mask_type",
)


class FamilyRepo:
    def __init__(self, pool: asyncpg.Pool | None) -> None:
        self._pool = pool

    @asynccontextmanager
    async def _tx(self) -> AsyncIterator[asyncpg.Connection]:
        if self._pool is None:
            raise DatabaseUnavailable("Your family data can't be reached right now.")
        try:
            async with self._pool.acquire() as conn, conn.transaction():
                yield conn
        except asyncpg.ForeignKeyViolationError as exc:
            # The auth user no longer exists (account deleted while a token was still valid).
            raise AccountGone("Please sign in again.") from exc
        except (asyncpg.PostgresError, asyncpg.InterfaceError, OSError, TimeoutError) as exc:
            logger.warning("family database error: %s", type(exc).__name__)
            raise DatabaseUnavailable("Your family data can't be reached right now.") from exc

    # ---- profile & consent -------------------------------------------------------------

    async def profile(self, user_id: UUID) -> ProfileRow | None:
        async with self._tx() as conn:
            row = await conn.fetchrow(
                """
                select p.language, p.home_label, p.home_grid_cell, p.consent_version,
                       p.consent_at, p.health_consent_at,
                       (select count(*) from public.members m
                          join public.families f on f.id = m.family_id
                         where f.owner_user_id = p.user_id) as member_count
                  from public.profiles p where p.user_id = $1
                """,
                user_id,
            )
        return None if row is None else ProfileRow(**dict(row))

    async def give_consent(self, user_id: UUID, version: str, health: bool) -> None:
        """Record consent; turning health consent off deletes every stored health record."""
        async with self._tx() as conn:
            # Same lock order as member writes (family, then profile): waits for them to finish.
            await conn.execute(
                "select 1 from public.families f join public.profiles p "
                "on p.user_id = f.owner_user_id where f.owner_user_id = $1 for update of f, p",
                user_id,
            )
            await conn.execute(
                """
                insert into public.profiles (user_id, consent_version, consent_at,
                                             health_consent_at)
                values ($1, $2, now(), case when $3 then now() end)
                on conflict (user_id) do update
                   set consent_version = excluded.consent_version,
                       consent_at = now(),
                       health_consent_at = case
                           when $3 then coalesce(public.profiles.health_consent_at, now())
                       end,
                       updated_at = now()
                """,
                user_id,
                version,
                health,
            )
            await conn.execute(
                "insert into public.families (owner_user_id) values ($1) "
                "on conflict (owner_user_id) do nothing",
                user_id,
            )
            if not health:
                await self._delete_health(conn, user_id)

    @staticmethod
    async def _delete_health(conn: asyncpg.Connection, user_id: UUID) -> None:
        # Saved chat can quote health details: it goes with them.
        await conn.execute("delete from public.chat_messages where user_id = $1", user_id)
        await conn.execute(
            """
            delete from public.member_health h using public.members m, public.families f
             where h.member_id = m.id and m.family_id = f.id and f.owner_user_id = $1
            """,
            user_id,
        )

    async def update_settings(
        self, user_id: UUID, language: str | None, home: tuple[str | None, str] | None
    ) -> None:
        """`home` is (label or None, grid cell) and replaces both; None leaves them as they are."""
        async with self._tx() as conn:
            status = await conn.execute(
                """
                update public.profiles
                   set language = coalesce($2, language),
                       home_label = case when $5 then $3 else home_label end,
                       home_grid_cell = case when $5 then $4 else home_grid_cell end,
                       updated_at = now()
                 where user_id = $1
                """,
                user_id,
                language,
                home[0] if home else None,
                home[1] if home else None,
                home is not None,
            )
        if status.endswith(" 0"):
            raise ConsentRequired("Please agree to the privacy terms first.")

    # ---- members ------------------------------------------------------------------------

    @staticmethod
    async def _family_for_update(conn: asyncpg.Connection, user_id: UUID) -> tuple[UUID, bool]:
        """Lock the caller's family and profile rows; return (family id, has health consent).

        Locking the profile makes a concurrent consent change wait, so health data can never be
        written just after health consent was withdrawn.
        """
        row = await conn.fetchrow(
            """
            select f.id, p.health_consent_at is not null as health
              from public.families f join public.profiles p on p.user_id = f.owner_user_id
             where f.owner_user_id = $1
               for update of f, p
            """,
            user_id,
        )
        if row is None:
            raise ConsentRequired("Please agree to the privacy terms first.")
        return row["id"], row["health"]

    async def list_members(self, user_id: UUID) -> list[asyncpg.Record]:
        async with self._tx() as conn:
            rows: list[asyncpg.Record] = await conn.fetch(
                f"""
                select {MEMBER_COLUMNS}
                  from public.members m
                  join public.families f on f.id = m.family_id
                  left join public.member_health h on h.member_id = m.id
                 where f.owner_user_id = $1
                 order by m.created_at, m.id
                """,  # noqa: S608 (constant column list, values are parameters)
                user_id,
            )
            return rows

    async def _fetch_member(
        self, conn: asyncpg.Connection, user_id: UUID, member_id: UUID
    ) -> asyncpg.Record:
        row: asyncpg.Record | None = await conn.fetchrow(
            f"""
            select {MEMBER_COLUMNS}
              from public.members m
              join public.families f on f.id = m.family_id
              left join public.member_health h on h.member_id = m.id
             where f.owner_user_id = $1 and m.id = $2
            """,  # noqa: S608 (constant column list, values are parameters)
            user_id,
            member_id,
        )
        if row is None:
            raise MemberNotFound("This family member was not found.")
        return row

    async def create_member(
        self,
        user_id: UUID,
        member_id: UUID,
        fields: dict[str, Any],
        conditions_enc: bytes | None,
        max_members: int,
    ) -> asyncpg.Record:
        async with self._tx() as conn:
            family_id, health = await self._family_for_update(conn, user_id)
            if conditions_enc is not None and not health:
                raise HealthConsentRequired("Health details need your consent first.")
            count = await conn.fetchval(
                "select count(*) from public.members where family_id = $1", family_id
            )
            if count >= max_members:
                raise MemberLimitReached(f"A family can have up to {max_members} members.")
            await conn.execute(
                """
                insert into public.members
                    (id, family_id, nickname, age_band, commute_mode, commute_minutes,
                     outdoor_minutes, mask_type)
                values ($1, $2, $3, $4, $5, $6, $7, $8)
                """,
                member_id,
                family_id,
                *(fields[name] for name in EDITABLE),
            )
            if conditions_enc is not None:
                await conn.execute(
                    "insert into public.member_health (member_id, conditions_enc) values ($1, $2)",
                    member_id,
                    conditions_enc,
                )
            return await self._fetch_member(conn, user_id, member_id)

    async def get_member(self, user_id: UUID, member_id: UUID) -> asyncpg.Record:
        async with self._tx() as conn:
            return await self._fetch_member(conn, user_id, member_id)

    async def update_member(
        self,
        user_id: UUID,
        member_id: UUID,
        fields: dict[str, Any],
        conditions_enc: bytes | None,
        clear_conditions: bool,
        validate: Callable[[asyncpg.Record], None],
    ) -> asyncpg.Record:
        """`conditions_enc` replaces health data; `clear_conditions` removes it. `validate` sees
        the current row under the family lock, so concurrent edits can't combine into an
        invalid member."""
        async with self._tx() as conn:
            _, health = await self._family_for_update(conn, user_id)
            validate(await self._fetch_member(conn, user_id, member_id))
            if conditions_enc is not None and not health:
                raise HealthConsentRequired("Health details need your consent first.")
            updates = {k: v for k, v in fields.items() if k in EDITABLE}
            if updates:
                assignments = ", ".join(f"{name} = ${i}" for i, name in enumerate(updates, 2))
                await conn.execute(
                    f"update public.members set {assignments}, updated_at = now() "  # noqa: S608
                    f"where id = $1",
                    member_id,
                    *updates.values(),
                )
            if conditions_enc is not None:
                await conn.execute(
                    """
                    insert into public.member_health (member_id, conditions_enc) values ($1, $2)
                    on conflict (member_id) do update
                       set conditions_enc = excluded.conditions_enc, updated_at = now()
                    """,
                    member_id,
                    conditions_enc,
                )
            elif clear_conditions:
                await conn.execute(
                    "delete from public.member_health where member_id = $1", member_id
                )
            return await self._fetch_member(conn, user_id, member_id)

    async def delete_member(self, user_id: UUID, member_id: UUID) -> None:
        async with self._tx() as conn:
            status = await conn.execute(
                """
                delete from public.members m using public.families f
                 where m.family_id = f.id and f.owner_user_id = $1 and m.id = $2
                """,
                user_id,
                member_id,
            )
            if not status.endswith(" 0"):
                # Saved chat may mention the removed person: today's chat goes too.
                await conn.execute("delete from public.chat_messages where user_id = $1", user_id)
        if status.endswith(" 0"):
            raise MemberNotFound("This family member was not found.")

    # ---- account ------------------------------------------------------------------------

    async def delete_all(self, user_id: UUID) -> None:
        """Remove every row belonging to the user (members, health and actions cascade from
        families; saved chat is removed explicitly)."""
        async with self._tx() as conn:
            await conn.execute("delete from public.families where owner_user_id = $1", user_id)
            await conn.execute("delete from public.profiles where user_id = $1", user_id)
            await conn.execute("delete from public.chat_messages where user_id = $1", user_id)
