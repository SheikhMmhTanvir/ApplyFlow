# Deployment, operations and free-tier limits

Deployment is optional. ApplyFlow is built to run on your own computer with no paid services. Everything below uses free tiers. Free tiers change, so check each provider's current pricing page before you rely on a limit listed here (written November 2026).

## Production configuration

Set these in `backend/.env` (or your host's environment settings):

| Variable | Production value | Why |
|---|---|---|
| `APP_ENV` | `production` | Turns off the interactive API docs at `/docs`. Error responses never include internal details in any mode. |
| `DATABASE_URL` | SQLite file on a persistent disk, or a PostgreSQL URL | See [Database](#database). |
| `STORAGE_DIR` | A persistent directory | Holds uploaded CVs, generated documents and evidence screenshots. |
| `FRONTEND_URL` | The exact URL of your frontend | Only this origin (plus `CORS_EXTRA_ORIGINS`) may call the API from a browser. |
| `SCHEDULER_ENABLED` | `true` on exactly one process | The scheduler runs inside the API process; run one worker, or turn it off on extra replicas. |
| `DEMO_MODE` | `false` once real sources are configured | Stops creating the fictional demo source. |
| `AI_PROVIDER` / `AI_API_KEY` | `mock`, or `groq` with your key | Set keys only as host secrets, never in the repository or frontend. |
| `LOG_JSON` | `true` | One JSON object per line; secrets are redacted. |

ApplyFlow has no login screen yet, because it is built for one person. **Do not expose it to the public internet without protection in front of it.** Good free options are running it only on your computer, putting it behind Cloudflare Access or Tailscale, or using your host's basic authentication.

## Option 1: Docker on your computer or a small server

```bash
cp backend/.env.example backend/.env    # edit as needed
docker compose up --build -d
# open http://localhost:8080
```

- `frontend` is nginx serving the built React app and forwarding `/api` to `backend`.
- `backend` runs migrations on start, stores the SQLite database and files in the `applyflow-data` volume, and runs as a non-root user.
- To use PostgreSQL in the same stack: set `DATABASE_URL=postgresql://applyflow:applyflow@postgres:5432/applyflow` and a `POSTGRES_PASSWORD` in your shell or a root `.env` file, then `docker compose --profile postgres up --build -d`.
- To enable browser autofill inside Docker, build with `docker compose build --build-arg INSTALL_BROWSER=true backend` (adds about 400 MB) and set `ENABLE_BROWSER_AUTOMATION=true`. Headed review windows aren't available in a container, so the browser always runs headless there.

## Option 2: Free hosting

A setup that costs nothing:

| Part | Service | Free-tier restrictions to know |
|---|---|---|
| Frontend | Vercel, Netlify or Cloudflare Pages | Static hosting is free with monthly bandwidth caps. Build with `VITE_API_URL=https://<your-api>/api/v1`. |
| Backend | Render (free web service) or Koyeb | Render's free services sleep after about 15 minutes idle, take up to a minute to wake, and have no persistent disk. Because the service sleeps, the in-process scheduler doesn't run while it's asleep; trigger syncs from the Automation Center, or use a free external cron (e.g. cron-job.org) to `POST /api/v1/automation/discover`. Fly.io no longer has a free tier for new accounts. |
| Database | Neon (PostgreSQL) | Free plan: one project, about 0.5 GB of storage and a monthly compute-hours allowance; the database suspends when idle and resumes on the next query (a short delay). Use the pooled connection string with `?sslmode=require`. |
| File storage | Host disk | On hosts without a persistent disk, uploaded CVs and generated files disappear on restart. Keep ApplyFlow on your own computer if you need them kept, or re-generate documents when needed (they are rebuilt from the database). |
| AI | Groq | Free tier with per-minute and per-day request and token limits that vary by model. ApplyFlow sends one request per generated document and falls back to the built-in templates when a request fails or is rate-limited, so hitting the limit never blocks you. |
| E-mail | Gmail SMTP with an app password | About 500 messages a day on a personal account; ApplyFlow sends only reminder and alert e-mails. |

Job source limits:

- **Remotive** asks API users to fetch only a few times a day. The default schedule is every 6 hours (4 a day); don't lower `JOB_SYNC_INTERVAL_HOURS` below that with Remotive enabled.
- **Greenhouse, Lever, Ashby** public job-board APIs are free and need no key; ApplyFlow waits between requests to each source (`min_request_interval_seconds`) and backs off on HTTP 429.
- **RSS feeds and career pages** are fetched only when the site's `robots.txt` allows it.
- **LinkedIn and Indeed** are not supported, because their terms prohibit automated access.

## Database

### Initialize

The backend creates and migrates the database on startup (`AUTO_MIGRATE=true`). To do it by hand:

```bash
cd backend
alembic upgrade head
```

To start over with an empty local database, stop the backend and delete `applyflow.db` (this deletes all your data; back it up first).

### SQLite or PostgreSQL

SQLite is the default and is ideal for one person on one computer. PostgreSQL is fully supported: the whole backend test suite and the migrations have been run against PostgreSQL 17. CI does this on every push. To run the tests against PostgreSQL yourself:

```bash
TEST_DATABASE_URL=postgresql://user:pass@localhost:5432/applyflow_test pytest -q   # this database is wiped
```

`DATABASE_URL` accepts `postgres://` or `postgresql://`; the driver (`psycopg`) is selected automatically.

### Back up

Back up both the database and `STORAGE_DIR`.

SQLite, safe while the app is running (uses SQLite's online backup):

```bash
mkdir -p backups
sqlite3 backend/applyflow.db ".backup 'backups/applyflow-$(date +%F).db'"
tar czf backups/storage-$(date +%F).tar.gz -C backend storage
```

Without the `sqlite3` tool, stop the backend and copy `applyflow.db` (plus any `applyflow.db-wal` file).

Docker volume:

```bash
docker compose stop backend
docker run --rm -v applyflow_applyflow-data:/data -v "$PWD/backups":/backup alpine \
  tar czf /backup/applyflow-data-$(date +%F).tar.gz -C /data .
docker compose start backend
```

(The volume name is prefixed with your project folder name; check it with `docker volume ls`.)

PostgreSQL / Neon:

```bash
pg_dump "$DATABASE_URL" --format=custom --file=backups/applyflow-$(date +%F).dump
```

### Restore

- SQLite: stop the backend, copy the backup over `applyflow.db`, delete any `applyflow.db-wal` and `applyflow.db-shm`, start the backend.
- Storage: `tar xzf backups/storage-<date>.tar.gz -C backend`.
- PostgreSQL: `pg_restore --clean --no-owner --dbname "$DATABASE_URL" backups/applyflow-<date>.dump`.

Migrations run automatically on start, so restoring an older backup into a newer version of ApplyFlow upgrades it.

## Health checks

- `GET /health`: the process is up.
- `GET /ready`: the database is reachable, and reports the current migration revision.

Both are also available under `/api/v1/`.
