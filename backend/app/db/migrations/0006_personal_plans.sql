-- 0006_personal_plans: each person's usual day, the family's purifier, the AI-explanations
-- setting, and saved AI explanations for plan pages.
--
-- Privacy
--   * A routine is a short list of kinds and whole local hours (no places, no exact times).
--     It is not health data and stays in plain text like the other member fields.
--   * The two new yes/no health answers (reliever inhaler, breathless easily) are NOT columns:
--     they live inside member_health.conditions_enc (application-level ciphertext), so they are
--     deleted with the rest of the health details.
--   * plan_stories holds AI-written text that can mention health details: ciphertext only,
--     tied to a member (cascade), deleted after 48 hours (clean-up at start-up and at most
--     hourly while stories are requested; the daily job also runs it), when that member's health
--     details change, when health details or AI explanations are turned off.
--   * story_usage counts AI calls per user per day (a cap protects the shared free quota).

alter table public.members
    add column if not exists routine jsonb not null default '[]'::jsonb,
    add column if not exists sleeps_in_purifier_room boolean not null default false;

alter table public.members drop constraint if exists members_routine_shape;
alter table public.members add constraint members_routine_shape
    check (jsonb_typeof(routine) = 'array' and jsonb_array_length(routine) <= 6);

alter table public.profiles
    add column if not exists purifier_cadr_m3h real,
    add column if not exists purifier_room_m2 real,
    add column if not exists ai_explanations boolean not null default true;

alter table public.profiles drop constraint if exists profiles_purifier_values;
alter table public.profiles add constraint profiles_purifier_values check (
    (purifier_cadr_m3h is null and purifier_room_m2 is null)
    or (purifier_cadr_m3h between 10 and 3000 and purifier_room_m2 between 3 and 200)
);

create table if not exists public.plan_stories (
    member_id   uuid not null references public.members (id) on delete cascade,
    user_id     uuid not null references auth.users (id) on delete cascade,
    day         date not null,
    language    text not null check (language in ('en', 'hi')),
    plan_hash   text not null check (char_length(plan_hash) between 16 and 128),
    story_enc   bytea not null,
    created_at  timestamptz not null default now(),
    primary key (member_id, day, language)
);

create index if not exists plan_stories_user_idx on public.plan_stories (user_id);
create index if not exists plan_stories_created_idx on public.plan_stories (created_at);

revoke all on table public.plan_stories from anon, authenticated;
alter table public.plan_stories enable row level security;

drop policy if exists plan_stories_owner on public.plan_stories;
create policy plan_stories_owner on public.plan_stories
    for all to authenticated
    using (user_id = (select auth.uid()))
    with check (user_id = (select auth.uid()));

create table if not exists public.story_usage (
    user_id  uuid not null references auth.users (id) on delete cascade,
    day      date not null,
    calls    integer not null default 0 check (calls >= 0),
    primary key (user_id, day)
);

revoke all on table public.story_usage from anon, authenticated;
alter table public.story_usage enable row level security;

drop policy if exists story_usage_owner on public.story_usage;
create policy story_usage_owner on public.story_usage
    for all to authenticated
    using (user_id = (select auth.uid()))
    with check (user_id = (select auth.uid()));
