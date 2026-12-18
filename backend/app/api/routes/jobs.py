from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import AI, AdminUser, DbSession, Pagination
from app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from app.models import SavedSearch
from app.models.enums import EmploymentType, ExperienceLevel, RemoteType
from app.schemas.common import Page, make_page
from app.schemas.job import (
    JobDetail,
    JobFilters,
    JobOut,
    MatchOut,
    MatchRequest,
    SavedSearchIn,
    SavedSearchOut,
    SyncRequest,
)
from app.services import job_service
from app.services.job_discovery import sync_sources
from app.services.job_matching import match_job
from app.services.profile_service import current_profile_id

router = APIRouter(prefix="/jobs", tags=["jobs"])


def job_filters(
    q: str | None = Query(None, max_length=200),
    title: str | None = Query(None, max_length=200),
    company: str | None = Query(None, max_length=200),
    location: str | None = Query(None, max_length=200),
    in_bangladesh: bool = False,
    remote_type: list[RemoteType] | None = Query(None),
    employment_type: list[EmploymentType] | None = Query(None),
    experience_level: list[ExperienceLevel] | None = Query(None),
    salary_min: int | None = Query(None, ge=0),
    skills: list[str] | None = Query(None),
    posted_after: datetime | None = None,
    deadline_before: datetime | None = None,
    source_id: list[uuid.UUID] | None = Query(None),
    min_score: float | None = Query(None, ge=0, le=100),
    include_inactive: bool = False,
    include_duplicates: bool = False,
    sort: str = Query("newest"),
) -> JobFilters:
    try:
        return JobFilters(**{k: v for k, v in locals().items()})
    except ValidationError as exc:
        raise ValidationAppError("Invalid job filters", details=exc.errors(include_url=False)) from exc


Filters = Annotated[JobFilters, Depends(job_filters)]


@router.get("", response_model=Page[JobOut])
def list_jobs(db: DbSession, filters: Filters, page: Pagination) -> dict[str, Any]:
    jobs, total = job_service.list_jobs(db, filters, page.offset, page.page_size)
    return make_page(job_service.jobs_to_out(db, jobs), total, page)


@router.post("/sync")
async def sync_jobs(_: AdminUser, payload: SyncRequest | None = None) -> dict[str, Any]:
    """Admins only: the job catalog is shared by all users."""
    results = await sync_sources(payload.source_ids if payload else None, trigger="manual")
    return {"results": results}


@router.get("/saved-searches", response_model=list[SavedSearchOut])
def list_saved_searches(db: DbSession) -> list[SavedSearchOut]:
    return [SavedSearchOut.model_validate(s) for s in db.scalars(select(SavedSearch).order_by(SavedSearch.name)).all()]


@router.post("/saved-searches", response_model=SavedSearchOut, status_code=status.HTTP_201_CREATED)
def create_saved_search(payload: SavedSearchIn, db: DbSession) -> SavedSearchOut:
    try:
        JobFilters.model_validate(payload.filters)
    except ValidationError as exc:
        raise ValidationAppError("Invalid filters", details=exc.errors(include_url=False)) from exc
    search = SavedSearch(profile_id=current_profile_id(db), name=payload.name.strip(), filters=payload.filters)
    db.add(search)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("A saved search with this name already exists") from exc
    db.refresh(search)
    return SavedSearchOut.model_validate(search)


@router.delete("/saved-searches/{search_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_saved_search(search_id: uuid.UUID, db: DbSession) -> None:
    search = db.get(SavedSearch, search_id)
    if search is None:
        raise NotFoundError("Saved search not found")
    db.delete(search)
    db.commit()


@router.get("/{job_id}", response_model=JobDetail)
def get_job(job_id: uuid.UUID, db: DbSession) -> JobDetail:
    return job_service.job_detail(db, job_service.get_job(db, job_id))


@router.post("/{job_id}/match", response_model=MatchOut)
async def match_one(job_id: uuid.UUID, db: DbSession, ai: AI, payload: MatchRequest | None = None) -> MatchOut:
    job = job_service.get_job(db, job_id)
    m = match_job(db, job)
    if payload and payload.include_ai_explanation:
        from app.services.profile_service import candidate_facts, get_profile

        facts = candidate_facts(get_profile(db))
        draft = m.details.get("explanation", "")
        text, by, warnings = await ai.polish(
            task="Explain this job match to the candidate in 2-3 plain sentences. Do not change any score.",
            draft=draft,
            facts=facts,
            context=f"{job.title} at {job.company}\n{job.description[:2000]}",
            max_tokens=250,
        )
        m.ai_explanation = text if by != "template" else ""
        if warnings:
            m.ai_explanation = ""
    db.commit()
    db.refresh(m)
    app = job_service.apps_by_job(db, [job.id]).get(job.id)
    return job_service.match_to_out(m, app.id if app else None)
