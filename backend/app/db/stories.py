"""Saved AI explanations for plan pages (ciphertext only; see migration 0006). Every query is
scoped to the caller's user id, except the global clean-up of expired rows."""

from datetime import date, datetime
from uuid import UUID

from app.db.family import FamilyRepo

EXPIRE_AFTER_HOURS = 48


class StoryRepo(FamilyRepo):
    async def member_version(self, user_id: UUID, member_id: UUID) -> datetime | None:
        """The member row's last change (any edit, health included), read before writing."""
        async with self._tx() as conn:
            value: datetime | None = await conn.fetchval(
                """
                select m.updated_at from public.members m
                  join public.families f on f.id = m.family_id
                 where f.owner_user_id = $1 and m.id = $2
                """,
                user_id,
                member_id,
            )
        return value

    async def take_call(self, user_id: UUID, day: date, cap: int) -> bool:
        """Count one AI call for today; False (and nothing counted) once the cap is reached."""
        async with self._tx() as conn:
            calls = await conn.fetchval(
                """
                insert into public.story_usage (user_id, day, calls) values ($1, $2, 1)
                on conflict (user_id, day) do update
                   set calls = public.story_usage.calls + 1
                 where public.story_usage.calls < $3
                returning calls
                """,
                user_id,
                day,
                cap,
            )
        return calls is not None

    async def get(
        self, user_id: UUID, member_id: UUID, day: date, language: str
    ) -> tuple[str, bytes] | None:
        async with self._tx() as conn:
            row = await conn.fetchrow(
                """
                select plan_hash, story_enc from public.plan_stories
                 where user_id = $1 and member_id = $2 and day = $3 and language = $4
                   and created_at > now() - make_interval(hours => $5)
                """,
                user_id,
                member_id,
                day,
                language,
                EXPIRE_AFTER_HOURS,
            )
        return None if row is None else (row["plan_hash"], bytes(row["story_enc"]))

    async def put(
        self,
        user_id: UUID,
        member_id: UUID,
        day: date,
        language: str,
        plan_hash: str,
        story_enc: bytes,
        *,
        member_version: datetime | None,
        uses_health: bool,
    ) -> bool:
        """Save (or replace) the story, only for the caller's own member. Old rows are removed
        by `delete_expired` (and with health details, the member or the account)."""
        # Saved only if nothing changed while the AI was writing: the member is unchanged, AI
        # explanations are still on and, when health details were used, health consent stands.
        async with self._tx() as conn:
            status: str = await conn.execute(
                """
                insert into public.plan_stories
                    (member_id, user_id, day, language, plan_hash, story_enc)
                select m.id, $1, $3, $4, $5, $6
                  from public.members m
                  join public.families f on f.id = m.family_id
                  join public.profiles p on p.user_id = f.owner_user_id
                 where f.owner_user_id = $1 and m.id = $2
                   and m.updated_at is not distinct from $7
                   and p.ai_explanations
                   and (not $8 or p.health_consent_at is not null)
                on conflict (member_id, day, language) do update
                   set plan_hash = excluded.plan_hash, story_enc = excluded.story_enc,
                       created_at = now()
                """,
                user_id,
                member_id,
                day,
                language,
                plan_hash,
                story_enc,
                member_version,
                uses_health,
            )
        return status.endswith(" 1")

    async def delete_expired(self) -> int:
        """Safety net for users who never come back: anything older than 48 hours."""
        async with self._tx() as conn:
            status: str = await conn.execute(
                "delete from public.plan_stories "
                "where created_at < now() - make_interval(hours => $1)",
                EXPIRE_AFTER_HOURS,
            )
        return int(status.split()[-1]) if status.startswith("DELETE") else 0
