-- 0005_chat_messages: today's chat for signed-in users, deleted automatically the next day.
--
-- Same access model as 0002/0003: only the backend reads/writes, every query scoped to the
-- signed-in user; no privileges for Supabase's public API roles; RLS owner policy as a second
-- line of defence; rows cascade from the login (deleting the account deletes the chat).
--
-- Privacy: messages can mention symptoms or conditions, so the text (and the saved answer) is
-- application-level ciphertext (Fernet, bound to the user id), like member health details.
-- Retention: the backend deletes a user's earlier days on every chat request and, hourly,
-- anything older than 48 hours for everyone.

create table if not exists public.chat_messages (
    id          uuid primary key,
    user_id     uuid not null references auth.users (id) on delete cascade,
    local_date  date not null,
    role        text not null check (role in ('user', 'assistant')),
    language    text not null check (language in ('en', 'hi')),
    body_enc    bytea not null,
    -- clock_timestamp(): each row its own time, so a question sorts before its answer even
    -- when both are saved in one transaction.
    created_at  timestamptz not null default clock_timestamp()
);

create index if not exists chat_messages_user_day_idx
    on public.chat_messages (user_id, local_date, created_at);
create index if not exists chat_messages_created_at_idx on public.chat_messages (created_at);

revoke all on table public.chat_messages from anon, authenticated;

alter table public.chat_messages enable row level security;

create policy chat_messages_owner on public.chat_messages
    for all to authenticated
    using (user_id = (select auth.uid()))
    with check (user_id = (select auth.uid()));
