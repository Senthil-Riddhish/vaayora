-- 0004_llm_usage: how much of each AI model's free daily quota has been used.
-- Counts only (model name, day, requests, tokens): no prompts, answers or user data.
-- Backend-only like `cache`: RLS ON with NO policies and no API-role privileges, so Supabase's
-- public REST API can never read or write it.

create table if not exists public.llm_usage (
    model       text    not null,
    day         date    not null,
    requests    integer not null default 0 check (requests >= 0),
    tokens      integer not null default 0 check (tokens >= 0),
    updated_at  timestamptz not null default now(),
    primary key (model, day)
);

alter table public.llm_usage enable row level security;
revoke all on table public.llm_usage from anon, authenticated;
