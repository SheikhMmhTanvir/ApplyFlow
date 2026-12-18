from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import AdminUser, DbSession
from app.core.exceptions import ConflictError
from app.integrations.registry import adapter_catalog
from app.models import JobSource, SyncRun
from app.schemas.job import SourceCreate, SourceOut, SourceUpdate, SyncRunOut
from app.services.job_discovery import validate_source_config
from app.services.job_service import source_by_id, source_job_counts

router = APIRouter(prefix="/jobs/sources", tags=["sources"])

PRESETS: list[dict[str, Any]] = [
    {
        "name": "Remotive - Software Development",
        "source_type": "remotive",
        "config": {"category": "software-dev", "search": "python"},
        "note": "Public API. Remotive asks for at most a few requests per day.",
    },
    {
        "name": "We Work Remotely - Back-End",
        "source_type": "rss",
        "config": {"url": "https://weworkremotely.com/categories/remote-back-end-programming-jobs.rss", "company_from_title": True},
        "note": "Public RSS feed.",
    },
    {
        "name": "Python.org Job Board",
        "source_type": "rss",
        "config": {"url": "https://www.python.org/jobs/feed/rss/"},
        "note": "Public RSS feed of the official Python job board.",
    },
    {
        "name": "Greenhouse board (enter the company's board token)",
        "source_type": "greenhouse",
        "config": {"board_token": "", "company_name": ""},
        "note": "Find the token in boards.greenhouse.io/<token> on the company's careers page.",
    },
    {
        "name": "Lever postings (enter the company's site name)",
        "source_type": "lever",
        "config": {"site": "", "company_name": ""},
        "note": "Find the site name in jobs.lever.co/<site>.",
    },
    {
        "name": "Ashby board (enter the company's board name)",
        "source_type": "ashby",
        "config": {"board_name": "", "company_name": ""},
        "note": "Find the board name in jobs.ashbyhq.com/<board>.",
    },
    {
        "name": "Workable board (enter the company's account)",
        "source_type": "workable",
        "config": {"account": "", "company_name": ""},
        "note": "Find the account in apply.workable.com/<account>. Many small Dhaka companies use Workable.",
    },
    {
        "name": "SmartRecruiters board (enter the company identifier)",
        "source_type": "smartrecruiters",
        "config": {"company": "", "company_name": ""},
        "note": "Find the identifier in careers.smartrecruiters.com/<company>, e.g. PolygonTechnology (Dhaka).",
    },
]


def _out(src: JobSource, counts: dict[uuid.UUID, int]) -> SourceOut:
    out = SourceOut.model_validate(src)
    out.job_count = counts.get(src.id, 0)
    return out


@router.get("", response_model=list[SourceOut])
def list_sources(_: AdminUser, db: DbSession) -> list[SourceOut]:
    """Admins only: regular users see jobs, not which feeds and boards the catalog is built from."""
    counts = source_job_counts(db)
    return [_out(s, counts) for s in db.scalars(select(JobSource).order_by(JobSource.created_at)).all()]


@router.get("/catalog")
def catalog(_: AdminUser) -> dict[str, Any]:
    return {"adapters": adapter_catalog(), "presets": PRESETS}


@router.get("/runs", response_model=list[SyncRunOut])
def sync_runs(_: AdminUser, db: DbSession, limit: int = Query(50, ge=1, le=200), source_id: uuid.UUID | None = None) -> list[SyncRunOut]:
    stmt = select(SyncRun).order_by(SyncRun.started_at.desc()).limit(limit)
    if source_id:
        stmt = stmt.where(SyncRun.source_id == source_id)
    out = []
    for run in db.scalars(stmt).all():
        item = SyncRunOut.model_validate(run)
        item.source_name = run.source.name
        out.append(item)
    return out


@router.post("", response_model=SourceOut, status_code=status.HTTP_201_CREATED)
def create_source(payload: SourceCreate, _: AdminUser, db: DbSession) -> SourceOut:
    config = validate_source_config(payload.source_type, payload.config)
    src = JobSource(
        name=payload.name.strip(),
        source_type=payload.source_type,
        config=config,
        enabled=payload.enabled,
        min_request_interval_seconds=payload.min_request_interval_seconds,
    )
    db.add(src)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("A source with this name already exists") from exc
    db.refresh(src)
    return _out(src, {})


@router.patch("/{source_id}", response_model=SourceOut)
def update_source(source_id: uuid.UUID, payload: SourceUpdate, _: AdminUser, db: DbSession) -> SourceOut:
    src = source_by_id(db, source_id)
    if payload.name is not None:
        src.name = payload.name.strip()
    if payload.config is not None:
        src.config = validate_source_config(src.source_type, payload.config)
    if payload.enabled is not None:
        src.enabled = payload.enabled
    if payload.min_request_interval_seconds is not None:
        src.min_request_interval_seconds = payload.min_request_interval_seconds
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("A source with this name already exists") from exc
    db.refresh(src)
    return _out(src, source_job_counts(db))
