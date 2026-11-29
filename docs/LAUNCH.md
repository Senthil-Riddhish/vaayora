# Launch runbook: free hosting

Vaayora runs on free tiers only:

| Part | Where | Notes |
|---|---|---|
| Backend API | Render free web service `vaayora-api`, Singapore | Sleeps after 15 min idle; first request takes about 1 min |
| Frontend | Vercel (Hobby), project root `frontend/` | `frontend/vercel.json`: SPA rewrites, CSP and security headers |
| Database + auth | Supabase free project (Session pooler) | Kept active by the daily job |
| Daily job | GitHub Actions `.github/workflows/daily.yml`, 08:00 IST | Calls `POST /internal/daily` with `X-Job-Token` |
| Uptime | UptimeRobot, `GET /health` every 5 min | Optional; see "Free hours" below |

Secrets go from `.env` straight to each provider through `scripts/deploy/`. The scripts print
variable names only, never values.

## 1. One-time setup

1. `RENDER_API_KEY` in `.env` (render.com → Account Settings → API Keys).
2. `npx vercel login`.
3. `gh auth login`.
4. Generate `DAILY_JOB_TOKEN` into `.env`:
   `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`.
5. Render needs read access to the private GitHub repo. Connect it under Render → Account
   Settings → Git, GitHub.

## 2. Deploy

```bash
python3 -I scripts/deploy/render.py create                  # service, no secrets
cd frontend && npx vercel link --yes --project vaayora && cd ..
python3 -I scripts/deploy/render.py env https://<vercel-domain>   # backend secrets + CORS origin
python3 -I scripts/deploy/publish_secrets.py vercel https://vaayora-api.onrender.com
python3 -I scripts/deploy/publish_secrets.py github https://vaayora-api.onrender.com
npx vercel api /v9/projects/vaayora -X PATCH -f rootDirectory=frontend   # build from frontend/
python3 -I scripts/deploy/render.py status
gh workflow run daily.yml                                   # one manual run of the daily job
```

After this, both hosts deploy by themselves from GitHub:

- every merge to `main` updates Render and Vercel production;
- every pull request gets a Vercel preview.

The preview has the same CSP but is not an allowed origin on the API, so live API calls from a
preview are refused by CORS.

If the API address is not `https://vaayora-api.onrender.com`, update `connect-src` in
`frontend/vercel.json` to match it.

## 3. Supabase dashboard (Authentication)

- URL configuration:
  - **Site URL**: the Vercel domain.
  - **Redirect URLs**: `https://<vercel-domain>/**` and `http://localhost:5173/**`.
- Sign in / providers → Email:
  - **Confirm email**: on.
  - **Secure email change**: on.
  - **Secure password change**: on.
  - **Minimum password length**: 8.
- Free plan email sending is limited to a few messages per hour. That is enough for a demo; add
  custom SMTP before real users.

## 4. Free hours (Render)

A Render workspace gets 750 free instance hours a month, shared by all its free services. A
service kept awake 24/7 uses about 720 h. If the workspace has another free service that also
stays awake, one of them will run out of hours before the month ends.

Choose one:

- suspend the other service;
- ping only during the day (UptimeRobot only supports every-5-min; a GitHub Actions cron can
  ping 07:00–23:00 IST instead);
- don't ping, and accept the ~1 min cold start.

## 5. Limited database role (hardening, optional)

The API connects as the pooler's `postgres` user, which bypasses RLS. A smaller role limits
the damage if `DATABASE_URL` leaks. Run in the Supabase SQL editor, using a long random
password:

```sql
create role vaayora_app login password '<long-random-password>' noinherit;
grant usage on schema public to vaayora_app;
grant select, insert, update, delete on all tables in schema public to vaayora_app;
grant usage, select on all sequences in schema public to vaayora_app;
grant usage on schema auth to vaayora_app;
grant select on auth.users to vaayora_app;   -- foreign keys to auth.users need it
alter default privileges in schema public
  grant select, insert, update, delete on tables to vaayora_app;
```

Then:

1. Set `DATABASE_URL` to the Session pooler string with user `vaayora_app.<project-ref>`.
2. Run `render.py env …` again.
3. Run migrations with the owner connection, never with this role.

## 6. Smoke checks after each deploy

- `GET https://vaayora-api.onrender.com/health` returns `{"status":"ok"}`.
- `GET /aqi/current?lat=28.61&lon=77.21` returns an AQI with its source and time.
- In the web app:
  1. Sign up and confirm the email.
  2. Add a family member.
  3. Open their plan.
  4. Ask the chat "AQI now?".
  5. Open the air map.
  6. Switch to Hindi.
  7. Delete the account.
- No CSP errors in the browser console.
