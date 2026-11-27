"""asyncpg connection pool for Supabase Postgres.

`statement_cache_size=0` keeps it safe behind Supabase's transaction pooler (pgBouncer),
which does not support prepared statements across transactions.
"""

import asyncpg

from app.config import Settings


async def create_pool(settings: Settings) -> asyncpg.Pool | None:
    if settings.database_url is None:
        return None
    return await asyncpg.create_pool(
        dsn=settings.database_url.get_secret_value(),
        min_size=0,
        max_size=5,
        statement_cache_size=0,
        command_timeout=5,
        timeout=10,
    )
