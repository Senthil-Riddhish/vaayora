-- 0003_actions: low-emission actions a family marked as done ("Mark as done" on Impact).
--
-- Same access model as 0002: only the backend reads/writes, every query scoped to the signed-in
-- user; no privileges for Supabase's public API roles; RLS owner policy as a second line of
-- defence; rows cascade from the member (and so from the family and the login).
-- The saving is computed by the backend from the member's profile, never sent by the browser.

-- Lets actions reference (member, family) together, so a row can never pair a member with
-- another family's id (the database enforces it, not only the backend's query).
alter table public.members
    add constraint members_id_family_unique unique (id, family_id);

create table if not exists public.actions (
    id          uuid primary key,
    family_id   uuid not null references public.families (id) on delete cascade,
    member_id   uuid not null,
    option      text not null
                check (option in
                  ('to_metro', 'to_bus', 'carpool', 'walk_or_cycle', 'work_from_home')),
    local_date  date not null,
    co2_kg      numeric(8, 3) not null check (co2_kg >= 0 and co2_kg <= 1000),
    created_at  timestamptz not null default now(),
    unique (member_id, option, local_date),
    foreign key (member_id, family_id)
        references public.members (id, family_id) on delete cascade
);

create index if not exists actions_family_date_idx on public.actions (family_id, local_date);

revoke all on table public.actions from anon, authenticated;

alter table public.actions enable row level security;

create policy actions_owner on public.actions
    for all to authenticated
    using (family_id in (select id from public.families where owner_user_id = (select auth.uid())))
    with check (
        family_id in (select id from public.families where owner_user_id = (select auth.uid()))
    );
