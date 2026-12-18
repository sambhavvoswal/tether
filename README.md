# Tether

A mental health companion for clients, with a connected workspace for their therapists. Clients
keep a journal, check in on their mood, record voice notes and talk to an AI companion between
sessions. They choose what their therapist can see: everything is private unless they share it.
Therapists see only what has been shared, keep session notes, and can use AI to organise notes and
summarise shared material.

Tether is not an emergency service and the AI companion is not a therapist. Wherever distress may
come up, the app shows crisis resources for India (Tele-MANAS 14416 / 1-800-891-4416, emergency 112).

## What's included

| Area | Highlights |
| --- | --- |
| Client app (mobile layout) | Onboarding, home, journal (text, prompts, drafts, per-entry sharing), mood check-ins, AI companion with modes and memory controls, voice notes, timeline, insights, privacy centre, therapist connection, settings, data export, account deletion |
| Therapist portal | Dashboard, client list, shared journals and moods (mark reviewed), sessions and notes with AI organisation and approval, AI summaries of shared material, connection requests, verification, clinic membership |
| Clinic admin | Clinic members and invitations |
| Guardian portal (teen clients) | Appointment and connection information only; the teen can preview exactly what the guardian sees |
| Platform admin | Therapist verification, safety events, support queue, users, audit log, metrics |
| Shared | Sign-in with email + password or phone OTP, optional TOTP two-factor (can be required for staff), active sessions, password change, help and support, notifications |
| Languages | English and Hindi throughout the interface; the AI companion replies in the user's language |

## Architecture

```
frontend/   React 19 + TypeScript + Vite single-page app (served by nginx in Docker)
backend/    FastAPI + SQLAlchemy 2 + Alembic on PostgreSQL (pgvector image)
  app/api/routes/   HTTP endpoints, grouped by area
  app/services/     access rules, sharing, connections, export, jobs, messaging, audit
  app/ai/           companion, safety detection, memory, therapist tools, model providers
  app/models/       database models
docker-compose.yml  db, api, jobs (hourly housekeeping), web, optional ollama
```

Privacy and security, in short:

- **Private by default.** A therapist can read a journal entry or mood check-in only if the client
  shared it (per entry, or through a category default in the privacy centre) *and* the two are
  actively connected. Every access check runs on the server; making an entry private again removes
  access at once.
- **Encryption at rest.** Journal text, AI conversations, AI memory, session notes and voice notes are
  encrypted with a Fernet key (`TETHER_DATA_ENCRYPTION_KEY`) before they reach the database or disk.
- **Sessions.** Short-lived access tokens are kept in memory only; the refresh token is a rotating,
  `httpOnly`, `SameSite=Strict` cookie scoped to `/api/v1/auth`. Sensitive actions (exports, deletion,
  password and security changes) require the password again.
- **Audit.** Therapist access to client material, exports, admin actions and security changes are
  written to an audit log that platform administrators can review.
- **AI.** The default `local` provider is rule-based and makes no network calls, so the app works with
  no model at all. Set `TETHER_AI_PROVIDER=ollama` for a self-hosted model or `openai_compatible` for
  an external API (which sends conversation content to that provider: only do this with appropriate
  agreements in place). AI output for therapists is always a draft that the therapist reviews.

## Running with Docker

```bash
cp .env.example .env
```

Fill in `POSTGRES_PASSWORD` and `TETHER_DATA_ENCRYPTION_KEY` (the commands to generate them are in
`.env.example`); Docker Compose won't start without them. For anything beyond a local trial, also
set `TETHER_SECRET_KEY` and `TETHER_ENVIRONMENT=production`.
Production mode refuses to start with the development keys and marks the refresh cookie `Secure`,
so it must be served over HTTPS (put a TLS-terminating proxy in front of the `web` service).

```bash
docker compose up --build -d
```

The app is then at http://localhost:8080. Migrations run when the API starts. To load demo data
(development only):

```bash
docker compose exec api python -m app.cli seed-demo
```

To create the first platform administrator in a real deployment:

```bash
docker compose exec api python -m app.cli create-admin --email admin@example.com --name "Admin"
```

To use a local model, start the optional Ollama service and pull a model, then set
`TETHER_AI_PROVIDER=ollama` and `TETHER_OLLAMA_BASE_URL=http://ollama:11434` in `.env`:

```bash
docker compose --profile ollama up -d
```

```bash
docker compose exec ollama ollama pull llama3.1:8b
```

## Free hosting (Vercel + Render + Neon)

For a $0 demo or pilot deployment without Docker, see [docs/deploy-free.md](docs/deploy-free.md):
the web app on Vercel (`frontend/vercel.json`), the API on Render (`render.yaml`), Postgres with
pgvector on Neon, and the hourly jobs on GitHub Actions (`.github/workflows/jobs.yml`).

## Running locally for development

Requirements: Python 3.12+, Node 22+, PostgreSQL 16 (the `vector` extension is used if available).

Backend:

```bash
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
export TETHER_DATABASE_URL=postgresql+psycopg2://tether:YOUR_PASSWORD@localhost:5432/tether
alembic upgrade head
python -m app.cli seed-demo
uvicorn app.main:app --reload
```

Frontend (proxies `/api` to `http://localhost:8000`):

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. In development, emails and SMS codes (verification links, password
resets, OTPs) are printed to the API log instead of being sent.

Scheduled housekeeping (reminders, automatic processing of overdue disconnection requests, removal of
stale audio and expired tokens) runs with `python -m app.cli run-jobs`; run it hourly from cron or use
the `jobs` service in docker-compose.

### Demo accounts

After `seed-demo`, every account uses the password `Tether-demo-2026`:

| Email | Role |
| --- | --- |
| `client@tether.example` | Adult client, connected to the demo therapist, with sample entries |
| `teen@tether.example` | Teen client (16, Hindi interface); invite a guardian from Settings → Guardian |
| `therapist@tether.example` | Verified therapist |
| `clinic@tether.example` | Clinic administrator |
| `admin@tether.example` | Platform administrator |

## Tests

```bash
cd backend && pytest            # SQLite by default; set TETHER_DATABASE_URL to run on Postgres
```

```bash
cd backend && ruff check . && ruff format --check .
```

```bash
cd frontend && npm run typecheck && npm test && npm run build
```

CI (`.github/workflows/ci.yml`) runs all of these, with the backend tests on PostgreSQL.

## Before launch

Several product decisions need clinical, legal or language review before Tether is used with real
clients. They are listed, with where each one lives in the code, in
[docs/open-decisions.md](docs/open-decisions.md).
