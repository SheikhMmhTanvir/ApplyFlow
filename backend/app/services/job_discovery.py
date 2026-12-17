"""Job discovery: run source adapters, normalize, deduplicate and persist jobs, log sync runs."""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from app.core.logging import get_logger
from app.core.tenancy import SYSTEM, set_session_tenant
from app.core.tenancy import _current as _tenant_var
from app.database.session import SessionLocal
from app.integrations.base import NormalizedJob, PoliteHttpClient, SourceConfigError, SourceFetchError
from app.integrations.registry import build_adapter, get_adapter_class
from app.models import Job, JobSkill, JobSource, SyncRun
from app.models.enums import NotificationKind, SourceType, SyncStatus
from app.services.normalization import content_hash, job_fingerprint, split_required_preferred
from app.services.skill_service import get_or_create_skills

logger = get_logger(__name__)

# Sources that return the complete set of open postings; jobs missing from a full sync are closed.
FULL_LISTING_TYPES = {
    SourceType.GREENHOUSE,
    SourceType.LEVER,
    SourceType.ASHBY,
    SourceType.WORKABLE,
    SourceType.SMARTRECRUITERS,
    SourceType.DEMO,
}
STALE_RUN_AFTER = timedelta(hours=2)


@dataclass
class PersistStats:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    duplicates: int = 0
    deactivated: int = 0
    touched_job_ids: list[uuid.UUID] = field(default_factory=list)


# ------------------------------------------------------------------------------------ sources
def admin_profile_ids(db: Session) -> list[uuid.UUID]:
    from app.models import CandidateProfile, User

    return list(
        db.scalars(
            select(CandidateProfile.id)
            .join(User, User.id == CandidateProfile.user_id)
            .where(User.is_admin.is_(True), User.is_active.is_(True))
        ).all()
    )


def validate_source_config(source_type: str, config: dict[str, Any]) -> dict[str, Any]:
    try:
        cls = get_adapter_class(source_type)
        return cls.validate_config(config).model_dump(mode="json")
    except (SourceConfigError, ValueError) as exc:
        raise ValidationAppError(f"Invalid source configuration: {exc}") from exc


def ensure_default_sources(db: Session) -> None:
    """Create the demo source on first start in demo mode (it can be disabled from the UI)."""
    if not get_settings().DEMO_MODE:
        return
    exists = db.scalars(select(JobSource).where(JobSource.source_type == SourceType.DEMO)).first()
    if not exists:
        db.add(
            JobSource(
                name="ApplyFlow Demo Jobs",
                source_type=SourceType.DEMO,
                config={"limit": 100},
                enabled=True,
                min_request_interval_seconds=0,
            )
        )
        db.commit()


def recover_stale_runs(db: Session) -> int:
    """Mark sync runs left 'running' by a crash as failed so the source can sync again."""
    cutoff = datetime.now(UTC) - STALE_RUN_AFTER
    result = db.execute(
        update(SyncRun)
        .where(SyncRun.status == SyncStatus.RUNNING, SyncRun.started_at < cutoff)
        .values(status=SyncStatus.FAILED, finished_at=datetime.now(UTC), error_message="Interrupted (process stopped)")
    )
    db.commit()
    return result.rowcount or 0


# -------------------------------------------------------------------------------- persistence
def _job_skill_rows(db: Session, nj: NormalizedJob) -> list[JobSkill]:
    required, preferred = split_required_preferred(nj.description)
    from app.services.skill_taxonomy import extract_skills

    for s in extract_skills(nj.title):
        if s not in required and s not in preferred:
            required.append(s)
    rows: list[JobSkill] = []
    skills = get_or_create_skills(db, required + preferred)
    preferred_set = {p.lower() for p in preferred}
    for skill in skills:
        rows.append(JobSkill(skill_id=skill.id, is_required=skill.name.lower() not in preferred_set))
    return rows


def _hash(nj: NormalizedJob) -> str:
    return content_hash(
        nj.title,
        nj.company,
        nj.location,
        nj.description,
        nj.salary_min,
        nj.salary_max,
        nj.apply_url,
        nj.deadline,
        nj.employment_type,
        nj.remote_type,
    )


_UPDATABLE = (
    "title",
    "company",
    "location",
    "description",
    "salary_min",
    "salary_max",
    "salary_currency",
    "salary_period",
    "employment_type",
    "experience_level",
    "remote_type",
    "required_years",
    "posted_at",
    "deadline",
    "apply_url",
    "raw",
)


def persist_jobs(db: Session, source: JobSource, jobs: list[NormalizedJob], *, full_listing: bool) -> PersistStats:
    stats = PersistStats()
    now = datetime.now(UTC)
    seen: set[str] = set()
    existing = {j.external_id: j for j in db.scalars(select(Job).where(Job.source_id == source.id)).all()}
    for nj in jobs:
        if nj.external_id in seen:
            stats.duplicates += 1  # same posting listed twice within one response
            continue
        seen.add(nj.external_id)
        digest = _hash(nj)
        job = existing.get(nj.external_id)
        if job is not None:
            job.last_seen_at = now
            job.is_active = True
            if job.content_hash == digest:
                stats.unchanged += 1
                continue
            for attr in _UPDATABLE:
                setattr(job, attr, getattr(nj, attr))
            job.content_hash = digest
            job.fingerprint = job_fingerprint(nj.company, nj.title, nj.location)
            job.skills.clear()
            db.flush()
            job.skills.extend(_job_skill_rows(db, nj))
            stats.updated += 1
            stats.touched_job_ids.append(job.id)
            continue
        fingerprint = job_fingerprint(nj.company, nj.title, nj.location)
        original = db.scalars(
            select(Job).where(Job.fingerprint == fingerprint, Job.duplicate_of_id.is_(None), Job.is_active.is_(True))
        ).first()
        job = Job(
            source_id=source.id,
            external_id=nj.external_id,
            content_hash=digest,
            fingerprint=fingerprint,
            first_discovered_at=now,
            last_seen_at=now,
            duplicate_of_id=original.id if original else None,
            **{attr: getattr(nj, attr) for attr in _UPDATABLE},
        )
        job.skills = _job_skill_rows(db, nj)
        db.add(job)
        db.flush()
        existing[nj.external_id] = job
        if original:
            stats.duplicates += 1
        else:
            stats.created += 1
            stats.touched_job_ids.append(job.id)
    if full_listing:
        for ext_id, job in existing.items():
            if ext_id not in seen and job.is_active:
                job.is_active = False
                stats.deactivated += 1
    db.flush()
    return stats


# ------------------------------------------------------------------------------------ syncing
def _start_run(source_id: uuid.UUID, trigger: str) -> tuple[uuid.UUID, str, dict[str, Any], float, str]:
    with SessionLocal() as db:
        source = db.get(JobSource, source_id)
        if source is None:
            raise NotFoundError("Source not found")
        run = SyncRun(source_id=source.id, trigger=trigger, status=SyncStatus.RUNNING)
        db.add(run)
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise ConflictError(f"A sync for '{source.name}' is already running") from exc
        return run.id, str(source.source_type), dict(source.config or {}), source.min_request_interval_seconds, source.name


def _finish_run(
    run_id: uuid.UUID, *, jobs: list[NormalizedJob] | None, pages: int, parse_errors: list[str], skipped: list[str], error: str | None
) -> dict[str, Any]:
    from app.services.job_matching import match_jobs_all_profiles
    from app.services.notification_service import notify

    with SessionLocal() as db:
        run = db.get(SyncRun, run_id)
        assert run is not None
        source = db.get(JobSource, run.source_id)
        assert source is not None
        stats = PersistStats()
        try:
            if jobs is not None:
                stats = persist_jobs(db, source, jobs, full_listing=source.source_type in FULL_LISTING_TYPES and not parse_errors)
        except Exception as exc:  # noqa: BLE001 - record and continue, never leave run 'running'
            db.rollback()
            logger.exception("Persisting jobs failed", extra={"source": source.name})
            error = f"Persisting jobs failed: {type(exc).__name__}"
            run = db.get(SyncRun, run_id)
            source = db.get(JobSource, run.source_id) if run else None
            assert run is not None and source is not None
        now = datetime.now(UTC)
        run.finished_at = now
        run.pages_fetched = pages
        run.fetched_count = len(jobs or [])
        run.created_count = stats.created
        run.updated_count = stats.updated
        run.unchanged_count = stats.unchanged
        run.duplicate_count = stats.duplicates
        run.error_count = len(parse_errors) + (1 if error else 0)
        messages = ([error] if error else []) + parse_errors[:20] + [f"skipped: {s}" for s in skipped[:20]]
        run.error_message = "\n".join(messages)[:5000]
        if error:
            run.status = SyncStatus.FAILED
        elif parse_errors:
            run.status = SyncStatus.PARTIAL
        else:
            run.status = SyncStatus.SUCCESS
        source.last_synced_at = now
        source.last_sync_status = run.status.value
        if run.status == SyncStatus.FAILED:
            for admin_pid in admin_profile_ids(db):
                notify(
                    db,
                    NotificationKind.SYNC_FAILED,
                    f"Job sync failed: {source.name}",
                    error or "",
                    link="/admin",
                    dedupe_key=f"syncfail:{run.id}",
                    profile_id=admin_pid,
                )
        db.commit()
        matched = match_jobs_all_profiles(db, stats.touched_job_ids) if stats.touched_job_ids else 0
        summary = {
            "run_id": str(run.id),
            "source_id": str(source.id),
            "source": source.name,
            "status": run.status.value,
            "fetched": run.fetched_count,
            "created": stats.created,
            "updated": stats.updated,
            "unchanged": stats.unchanged,
            "duplicates": stats.duplicates,
            "deactivated": stats.deactivated,
            "pages": pages,
            "errors": messages,
            "matched": matched,
        }
        # "created" (and a few other names) are reserved LogRecord attributes: passing them in
        # `extra` raises KeyError and used to crash every sync once INFO logging was on.
        log_fields = {("jobs_" + k if k in {"created", "updated", "unchanged"} else k): v for k, v in summary.items() if k != "errors"}
        logger.info("Sync finished", extra=log_fields)
        return summary


async def sync_source(source_id: uuid.UUID, trigger: str = "manual", client: PoliteHttpClient | None = None) -> dict[str, Any]:
    # The job catalog is shared: syncing always runs as the system, whoever triggered it,
    # so new jobs are scored for every user.
    token = _tenant_var.set(SYSTEM)
    try:
        return await _sync_source(source_id, trigger, client)
    finally:
        _tenant_var.reset(token)


async def _sync_source(source_id: uuid.UUID, trigger: str, client: PoliteHttpClient | None) -> dict[str, Any]:
    run_id, source_type, config, interval, name = await run_in_threadpool(_start_run, source_id, trigger)
    http = client or PoliteHttpClient(min_interval=interval)
    try:
        adapter = build_adapter(source_type, config, http)
        result = await adapter.fetch()
    except (SourceFetchError, SourceConfigError, ValueError) as exc:
        logger.warning("Source fetch failed", extra={"source": name, "error": str(exc)})
        return await run_in_threadpool(_finish_run, run_id, jobs=None, pages=0, parse_errors=[], skipped=[], error=str(exc))
    except Exception as exc:  # noqa: BLE001
        logger.exception("Unexpected adapter failure", extra={"source": name})
        return await run_in_threadpool(
            _finish_run, run_id, jobs=None, pages=0, parse_errors=[], skipped=[], error=f"Unexpected error: {type(exc).__name__}"
        )
    finally:
        if client is None:
            await http.aclose()
    return await run_in_threadpool(
        _finish_run,
        run_id,
        jobs=result.jobs,
        pages=result.pages_fetched,
        parse_errors=result.parse_errors,
        skipped=result.skipped,
        error=None,
    )


async def sync_sources(source_ids: list[uuid.UUID] | None = None, trigger: str = "manual", concurrency: int = 3) -> list[dict[str, Any]]:
    def _ids() -> list[uuid.UUID]:
        with SessionLocal() as db:
            set_session_tenant(db, SYSTEM)
            stmt = select(JobSource.id).where(JobSource.enabled.is_(True))
            if source_ids:
                stmt = select(JobSource.id).where(JobSource.id.in_(source_ids))
            return list(db.scalars(stmt).all())

    ids = await run_in_threadpool(_ids)
    sem = asyncio.Semaphore(concurrency)

    async def _one(sid: uuid.UUID) -> dict[str, Any]:
        async with sem:
            try:
                return await sync_source(sid, trigger)
            except ConflictError as exc:
                return {"source_id": str(sid), "status": "skipped", "errors": [exc.message]}

    return list(await asyncio.gather(*(_one(i) for i in ids)))
