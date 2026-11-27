-- 0002_family: profiles, families, members and (encrypted) member health.
--
-- Access model
--   * Only the backend reads/writes these tables, over its direct database connection, and every
--     query it runs is scoped to the signed-in user's id (taken from a verified Supabase JWT).
--   * Supabase's public REST API (anon / authenticated keys) gets NO table privileges, so the
--     browser can never bypass the backend's validation and encryption.
--   * RLS is ON with owner-only policies as a second line of defence: if privileges are ever
--     granted by mistake, a user still sees only their own rows.
--   * Every row hangs off auth.users with ON DELETE CASCADE: deleting the login deletes it all.
--
-- Privacy
--   * Home location is a 0.1 degree grid cell (about 11 km) plus a place label, never an address
--     or exact coordinates.
--   * Members carry a nickname and an age band only (no full name, no birth date).
--   * Health conditions live in member_health, apart from names, as application-level
--     ciphertext (Fernet). The database never sees them in plain text.

create table if not exists public.profiles (
    user_id            uuid primary key references auth.users (id) on delete cascade,
    home_label         text check (char_length(home_label) between 1 and 120),
    home_grid_cell     text check (home_grid_cell ~ '^-?[0-9]{1,3}_-?[0-9]{1,4}$'),
    language           text not null default 'en' check (language in ('en', 'hi')),
    consent_version    text not null check (char_length(consent_version) between 1 and 32),
    consent_at         timestamptz not null default now(),
    health_consent_at  timestamptz,
    created_at         timestamptz not null default now(),
    updated_at         timestamptz not null default now(),
    -- A label needs an area; an area may have no label ("near you", chosen by GPS).
    check (home_label is null or home_grid_cell is not null)
);

create table if not exists public.families (
    id             uuid primary key default gen_random_uuid(),
    owner_user_id  uuid not null unique references auth.users (id) on delete cascade,
    created_at     timestamptz not null default now()
);

create table if not exists public.members (
    id               uuid primary key default gen_random_uuid(),
    family_id        uuid not null references public.families (id) on delete cascade,
    nickname         text not null check (char_length(nickname) between 1 and 30),
    age_band         text not null
                     check (age_band in ('0_5', '6_12', '13_17', '18_59', '60_plus')),
    commute_mode     text not null default 'none'
                     check (commute_mode in
                       ('walk', 'cycle', 'bus', 'metro', 'car', 'two_wheeler', 'none')),
    -- Daily travel time (commute_mode) and other time outside are kept apart: exposure
    -- inside a bus, car or metro differs from walking or a two-wheeler.
    commute_minutes  integer not null default 0 check (commute_minutes between 0 and 600),
    outdoor_minutes  integer not null default 0 check (outdoor_minutes between 0 and 1440),
    mask_type        text not null default 'none'
                     check (mask_type in ('none', 'cloth', 'surgical', 'n95')),
    created_at       timestamptz not null default now(),
    updated_at       timestamptz not null default now()
);

create index if not exists members_family_id_idx on public.members (family_id);

create table if not exists public.member_health (
    member_id       uuid primary key references public.members (id) on delete cascade,
    conditions_enc  bytea not null,
    updated_at      timestamptz not null default now()
);

-- No direct access from Supabase's public API.
revoke all on table public.profiles, public.families, public.members, public.member_health
    from anon, authenticated;

-- Supabase grants anon/authenticated full rights on every NEW table, sequence and function in
-- public by default. All data here goes through the backend, so switch that default off for
-- objects this role creates from now on (a forgotten revoke in a later migration can then never
-- open a table to the public API). Existing grants are unchanged by these statements.
alter default privileges in schema public revoke all on tables from anon, authenticated;
alter default privileges in schema public revoke all on sequences from anon, authenticated;
alter default privileges in schema public revoke all on functions from anon, authenticated;

alter table public.profiles      enable row level security;
alter table public.families      enable row level security;
alter table public.members       enable row level security;
alter table public.member_health enable row level security;

-- Second line of defence (inactive while the privileges above stay revoked).
create policy profiles_owner on public.profiles
    for all to authenticated
    using (user_id = (select auth.uid()))
    with check (user_id = (select auth.uid()));

create policy families_owner on public.families
    for all to authenticated
    using (owner_user_id = (select auth.uid()))
    with check (owner_user_id = (select auth.uid()));

create policy members_owner on public.members
    for all to authenticated
    using (family_id in (select id from public.families where owner_user_id = (select auth.uid())))
    with check (
        family_id in (select id from public.families where owner_user_id = (select auth.uid()))
    );

create policy member_health_owner on public.member_health
    for all to authenticated
    using (member_id in (
        select m.id from public.members m
        join public.families f on f.id = m.family_id
        where f.owner_user_id = (select auth.uid())
    ))
    with check (member_id in (
        select m.id from public.members m
        join public.families f on f.id = m.family_id
        where f.owner_user_id = (select auth.uid())
    ));
