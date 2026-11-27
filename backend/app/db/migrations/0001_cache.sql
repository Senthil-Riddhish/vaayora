-- 0001_cache: API response cache (AQI, forecasts, geocoding).
-- Holds only public air-quality data keyed by grid cell or search text; no personal data.
-- RLS is ON with NO policies: Supabase's public REST API (anon key) can never read or write
-- this table. Only the backend's direct database connection (table owner) can.

create table if not exists public.cache (
    key         text primary key,
    value       jsonb       not null,
    expires_at  timestamptz not null,
    updated_at  timestamptz not null default now()
);

create index if not exists cache_expires_at_idx on public.cache (expires_at);

alter table public.cache enable row level security;
revoke all on table public.cache from anon, authenticated;
