"""Apply SQL migrations in `app/db/migrations/` in order, once each.

Usage (from backend/):  python -m app.db.migrate          # apply pending
                        python -m app.db.migrate --dry-run  # list pending, change nothing
Applied files are recorded in `public.schema_migrations`. Never prints the database URL.
"""

import argparse
import asyncio
import sys
from pathlib import Path

import asyncpg

from app.config import get_settings

MIGRATIONS_DIR = Path(__file__).parent / "migrations"

BOOTSTRAP = """
create table if not exists public.schema_migrations (
    name        text primary key,
    applied_at  timestamptz not null default now()
);
alter table public.schema_migrations enable row level security;
revoke all on table public.schema_migrations from anon, authenticated;
"""


def migration_files() -> list[Path]:
    return sorted(MIGRATIONS_DIR.glob("[0-9][0-9][0-9][0-9]_*.sql"))


async def run(dry_run: bool) -> int:
    settings = get_settings()
    if settings.database_url is None:
        print("DATABASE_URL is not set.")
        return 1
    conn = await asyncpg.connect(
        dsn=settings.database_url.get_secret_value(), statement_cache_size=0, timeout=15
    )
    try:
        await conn.execute(BOOTSTRAP)
        applied = {r["name"] for r in await conn.fetch("select name from public.schema_migrations")}
        pending = [p for p in migration_files() if p.name not in applied]
        if not pending:
            print("No pending migrations.")
            return 0
        for path in pending:
            if dry_run:
                print(f"pending: {path.name}")
                continue
            async with conn.transaction():
                await conn.execute(path.read_text(encoding="utf-8"))
                await conn.execute(
                    "insert into public.schema_migrations (name) values ($1)", path.name
                )
            print(f"applied: {path.name}")
        return 0
    finally:
        await conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        code = asyncio.run(run(args.dry_run))
    except (asyncpg.PostgresError, OSError) as exc:
        print(f"Migration failed: {type(exc).__name__}")
        code = 1
    sys.exit(code)


if __name__ == "__main__":
    main()
