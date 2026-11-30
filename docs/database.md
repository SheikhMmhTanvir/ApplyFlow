# Database design

ApplyFlow uses SQLAlchemy 2.0 models (`backend/app/models/`) with Alembic migrations (`backend/alembic/versions/`). The same schema runs on SQLite (default) and PostgreSQL; both are tested (see [deployment.md](deployment.md#database)).

Portability choices:

- Primary keys are UUIDs (`Uuid` type: native on PostgreSQL, `CHAR(32)` on SQLite).
- Enums are stored as plain strings with a length limit (`native_enum=False`), so adding a status never needs `ALTER TYPE`.
- Timestamps are timezone-aware and always stored in UTC (`UTCDateTime`).
- Lists and structured data (education, highlights, match details, logs) use the generic `JSON` type.
- Constraint and index names follow a fixed naming convention, so migrations are reproducible on both engines.

## ER diagram

![ER diagram](er-diagram.png)

The Mermaid source is [er-diagram.mmd](er-diagram.mmd). It is generated from the models, so regenerate it after a schema change:

```bash
cd backend
python -m scripts.er_diagram > ../docs/er-diagram.mmd
```

## Tables

The 16 tables from the specification, plus `saved_searches`.

| Table | Purpose |
|---|---|
| `candidate_profile` | The single candidate's verified data: contact details, education, experience, projects, certifications, preferences. CGPA is stored as text, exactly as written. |
| `skills` | Canonical skill vocabulary (`normalized_name` is unique), shared by candidates and jobs. |
| `candidate_skills` | Which skills the candidate has, and where each came from (`manual`, `resume`). |
| `resumes` | Uploaded CV files (stored under a random name), the extracted text, parsed data and user corrections. |
| `job_sources` | Configured sources (Greenhouse, Lever, Ashby, Remotive, RSS, JSON API, career page, demo) with their JSON config. |
| `jobs` | Normalized postings. Unique per `(source_id, external_id)`; `fingerprint` and `duplicate_of_id` link the same job found on several sources. |
| `job_skills` | Skills extracted from each posting, flagged required or preferred. |
| `job_matches` | One score per job and profile: overall plus skill, title, location and experience components, the weights used and an explanation. |
| `sync_runs` | One row per source synchronization with counts and errors. A partial unique index allows only one `running` sync per source. |
| `saved_searches` | Named Job Discovery filter sets. |
| `applications` | One per job (`job_id` is unique, which is how "never apply twice" is enforced in the database). Status, dates, notes, submission method and confirmation. |
| `application_documents` | Every generated tailored resume, cover letter and answer set, versioned, with draft/approved status and truthfulness warnings. |
| `application_events` | Append-only history: status changes, notes, document generation, autofill and submission records. |
| `automation_runs` | Log of discovery, matching, preparation, autofill and submission runs, including evidence screenshots. |
| `reminders` | Deadline, interview and follow-up reminders, deduplicated by `dedupe_key`. |
| `notifications` | In-app notifications (new matches, sync failures, reminders), deduplicated by `dedupe_key`. |
| `settings` | Key/value user settings (match weights, thresholds, automation level). |

## Relationships

| Parent | Child | Cardinality | On delete | Notes |
|---|---|---|---|---|
| `candidate_profile` | `resumes` | 1 to many | cascade | `(profile_id, sha256)` is unique, so the same file can't be uploaded twice. |
| `candidate_profile` | `candidate_skills` | 1 to many | cascade | `(profile_id, skill_id)` is unique. |
| `skills` | `candidate_skills` | 1 to many | cascade | |
| `job_sources` | `jobs` | 1 to many | cascade | Removing a source removes its jobs. |
| `job_sources` | `sync_runs` | 1 to many | cascade | |
| `jobs` | `jobs` | self, many to 1 | set null | `duplicate_of_id` points at the first copy of a cross-posted job. |
| `jobs` | `job_skills` | 1 to many | cascade | `(job_id, skill_id)` is unique. |
| `skills` | `job_skills` | 1 to many | cascade | |
| `jobs` | `job_matches` | 1 to many | cascade | `(job_id, profile_id)` is unique: re-scoring updates in place. |
| `candidate_profile` | `job_matches` | 1 to many | cascade | |
| `jobs` | `applications` | 1 to 0..1 | restrict | A job with an application can't be deleted, which protects application history. |
| `candidate_profile` | `applications` | 1 to many | cascade | |
| `resumes` | `applications` | 0..1 to many | set null | The base resume chosen for the application. |
| `applications` | `application_documents` | 1 to many | cascade | |
| `resumes` | `application_documents` | 0..1 to many | set null | The resume a tailored document was built from. |
| `applications` | `application_events` | 1 to many | cascade | |
| `applications` | `reminders` | 0..1 to many | cascade | |
| `applications` | `automation_runs` | 0..1 to many | set null | Runs not tied to an application (discovery, matching) have no parent. |

`notifications`, `settings` and `saved_searches` are standalone. Every table that holds per-user data already hangs off `candidate_profile` or a table that does, so moving to multi-user SaaS means turning `candidate_profile` into a per-user row and adding a `user_id` to `job_sources`, `settings`, `saved_searches` and `notifications`.

## Migrations

```bash
cd backend
alembic upgrade head                              # create or update the schema
alembic revision --autogenerate -m "describe it"  # after changing models; review the file before committing
alembic check                                     # fails if models and migrations differ (run in CI)
```

The backend runs `alembic upgrade head` on startup when `AUTO_MIGRATE=true` (the default). Migrations only add or alter; none of them delete user data. SQLite migrations use Alembic batch mode so column changes work there too.
