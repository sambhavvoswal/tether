# Free hosting: Vercel + Render + Neon

A $0 setup for demos and pilots. It is **not** suitable for real client data: free tiers
give no backup, uptime or compliance guarantees.

| Part | Host | Config |
|---|---|---|
| Web app (static Vite build) | Vercel Hobby (non-commercial use only) | `frontend/vercel.json` |
| API (FastAPI, native Python, no Docker) | Render free web service | `render.yaml` |
| Database (Postgres 16 + pgvector) | Neon free | — |
| Voice transcription | Groq free tier (hosted Whisper) | `render.yaml` |
| Hourly housekeeping jobs | GitHub Actions | `.github/workflows/jobs.yml` |

The browser only ever talks to Vercel: `/api/*` is proxied to Render, so the app stays
same-origin and the `SameSite=Strict` refresh cookie keeps working with no code changes.

## 1. Neon (database)

1. Create a project at neon.tech, choosing **Postgres 16** and a region near your users.
2. In the SQL editor, run `CREATE EXTENSION IF NOT EXISTS vector;` (optional: the migration
   enables it by itself when it is available).
3. Copy the **direct** connection string (the host *without* `-pooler`) and rewrite it for
   SQLAlchemy:

   ```
   postgresql+psycopg2://USER:PASSWORD@ep-xxx.REGION.aws.neon.tech/neondb?sslmode=require
   ```

## 2. Secrets

Generate these once and keep copies in a password manager:

```
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

That is `TETHER_DATA_ENCRYPTION_KEY`. **Losing it makes journals, chats and notes unreadable.**
Render generates `TETHER_SECRET_KEY` for you.

## 3. Render (API)

1. Push this repository to GitHub.
2. Render dashboard → **New → Blueprint** → pick the repository. It reads `render.yaml`.
   - Change `region` in `render.yaml` to the Render region nearest your Neon region first.
3. Fill in the values Render asks for:
   - `TETHER_DATABASE_URL`: the Neon string from step 1
   - `TETHER_DATA_ENCRYPTION_KEY`: from step 2
   - `TETHER_FRONTEND_URL`: your Vercel URL, e.g. `https://tether.vercel.app` (you can fill it in after step 4)
   - `TETHER_CORS_ORIGINS`: `["https://tether.vercel.app"]`
4. Deploy. Migrations run on every start. Check `https://<service>.onrender.com/api/health`.
5. Note the service URL. If `tether-api` was taken, Render adds a suffix: update the
   destination in `frontend/vercel.json` to match.

### Voice transcription (Groq)

Render's free instance is too small to run Whisper, so voice notes are sent to Groq.

1. Create an account at console.groq.com and turn on **Zero Data Retention** under
   Settings → Data Controls. Otherwise Groq may keep data for up to 30 days.
2. Create an API key and set it as `TETHER_TRANSCRIPTION_API_KEY` in Render. If the service already
   exists, add it by hand under the service's **Environment** tab: Render only asks for new
   secrets when a Blueprint is first created.

Recordings leave your infrastructure and are processed in the US. Use demo data only until decision 9
in [open-decisions.md](open-decisions.md) is settled. To turn transcription off, set
`TETHER_TRANSCRIPTION_PROVIDER` to `disabled` in `render.yaml`.

## 4. Vercel (web app)

1. Vercel → **Add New → Project** → import the repository.
2. Set **Root Directory** to `frontend`. Framework, build command and output come from `vercel.json`.
3. Deploy, then put the Vercel URL into Render's `TETHER_FRONTEND_URL` and `TETHER_CORS_ORIGINS`.

## 5. Scheduled jobs (GitHub Actions)

Repository → Settings → Secrets and variables → Actions → add `TETHER_DATABASE_URL` and
`TETHER_DATA_ENCRYPTION_KEY` (same values as Render). The workflow then runs hourly; it
skips itself while the secrets are missing. Run it once by hand from the Actions tab to check.

## 6. First admin and seed data

From `backend/` on your machine, with the production values exported (the password is prompted for):

```bash
export TETHER_ENVIRONMENT=production
export TETHER_DATABASE_URL='postgresql+psycopg2://...neon.tech/neondb?sslmode=require'
export TETHER_DATA_ENCRYPTION_KEY='...'
export TETHER_SECRET_KEY='any-long-random-value'   # not used by the CLI for signing
python -m app.cli create-admin --email you@example.com --name "Admin"
```

`seed-demo` refuses to run in production. For a demo deployment that should hold the demo
accounts, run it once with `TETHER_ENVIRONMENT=development` and the same database URL and
key, and remember that every demo account then shares the public demo password.

## Known limits of the free setup

- **Cold starts.** Render free services sleep after ~15 minutes idle and take ~30–50 s to
  wake. Vercel stops waiting for a proxied response after about 30 s, so the first request
  after a quiet spell can fail; reload once and it works. To avoid this, point a free uptime
  monitor (for example UptimeRobot or cron-job.org) at `/api/health` on the Render URL every
  10 minutes. That endpoint doesn't touch the database, so Neon still sleeps. A service
  that never sleeps uses about 744 of the 750 free hours a month, so it must be your only
  free Render service.
- **Request time.** Proxied API calls are cut off at about 30 s. This matters only if you
  switch on a slow external AI provider.
- **Uploads.** Check that a large voice note (up to 15 MB) uploads through the Vercel proxy.
  If it doesn't, lower `TETHER_MAX_AUDIO_BYTES`.
- **Disk.** Render's disk is wiped on every deploy or restart, which includes temporary
  voice audio that hasn't been saved yet.
- **Neon.** Compute pauses after 5 minutes idle, so the first query after a pause is a
  little slower. Free limits are 1 GB of storage and 100 CU-hours a month.
- **GitHub Actions.** Scheduled workflows can run a few minutes late, and GitHub disables
  them after 60 days with no commits in the repository. On a private repo, hourly runs use
  roughly 700 of the 2,000 free minutes a month.
- **Email** prints to Render's logs (`TETHER_EMAIL_BACKEND=console`) until you configure SMTP.
