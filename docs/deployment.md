# Deployment, operations and free-tier limits

ApplyFlow is a multi-user web app: people sign up with email and password, and each person only ever sees their own profile, CVs, saved jobs, applications, documents, notifications and settings. The job catalog (sources and jobs) is shared and managed by admins.

Free tiers change, so check each provider's pricing page before relying on a limit listed here (written December 2026).

## Recommended free setup

| Part | Service | Free-tier notes |
|---|---|---|
| Frontend | **Vercel** (Hobby) | `frontend/vercel.json` builds the Vite app and forwards `/api/*` to the backend, so the browser talks to one site and the sign-in cookie stays first-party. Hobby is for non-commercial use. |
| Backend | **Render** free web service (`render.yaml`) | 512 MB RAM. Sleeps after ~15 minutes without traffic and takes up to a minute to wake. **No persistent disk** and **outbound SMTP is blocked**, which is why CVs go to R2 and email goes through an HTTPS API. 750 free instance hours a month, enough for one always-on service. |
| Database | **Neon** PostgreSQL | About 0.5 GB storage; suspends when idle and resumes on the next query. Use the **pooled** connection string with `?sslmode=require`. |
| Scheduled jobs | **cron-job.org** | Calls `/api/v1/cron/sync` and `/api/v1/cron/reminders` because the in-process scheduler can't run while Render sleeps. |
| CV files | **Cloudflare R2** | 10 GB storage and no egress fees on the free tier. Any S3-compatible storage works (`STORAGE_BACKEND=s3`). |
| Email | **Resend** (3,000/month, 100/day) or **Brevo** (300/day) | For confirmation links, password resets and opt-in reminder emails. Resend needs a domain you own for sending to anyone other than yourself. With no domain, use **Gmail via Apps Script** (~100/day, see [gmail-apps-script.md](gmail-apps-script.md)). |
| AI | **Groq** | Free tier with per-minute and per-day limits shared by **all** users of your key. `AI_DAILY_LIMIT_PER_USER` keeps one person from using it all; when Groq or the limit says no, ApplyFlow falls back to its built-in templates. |

### Step by step

1. **Neon**: create a project (region: Singapore is closest to Bangladesh), copy the *pooled* connection string.
2. **Cloudflare R2**: create a bucket (e.g. `applyflow-cvs`), keep it private. Create an R2 API token with *Object Read & Write* on that bucket. Note the account ID, access key ID and secret.
3. **Resend** (or Brevo): add and verify your domain, create an API key. Without a domain you can still test by sending to your own address.
4. **Groq**: create an API key at console.groq.com.
5. **Render**: New, then Blueprint, then pick this repository. Render reads `render.yaml` and asks for the values marked `sync: false`:
   - `DATABASE_URL`: the Neon string.
   - `FRONTEND_URL`: your Vercel URL, e.g. `https://applyflow.vercel.app` (you can set it after step 6).
   - `ADMIN_EMAILS`: your own email. In production only these emails become admins.
   - `AI_API_KEY`, `EMAIL_API_KEY`, `EMAIL_FROM`, `S3_BUCKET`, `S3_ENDPOINT_URL` (`https://<account_id>.r2.cloudflarestorage.com`), `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, `OPERATOR_NAME`, `CONTACT_EMAIL`.
   - `CRON_SECRET` is generated for you; copy it from the service's Environment tab for step 7.
   Wait until `https://<service>.onrender.com/health` answers.
6. **Vercel**: import the repository, set **Root Directory** to `frontend`. If your Render URL is not `https://applyflow-api.onrender.com`, edit the destination in `frontend/vercel.json` first. Do **not** set `VITE_API_URL`; the rewrite handles it. Deploy, then put the Vercel URL into Render's `FRONTEND_URL`.
7. **cron-job.org**: create two jobs, both `POST` with header `X-Cron-Secret: <CRON_SECRET>`:
   - `https://<service>.onrender.com/api/v1/cron/sync` every 6 hours. It answers at once and syncs every enabled source in the background, then scores new jobs for every user.
   - `https://<service>.onrender.com/api/v1/cron/reminders` every 15 minutes. It delivers due reminders, emails users who opted in, and removes expired sessions. It also keeps the free service awake.
8. Open your Vercel URL, sign up with the `ADMIN_EMAILS` address, confirm your email, then go to **Admin** and paste `applyflow-sources.json` into **Import job sources**. Press **Sync all sources now** once.

### Before you invite users

- Read and adjust the privacy policy and terms (`frontend/src/pages/Legal.tsx`); they are plain-language templates, not legal advice.
- Set `OPERATOR_NAME` and `CONTACT_EMAIL` so the legal pages show who runs the site.
- Check that confirmation and reset emails arrive (look in spam too).
- Optional: `ALLOW_SIGNUPS=false` closes registration while you test (admins in `ADMIN_EMAILS` can still sign up).

## Configuration reference

| Variable | Production value | Why |
|---|---|---|
| `APP_ENV` | `production` | Hides `/docs`, makes cookies `Secure`, and stops the first account from becoming admin automatically. |
| `DATABASE_URL` | PostgreSQL URL | SQLite also works for a single-machine Docker install. |
| `FRONTEND_URL` | The exact frontend URL | CORS and links in emails. |
| `ADMIN_EMAILS` | Your email(s) | These accounts get the Admin page: users, AI limits, sources, syncs. Existing accounts are promoted on the next start. |
| `ALLOW_SIGNUPS` | `true` | `false` closes registration to everyone except `ADMIN_EMAILS`. |
| `EMAIL_PROVIDER` | `resend`, `brevo` or `gmail_script` | `console` only logs emails (development); `smtp` for hosts that allow SMTP. |
| `REQUIRE_VERIFIED_EMAIL_FOR_AI` | `true` | Unconfirmed accounts can use everything except AI, which protects your AI quota from throwaway sign-ups. |
| `REQUIRE_VERIFIED_EMAIL_TO_SIGN_IN` | `true` | New and existing accounts must open the emailed confirmation link before they can sign in (the sign-in page has a "Resend confirmation email" button). Only enforced when a real `EMAIL_PROVIDER` is set up; `ADMIN_EMAILS` are never blocked. |
| `AI_DAILY_LIMIT_PER_USER` | e.g. `20` | Per user per UTC day; admins can set a custom limit (or 0 = unlimited) per user. |
| `STORAGE_BACKEND` | `s3` on hosts without a disk | `local` keeps files in `STORAGE_DIR` (fine for Docker with a volume). |
| `SCHEDULER_ENABLED` | `false` on Render, `true` with Docker | On sleeping hosts use the cron endpoints instead. Run the scheduler on only one process. |
| `CRON_SECRET` | long random string | Required for `/api/v1/cron/*`; without it those endpoints answer 503. |
| `SESSION_COOKIE_SAMESITE` | `lax` | Use `none` only if the browser calls the API on a different site directly (needs HTTPS; Safari may still block it). The Vercel rewrite avoids this. |
| `DEMO_MODE` | `false` | Stops creating the fictional demo source. |

### Security model

- Passwords are hashed with scrypt. Sessions are random tokens in an httpOnly cookie; only their SHA-256 is stored, so signing out, changing or resetting a password, or an admin disabling an account ends sessions immediately.
- Every query on user-owned tables is filtered to the signed-in user's profile at the ORM layer (`app/core/tenancy.py`), and writing a row for another user raises an error. Requests without a session see no user data at all.
- State-changing requests must carry `X-Requested-With` (CSRF protection); sign-in, sign-up and reset endpoints are rate-limited per IP.
- Sign-in errors and the forgot-password answer don't reveal whether an email has an account.
- Users can download all their data (Account, then *Download my data*) and delete their account, which removes their database rows and CV files.

### Upgrading an existing single-user install

Migration `0002` keeps your data. Everything the single-user edition stored stays attached to the existing profile, and the first admin who signs up (an `ADMIN_EMAILS` address, or the first account outside production) takes it over. Matching preferences move to that user's settings.

## Option: Docker on your computer or a small server

```bash
cp backend/.env.example backend/.env    # edit as needed
docker compose up --build -d
# open http://localhost:8080 and create the first account (it becomes admin)
```

- `frontend` is nginx serving the built React app and forwarding `/api` to `backend`, so cookies work without extra settings.
- `backend` runs migrations on start, stores the SQLite database and files in the `applyflow-data` volume, and runs the scheduler.
- With `EMAIL_PROVIDER=console`, confirmation and reset links are printed in the backend log (`docker compose logs backend`).
- If you serve Docker over plain HTTP with `APP_ENV=production`, set `SESSION_COOKIE_SECURE=false`, otherwise the browser drops the sign-in cookie.
- To use PostgreSQL in the same stack: set `DATABASE_URL=postgresql://applyflow:applyflow@postgres:5432/applyflow` and a `POSTGRES_PASSWORD`, then `docker compose --profile postgres up --build -d`.
- Browser autofill needs `docker compose build --build-arg INSTALL_BROWSER=true backend` (about 400 MB more) and `ENABLE_BROWSER_AUTOMATION=true`. Leave it off on Render's free plan (not enough memory).

## Job source limits

- **Remotive** asks API users to fetch only a few times a day. Sync every 6 hours (4 a day) or less often while Remotive is enabled.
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

Back up both the database and the CV files (`STORAGE_DIR`, or your R2 bucket).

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
