"""Helpers for login and database tests.

* Tokens are signed with a throwaway EC key; its public half is served as the project's JWKS
  through respx, exactly like Supabase does.
* Database tests need a disposable Postgres: set TEST_DATABASE_URL (CI starts a service
  container; locally e.g. `docker run --rm -p 54329:5432 -e POSTGRES_PASSWORD=test postgres:17`).
  The schema is rebuilt from our migrations, with small stand-ins for Supabase's `auth` schema
  and roles. NEVER point this at a real project: it drops the public schema.
"""

import json
import os
import time
import uuid
from pathlib import Path
from typing import Any

import jwt
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.asymmetric import ec

SUPABASE_URL = "https://test-project.supabase.co"
ISSUER = f"{SUPABASE_URL}/auth/v1"
JWKS_URL = f"{ISSUER}/.well-known/jwks.json"
KID = "test-key-1"
HEALTH_KEY = Fernet.generate_key().decode()
SERVICE_KEY = "sb_secret_test_service_key_value"

_PRIVATE_KEY = ec.generate_private_key(ec.SECP256R1())


def jwks(kid: str = KID) -> dict[str, Any]:
    public = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(_PRIVATE_KEY.public_key()))
    return {"keys": [{**public, "kid": kid, "alg": "ES256", "use": "sig"}]}


def make_token(
    sub: uuid.UUID | str,
    /,
    *,
    kid: str = KID,
    key: Any = None,
    alg: str = "ES256",
    **claims: Any,
) -> str:
    now = int(time.time())
    payload = {
        "sub": str(sub),
        "aud": "authenticated",
        "iss": ISSUER,
        "role": "authenticated",
        "iat": now,
        "exp": now + 3600,
        **claims,
    }
    payload = {k: v for k, v in payload.items() if v is not None}
    return jwt.encode(payload, key or _PRIVATE_KEY, algorithm=alg, headers={"kid": kid})


def auth(user_id: uuid.UUID, *, signed_in_seconds_ago: int | None = 10) -> dict[str, str]:
    """A bearer header like Supabase's: `amr` records when the password was last entered
    (None: no amr claim at all)."""
    amr = (
        None
        if signed_in_seconds_ago is None
        else [{"method": "password", "timestamp": int(time.time()) - signed_in_seconds_ago}]
    )
    return {"Authorization": f"Bearer {make_token(user_id, amr=amr)}"}


TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
MIGRATIONS = Path(__file__).resolve().parents[1] / "app" / "db" / "migrations"

SUPABASE_SHIM = """
drop schema if exists public cascade;
drop schema if exists auth cascade;
create schema public;
create schema auth;
create table auth.users (id uuid primary key);
create function auth.uid() returns uuid language sql stable
    as $$ select nullif(current_setting('request.jwt.claim.sub', true), '')::uuid $$;
do $$ begin
    if not exists (select from pg_roles where rolname = 'anon') then create role anon; end if;
    if not exists (select from pg_roles where rolname = 'authenticated')
        then create role authenticated; end if;
end $$;
grant usage on schema public, auth to anon, authenticated;
grant execute on function auth.uid() to anon, authenticated;
-- What Supabase does: every new object in public is fully open to the API roles by default.
alter default privileges in schema public grant all on tables to anon, authenticated;
alter default privileges in schema public grant all on sequences to anon, authenticated;
alter default privileges in schema public grant all on functions to anon, authenticated;
"""


def schema_sql() -> str:
    files = sorted(MIGRATIONS.glob("[0-9][0-9][0-9][0-9]_*.sql"))
    return SUPABASE_SHIM + "\n".join(p.read_text(encoding="utf-8") for p in files)
