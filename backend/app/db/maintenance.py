"""App-wide clean-up for the daily maintenance job (the only queries not scoped to one user).

Each statement deletes rows that the app already treats as gone; running it daily keeps tables
small and also counts as database activity, so a free Supabase project is never paused.
"""

from app.db.family import FamilyRepo

CHAT_HOURS = 48
STORY_HOURS = 48
STORY_USAGE_DAYS = 7
CACHE_EXPIRED_DAYS = 7


def _count(status: str) -> int:
    return int(status.split()[-1]) if status.startswith("DELETE") else 0


class MaintenanceRepo(FamilyRepo):
    async def run(self) -> dict[str, int]:
        async with self._tx() as conn:
            chat = await conn.execute(
                "delete from public.chat_messages "
                "where created_at < now() - make_interval(hours => $1)",
                CHAT_HOURS,
            )
            stories = await conn.execute(
                "delete from public.plan_stories "
                "where created_at < now() - make_interval(hours => $1)",
                STORY_HOURS,
            )
            usage = await conn.execute(
                "delete from public.story_usage where day < current_date - $1::int",
                STORY_USAGE_DAYS,
            )
            cache = await conn.execute(
                "delete from public.cache where expires_at < now() - make_interval(days => $1)",
                CACHE_EXPIRED_DAYS,
            )
        return {
            "chat_messages": _count(chat),
            "plan_stories": _count(stories),
            "story_usage": _count(usage),
            "cache": _count(cache),
        }
