"""Today's saved chat (ciphertext only; see migration 0005). Every query is scoped to the
caller's user id, except the global clean-up of expired messages."""

from datetime import date
from uuid import UUID

import asyncpg

from app.db.family import FamilyRepo

MAX_MESSAGES_PER_DAY = 200
EXPIRE_AFTER_HOURS = 48
LOCK_NAMESPACE = 5005  # advisory-lock key space for chat saves (two-key form)


class ChatRepo(FamilyRepo):
    async def add_messages(
        self,
        user_id: UUID,
        local_date: date,
        rows: list[tuple[UUID, str, str, bytes]],
    ) -> bool:
        """Save (id, role, language, ciphertext) rows; False when today's cap is reached."""
        async with self._tx() as conn:
            # Serialise one user's saves so the cap can't be overshot by parallel requests.
            await conn.execute(
                "select pg_advisory_xact_lock($1, hashtext($2))", LOCK_NAMESPACE, str(user_id)
            )
            count = await conn.fetchval(
                "select count(*) from public.chat_messages where user_id = $1 and local_date = $2",
                user_id,
                local_date,
            )
            if int(count) + len(rows) > MAX_MESSAGES_PER_DAY:
                return False
            await conn.executemany(
                """
                insert into public.chat_messages (id, user_id, local_date, role, language, body_enc)
                values ($1, $2, $3, $4, $5, $6)
                """,
                [(i, user_id, local_date, role, lang, body) for i, role, lang, body in rows],
            )
        return True

    async def messages_on(self, user_id: UUID, local_date: date) -> list[asyncpg.Record]:
        async with self._tx() as conn:
            rows: list[asyncpg.Record] = await conn.fetch(
                """
                select id, role, language, body_enc, created_at
                  from public.chat_messages
                 where user_id = $1 and local_date = $2
                   and created_at > now() - make_interval(hours => $3)
                 order by created_at, id
                """,
                user_id,
                local_date,
                EXPIRE_AFTER_HOURS,
            )
            return rows

    async def delete_all_for(self, user_id: UUID) -> None:
        """ "Clear chat": everything saved for the user (history is today-only anyway)."""
        async with self._tx() as conn:
            await conn.execute("delete from public.chat_messages where user_id = $1", user_id)

    async def delete_before(self, user_id: UUID, local_date: date) -> None:
        """Earlier days are gone as soon as the user comes back on a new day."""
        async with self._tx() as conn:
            await conn.execute(
                "delete from public.chat_messages where user_id = $1 and local_date < $2",
                user_id,
                local_date,
            )

    async def delete_expired(self) -> int:
        """Safety net for users who never come back: anything older than 48 hours."""
        async with self._tx() as conn:
            status: str = await conn.execute(
                "delete from public.chat_messages "
                "where created_at < now() - make_interval(hours => $1)",
                EXPIRE_AFTER_HOURS,
            )
        return int(status.split()[-1]) if status.startswith("DELETE") else 0
