from __future__ import annotations

from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect

from app.database.base import Base
from app.database.migrate import upgrade_head

REQUIRED = {
    "users",
    "user_sessions",
    "auth_tokens",
    "ai_usage",
    "user_settings",
    "candidate_profile",
    "resumes",
    "skills",
    "candidate_skills",
    "job_sources",
    "jobs",
    "job_skills",
    "job_matches",
    "applications",
    "application_documents",
    "application_events",
    "sync_runs",
    "automation_runs",
    "reminders",
    "settings",
    "notifications",
}


def test_migrations_create_schema_matching_models(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path}/migrated.db"
    upgrade_head(url)
    engine = create_engine(url)
    tables = set(inspect(engine).get_table_names())
    assert REQUIRED <= tables and "alembic_version" in tables
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []
    upgrade_head(url)  # idempotent, never destroys data
    engine.dispose()


def test_key_constraints_exist(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path}/c.db"
    upgrade_head(url)
    insp = inspect(create_engine(url))
    uniques = {tuple(u["column_names"]) for u in insp.get_unique_constraints("jobs")}
    assert ("source_id", "external_id") in uniques
    app_uniques = {tuple(u["column_names"]) for u in insp.get_unique_constraints("applications")}
    app_index_uniques = {tuple(i["column_names"]) for i in insp.get_indexes("applications") if i["unique"]}
    assert ("profile_id", "job_id") in app_uniques | app_index_uniques  # one application per job per user
    sync_idx = {i["name"]: i for i in insp.get_indexes("sync_runs")}
    assert sync_idx["uq_sync_runs_one_running_per_source"]["unique"]


def test_upgrade_keeps_single_user_data_and_assigns_it(tmp_path: Path) -> None:
    """Data from the single-user edition survives the upgrade and belongs to the old profile."""
    import json
    import uuid

    from sqlalchemy import text

    from alembic import command
    from app.database.migrate import alembic_config

    url = f"sqlite:///{tmp_path}/legacy.db"
    command.upgrade(alembic_config(url), "0001")
    engine = create_engine(url)
    pid, src, job, app_id = (uuid.uuid4().hex for _ in range(4))
    now = "2026-01-01 00:00:00"
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO candidate_profile (id, full_name, email, phone, location, linkedin_url, github_url, portfolio_url, summary,"
                " university, degree, cgpa, education, experience, projects, certifications, preferred_job_titles,"
                " preferred_locations, remote_preference, salary_currency, employment_types, availability, created_at, updated_at)"
                " VALUES (:id, 'Old User', '', '', '', '', '', '', '', '', '', '', '[]', '[]', '[]', '[]', '[]', '[]', 'any', '', '[]', '',"
                " :now, :now)"
            ),
            {"id": pid, "now": now},
        )
        conn.execute(
            text(
                "INSERT INTO job_sources (id, name, source_type, config, enabled, min_request_interval_seconds, last_sync_status,"
                " created_at, updated_at) VALUES (:id, 'S', 'demo', '{}', 1, 1, '', :now, :now)"
            ),
            {"id": src, "now": now},
        )
        conn.execute(
            text(
                "INSERT INTO jobs (id, source_id, external_id, title, company, location, description, salary_currency, salary_period,"
                " employment_type, experience_level, remote_type, apply_url, first_discovered_at, last_seen_at, content_hash,"
                " fingerprint, is_active, raw, created_at, updated_at) VALUES (:id, :src, 'x', 'Dev', 'Co', '', '', '', '', 'unknown',"
                " 'unknown', 'unknown', '', :now, :now, '', '', 1, '{}', :now, :now)"
            ),
            {"id": job, "src": src, "now": now},
        )
        conn.execute(
            text(
                "INSERT INTO applications (id, job_id, profile_id, status, notes, interview_dates, submission_method,"
                " submission_confirmed, submission_reference, board_position, created_at, updated_at)"
                " VALUES (:id, :job, :pid, 'saved', '', '[]', '', 0, '', 0, :now, :now)"
            ),
            {"id": app_id, "job": job, "pid": pid, "now": now},
        )
        conn.execute(
            text(
                "INSERT INTO application_events (id, application_id, event_type, from_status, to_status, message, data, created_at)"
                " VALUES (:id, :app, 'created', '', 'saved', 'x', '{}', :now)"
            ),
            {"id": uuid.uuid4().hex, "app": app_id, "now": now},
        )
        conn.execute(
            text(
                "INSERT INTO notifications (id, kind, title, body, link, emailed, created_at, updated_at)"
                " VALUES (:id, 'info', 'hello', '', '', 0, :now, :now)"
            ),
            {"id": uuid.uuid4().hex, "now": now},
        )
        conn.execute(
            text("INSERT INTO settings (key, value, created_at, updated_at) VALUES ('match_threshold', :v, :now, :now)"),
            {"v": json.dumps(72), "now": now},
        )
    engine.dispose()
    upgrade_head(url)
    engine = create_engine(url)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT profile_id FROM application_events")).scalar() == pid
        assert conn.execute(text("SELECT profile_id FROM notifications")).scalar() == pid
        assert conn.execute(text("SELECT value FROM user_settings WHERE key='match_threshold'")).scalar() in (72, "72")
        assert conn.execute(text("SELECT count(*) FROM settings WHERE key='match_threshold'")).scalar() == 0
        assert conn.execute(text("SELECT user_id FROM candidate_profile")).scalar() is None  # claimed by the first admin later
    engine.dispose()


def test_startup_migration_keeps_app_logging(tmp_path: Path) -> None:
    """alembic.ini's logging config must not replace the app's handlers or hide INFO logs."""
    import logging

    root = logging.getLogger()
    handler = logging.StreamHandler()
    old_handlers, old_level = root.handlers[:], root.level
    root.handlers[:] = [handler]
    root.setLevel(logging.INFO)
    try:
        upgrade_head(f"sqlite:///{tmp_path}/logging.db", keep_app_logging=True)
        assert root.handlers == [handler]
        assert root.level == logging.INFO
    finally:
        root.handlers[:] = old_handlers
        root.setLevel(old_level)
