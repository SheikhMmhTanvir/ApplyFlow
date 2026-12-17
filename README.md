# ApplyFlow

ApplyFlow is an AI-assisted job search web app for many users. It collects jobs from permitted sources, scores them against your verified profile, prepares tailored resumes, cover letters and application answers, can autofill supported application forms, and tracks every application through to an offer.

It was built for Python backend, FastAPI, Django, intern and junior roles in Bangladesh (Chattogram, Dhaka) and remote, but every preference is configurable.

People sign up with email and password; each user's profile, CVs, applications and documents are private to them, while the job catalog is shared and managed by admins. It runs on free tiers (Vercel, Render, Neon, Cloudflare R2, cron-job.org; see [docs/deployment.md](docs/deployment.md)) or on your own computer with Docker. AI is optional; without an API key, documents are built from templates using only the user's own data.

**What ApplyFlow will never do**

- Scrape LinkedIn, Indeed or any site whose terms or `robots.txt` forbid it.
- Bypass CAPTCHAs, logins or anti-bot protection.
- Submit an application without your explicit confirmation for that application, or apply twice to the same job.
- Mark an application as submitted unless you confirm it, or a confirmation page is detected.
- Invent skills, employers, projects, achievements or experience, or change your CGPA.
- Store job portal passwords (it never asks for them).

## Contents

- [Features](#features)
- [Quick start](#quick-start)
- [Using ApplyFlow](#using-applyflow)
- [Configuration](#configuration)
- [Architecture](#architecture)
- [API](#api)
- [Testing](#testing)
- [Security](#security)
- [Deployment, backups and free-tier limits](docs/deployment.md)
- [Database design and ER diagram](docs/database.md)
- [Implementation checklist](#implementation-checklist)
- [Known limitations](#known-limitations)

## Features

| Area | What it does |
|---|---|
| Candidate profile | Contact details, education, CGPA (kept exactly as written), experience, projects, certifications, skills, preferred titles, locations, salary and job types. A completeness meter shows what's missing. |
| Resume manager | Upload PDF or DOCX (validated by content, size-limited, stored under random names). Text, contact details, sections and skills are extracted; you review and correct the result before applying it to your profile. Scanned PDFs are detected and reported instead of producing junk. |
| Job discovery | Adapters for Greenhouse, Lever and Ashby job-board APIs, Remotive, RSS/Atom feeds, generic JSON career APIs, and career pages that publish schema.org `JobPosting` data (only where `robots.txt` allows). Polite rate limiting, retries with backoff, pagination, and a built-in demo source of 16 fictional jobs. |
| Normalization and dedup | HTML cleaned to text; remote type, employment type, experience level, salary, required years, skills and qualifications extracted. Re-syncs update jobs in place; the same job posted on several sources is linked as a duplicate; jobs that disappear from a source are marked closed. |
| Search and filters | Full-text search, location, company, work arrangement, employment type, level, required skills, salary, minimum score, source, posted and deadline dates, eight sort orders, pagination and saved searches. |
| Matching | Deterministic, explainable score from 0 to 100: skills 45%, title 25%, location 15%, experience 15% (weights are adjustable in Settings). Shows matched, missing and preferred skills and the reason for every component. |
| Document generation | Tailored resume (reorders and emphasizes your real content for the job), cover letter in four tones, and answers to common application questions. Each is versioned, editable, approvable, and downloadable as PDF, DOCX or TXT. Optional AI polishing is checked by a truthfulness guard that rejects any unsupported claim. |
| Application tracker | Kanban board with drag and drop across 10 stages, notes, deadlines, follow-ups, interview dates, a full event history, and a confirmation step before marking anything as submitted. |
| Browser autofill | Optional Playwright assistant for allowlisted Greenhouse, Lever and Ashby forms: fills only fields it can match to your verified data, uploads your resume, stops at CAPTCHAs, logins or unanswered required questions, takes evidence screenshots, and only submits after your per-application confirmation when both safety flags are on. |
| Automation center | Levels 1 to 4 (discover and match, then prepare drafts; autofill and submission always stay manual), scheduled syncs every 6 hours, source management with presets, and logs for every sync and run. |
| Notifications | New strong matches, sync failures, deadline, interview and follow-up reminders, in-app and optionally by e-mail (SMTP). |
| Analytics | Discovery totals, duplicates prevented, applications by stage, response and interview rates, weekly activity and per-source performance, all computed from your own records. |
| UI | 14 pages, light and dark themes, responsive with a mobile menu, loading, empty and error states, and confirmation dialogs. |

## Quick start

Requirements: Python 3.12+, Node.js 20+ (22 recommended). No API keys are needed.

**Backend**

```bash
cd backend
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env                 # optional; the defaults work
uvicorn app.main:app --reload --port 8000
```

The database (`backend/applyflow.db`) is created and migrated automatically. Interactive API docs are at http://localhost:8000/docs.

**Frontend** (in a second terminal)

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

**Or with Docker**

```bash
docker compose up --build
```

Open http://localhost:8080. See [docs/deployment.md](docs/deployment.md) for PostgreSQL, free hosting and backups.

**Optional: browser autofill**

```bash
cd backend && python -m playwright install chromium
# then in backend/.env
ENABLE_BROWSER_AUTOMATION=true
BROWSER_HEADLESS=false               # watch and review the form before anything is submitted
```

## Using ApplyFlow

1. **Candidate Profile:** enter your details, or upload your CV in **Resume Manager**, review the parsed result and click "Apply to profile".
2. **Dashboard:** click "Sync jobs now". Demo mode adds 16 clearly labelled fictional jobs so you can try everything offline.
3. **Automation Center → Add source:** add real sources from the presets (Remotive, We Work Remotely, the Python.org job board) or any company's Greenhouse, Lever or Ashby board. Then turn `DEMO_MODE` off in `.env` if you no longer want demo jobs.
4. **Job Discovery / Job Matches:** search, filter, open a job to see its match breakdown, and save the ones you want.
5. **Application Tracker:** open a saved application and click "Generate all documents", or use **AI Resume Tailoring**, **Cover Letters** and **Question Assistant** to generate, edit and approve each one.
6. Apply on the employer's site (or use autofill for supported forms), then click "I have submitted this application" so the tracker records it.
7. Move the card as you hear back; reminders and **Analytics** follow automatically.

## Configuration

All configuration is through environment variables or `backend/.env`. Every variable is documented in [backend/.env.example](backend/.env.example). The main ones:

| Variable | Default | Purpose |
|---|---|---|
| `APP_ENV` | `development` | `production` turns off `/docs`. |
| `DATABASE_URL` | `sqlite:///./applyflow.db` | Any SQLite or PostgreSQL URL. |
| `AI_PROVIDER` | `mock` | `mock` (offline), `groq`, `openai` (any OpenAI-compatible endpoint, including local Ollama) or `none`. |
| `AI_API_KEY`, `AI_MODEL`, `AI_BASE_URL` | empty | Provider credentials; without a key, templates are used. |
| `STORAGE_DIR` | `./storage` | Uploaded resumes, generated documents and evidence screenshots. |
| `MAX_RESUME_SIZE_MB` | `10` | Upload limit. |
| `JOB_SYNC_INTERVAL_HOURS` | `6` | Scheduled discovery interval. |
| `DEMO_MODE` | `true` | Adds the fictional demo job source. |
| `ENABLE_BROWSER_AUTOMATION` | `false` | Allows the Playwright autofill assistant. |
| `ENABLE_AUTO_SUBMISSION` | `false` | Allows the assistant to click Submit, still only after your confirmation for that application. |
| `AUTOMATION_ALLOWED_DOMAINS` | Greenhouse, Lever, Ashby | Domains the autofill assistant may open. |
| `FRONTEND_URL` | `http://localhost:5173` | Allowed CORS origin. |

Frontend: `VITE_API_URL` (see [frontend/.env.example](frontend/.env.example)) is only needed when the frontend and backend are hosted on different domains.

## Architecture

```
applyflow/
├── backend/
│   ├── app/
│   │   ├── api/            routes (thin), dependencies, request/response schemas
│   │   ├── core/           config, logging with secret redaction, errors, middleware
│   │   ├── database/       engine, sessions, base types, migration runner
│   │   ├── models/         SQLAlchemy models (17 tables)
│   │   ├── integrations/   job source adapters + polite HTTP client
│   │   ├── services/       business logic: profile, resumes, discovery, matching, AI,
│   │   │                   documents, applications, automation, notifications, analytics
│   │   ├── automation/     Playwright autofill assistant, scheduler
│   │   └── data/           demo jobs
│   ├── alembic/            migrations
│   ├── scripts/            ER diagram generator
│   └── tests/              pytest suite
├── frontend/
│   ├── src/
│   │   ├── pages/          one file per page
│   │   ├── components/     UI kit (shadcn/ui style), layout, shared components
│   │   ├── lib/            API client, TanStack Query hooks, types, utilities
│   │   └── test/           test helpers
│   └── e2e/                Playwright end-to-end smoke test
├── docs/                   database design, ER diagram, deployment guide
├── docker-compose.yml
└── .github/workflows/ci.yml
```

Design notes:

- **Layers:** routes only validate input and call services; services hold the logic and own transactions; adapters only fetch and normalize.
- **Sources:** each adapter implements `SourceAdapter.fetch()` and returns `NormalizedJob` objects, so adding a source is one class plus a registry entry. Sources sync concurrently (at most 3 at a time), with one running sync per source enforced by the database.
- **AI:** `AIService` wraps a provider (`MockProvider`, `OpenAICompatibleProvider` for Groq or OpenAI-style APIs). Documents are always built first from templates using verified data; AI may only rephrase that draft, and `find_unsupported_claims` rejects output that mentions skills you don't have, numbers that aren't in your data or the job, more years of experience than you have, or a different CGPA. Failures, timeouts and rate limits fall back to the template.
- **Safety:** submission has three modes. `manual_confirmation` records a submission you made yourself. `browser` requires both automation flags, `confirm=true`, an allowlisted domain, `robots.txt` permission, no CAPTCHA or login wall, no unanswered required fields, and a detected confirmation message before it records success. `api` is always refused, because no job board offers candidates an authorized submission API.
- **Database:** see [docs/database.md](docs/database.md) for the ER diagram and every relationship.

## API

REST under `/api/v1`, with OpenAPI docs at `/docs`. Errors always look like `{"error": {"code", "message", "details"}}`. Lists are paginated (`page`, `page_size`).

| Area | Endpoints |
|---|---|
| Profile | `GET` `PUT /profile` |
| Resumes | `POST /resumes/upload`, `GET /resumes`, `GET` `PATCH` `DELETE /resumes/{id}`, `POST /resumes/{id}/parse`, `POST /resumes/{id}/apply-to-profile`, `GET /resumes/{id}/file` |
| Jobs | `GET /jobs`, `GET /jobs/{id}`, `POST /jobs/sync`, `GET` `POST /jobs/sources`, `PATCH /jobs/sources/{id}`, `GET /jobs/sources/catalog`, `GET /jobs/sources/runs`, `GET` `POST /jobs/saved-searches`, `DELETE /jobs/saved-searches/{id}` |
| Matching | `POST /jobs/{id}/match`, `GET /matches`, `GET /matches/{id}` |
| Documents | `POST /applications/{id}/tailor-resume`, `/cover-letter`, `/prepare-answers`; `GET` `PATCH /documents/{id}`; `GET /documents/{id}/download?format=pdf\|docx\|txt` |
| Applications | `POST` `GET /applications`, `GET` `PATCH` `DELETE /applications/{id}` (delete = unsave; refused once submitted), `POST /applications/{id}/prepare`, `/autofill`, `/submit` |
| Automation | `GET /automation/runs`, `GET /automation/runs/{id}/evidence`, `POST /automation/discover`, `/match`, `/execute` |
| Analytics | `GET /analytics/summary`, `/sources`, `/activity` |
| Notifications | `GET /notifications`, `PATCH /notifications/{id}/read`, `POST /notifications/read-all`, `GET /notifications/reminders`, `POST /notifications/reminders/process` |
| Settings | `GET` `PATCH /settings` |
| Health | `GET /health`, `GET /ready` (also at the root) |

## Testing

```bash
# backend: lint, migrations, tests, dependency audit
cd backend
ruff check . && ruff format --check .
alembic check
pytest -q
pip-audit -r requirements.txt

# same suite against PostgreSQL (the database is wiped)
TEST_DATABASE_URL=postgresql://user:pass@localhost:5432/applyflow_test pytest -q

# frontend: lint, types, unit tests, build, audit
cd frontend
npm run lint && npm run typecheck && npm test && npm run build
npm audit --omit=dev

# end-to-end: start the backend (empty database, DEMO_MODE=true) and `npm run dev`, then
npx playwright install chromium      # once
CV_PATH=/path/to/your-cv.pdf npm run e2e
```

External job APIs and AI providers are always mocked in automated tests; no test needs network access or a paid key. The browser-automation tests drive real Chromium against a local test server and are skipped if Chromium isn't installed.

CI (`.github/workflows/ci.yml`) runs all of the above on every push and pull request, including the PostgreSQL run and a Docker build.

**Latest results** (30 November 2026):

| Check | Result |
|---|---|
| Backend tests, SQLite | 81 passed (including 7 real-Chromium autofill tests) |
| Backend tests, PostgreSQL 17 | 81 passed |
| Alembic `check` and upgrade/downgrade on SQLite and PostgreSQL | passed |
| Ruff lint and format | clean |
| Frontend unit tests (Vitest) | 28 passed, covering navigation, profile form validation, search and filters, job cards, the tracker, and dashboard loading and error states |
| TypeScript and production build | clean |
| End-to-end smoke test (Playwright, real backend) | 17 of 17 steps passed, 0 console errors |
| Docker images | both build; containers run healthy as non-root, migrate, and serve the app through nginx |
| `pip-audit` and `npm audit` | 0 known vulnerabilities |

## Security

- **Uploads:** PDF and DOCX only, checked by content (magic bytes and document structure, not the file name), size-limited, saved under random names with owner-only permissions, never served from a guessable path, and duplicates rejected by hash.
- **Input:** every request is validated by Pydantic; all queries use the ORM with bound parameters (search terms are escaped for `LIKE`).
- **Limits:** request body size limit, per-client rate limiting, HTTP timeouts and retries for every outbound call.
- **Errors:** unexpected errors return a generic message and a request ID; details only go to the log.
- **Secrets:** read only from the environment, held as `SecretStr`, redacted from logs, never sent to the frontend. `.env` files and databases are git-ignored. No job portal passwords are ever requested or stored.
- **Headers and CORS:** CSP, `nosniff`, `X-Frame-Options: DENY`, referrer policy; CORS allows only `FRONTEND_URL` and listed extra origins.
- **Browser automation:** off by default, isolated browser context per run, domain allowlist, `robots.txt` check, stops at CAPTCHAs and logins, evidence screenshots, and submission only after explicit per-application confirmation.
- **Dependencies:** `pip-audit` and `npm audit` in CI.

- **Accounts:** email and password (scrypt), httpOnly session cookie with server-side sessions, email verification, password reset, rate-limited sign-in, CSRF header check, admin role. Per-user data isolation is enforced for every query at the ORM layer (`app/core/tenancy.py`) and covered by tests. Users can export and delete their data. See [docs/deployment.md](docs/deployment.md#security-model).

## Implementation checklist

Kept up to date as the project changes.

**Phase 1: Architecture and project setup**
- [x] Monorepo layout (`backend/`, `frontend/`, `docs/`), pinned dependencies, `.gitignore`
- [x] Environment-based configuration with all required variables and safe defaults

**Phase 2: FastAPI foundation and database**
- [x] App factory, lifespan startup, health and readiness endpoints
- [x] Structured JSON logging with secret redaction, request IDs
- [x] Consistent error envelope and status codes
- [x] Security headers, CORS, body-size limit, rate limiting
- [x] SQLAlchemy 2.0 models for all 16 required tables (+ saved searches), portable to PostgreSQL
- [x] Alembic initial migration, auto-migrate on startup

**Phase 3: Candidate profile and resume management**
- [x] Profile CRUD with validation and completeness score
- [x] Secure PDF/DOCX upload, parsing, review and correction, apply to profile
- [x] Scanned-PDF detection, duplicate-upload rejection, delete

**Phase 4: Job source integrations**
- [x] Greenhouse, Lever, Ashby, Remotive, RSS/Atom, JSON API, career page (JSON-LD, `robots.txt`), demo
- [x] Polite HTTP client: rate limiting, retries, backoff, `Retry-After`, timeouts
- [x] Source management API and presets; sync history; stale-run recovery

**Phase 5: Normalization and deduplication**
- [x] HTML cleanup, remote/employment/level/salary/years/skills/qualification extraction
- [x] Per-source upsert, cross-source fingerprint dedup, closed-job detection

**Phase 6: Filtering and matching**
- [x] Search with all filters, sorts, pagination and saved searches
- [x] Weighted, explainable match score; configurable weights; re-scoring on change; new-match notifications

**Phase 7: AI integration**
- [x] Provider-independent service (mock, Groq, OpenAI-compatible), timeouts and fallback
- [x] Truthfulness guard against invented skills, numbers, experience or CGPA

**Phase 8: Resume tailoring and cover letters**
- [x] Tailored resume, cover letter (4 tones), application answers
- [x] Versioning, editing, approval, PDF/DOCX/TXT download

**Phase 9: Application management and tracking**
- [x] One application per job (enforced in the database), status workflow with history
- [x] Notes, deadlines, follow-ups, interviews, reminders, notifications, analytics
- [x] Manual submission confirmation; API submission refused

**Phase 10: Browser automation**
- [x] Playwright autofill for allowlisted forms with evidence screenshots
- [x] Stops at CAPTCHA, login and unknown required fields; double-gated, confirmed submission
- [x] Automation levels 1–4 and scheduler

**Phase 11: React frontend**
- [x] All 14 pages, sidebar and mobile navigation, light and dark themes
- [x] Loading, empty and error states; confirmation dialogs; every control wired to the API

**Phase 12: Frontend/backend integration**
- [x] Typed API client and TanStack Query hooks with cache invalidation and toasts
- [x] Playwright end-to-end smoke test through every page

**Phase 13: Testing and security audit**
- [x] 81 backend tests (startup, DB, profile, uploads, parsing, adapters, failures, normalization, dedup, matching, AI failures, documents, applications, duplicates, status, permissions, submission prevention, analytics, migrations, browser automation)
- [x] 28 frontend tests (navigation, forms, search and filters, job cards, tracker, dashboard states)
- [x] Ruff, TypeScript, oxlint; `pip-audit` and `npm audit` clean; no secrets in the repository

**Phase 14: Docker and deployment**
- [x] Backend and frontend Dockerfiles, `docker-compose.yml` with optional PostgreSQL
- [x] `.env.example` files, GitHub Actions CI
- [x] Production configuration, database initialization, migrations, backup and restore, free-tier limits

**Phase 15: Final verification**
- [x] Full test suites, end-to-end run, Docker build and run, PostgreSQL run

**Possible next steps**
- [ ] User accounts and authentication (needed before any multi-user or public deployment)
- [ ] OCR for scanned CVs (e.g. Tesseract) instead of asking for a text-based PDF
- [ ] More autofill form layouts (Workday and others) as their terms allow

## Known limitations

- **Live sources weren't reachable from the build environment.** The Greenhouse, Lever, Ashby, Remotive, RSS and career-page adapters follow those services' public, documented formats and are tested against recorded-format mock responses, but the build sandbox blocked those hosts, so they haven't yet been run against the live services. Run a sync from the Automation Center on your machine; any source that fails shows its error in the synchronization log.
- Autofill supports common Greenhouse, Lever and Ashby form fields. Custom questions are left for you and reported as needing manual input.
- Scanned (image-only) CVs aren't OCR'd; ApplyFlow tells you and you can fill the profile by hand.
- Salary parsing understands common formats (ranges, `k`, BDT/USD/EUR/GBP/INR symbols and codes); unusual formats are left blank rather than guessed.
- The scheduler runs inside the API process, so run a single backend process (see [docs/deployment.md](docs/deployment.md)).
