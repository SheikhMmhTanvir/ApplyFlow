from __future__ import annotations

from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect

from app.database.base import Base
from app.database.migrate import upgrade_head

REQUIRED = {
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
    assert ("job_id",) in app_uniques | app_index_uniques
    sync_idx = {i["name"]: i for i in insp.get_indexes("sync_runs")}
    assert sync_idx["uq_sync_runs_one_running_per_source"]["unique"]
