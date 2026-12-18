"""Job search/filter queries and response serializers."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import NotFoundError
from app.models import Application, Job, JobMatch, JobSkill, JobSource, Skill
from app.schemas.application import ApplicationOut
from app.schemas.job import JobDetail, JobFilters, JobOut, MatchBrief, MatchOut
from app.services.skill_taxonomy import canonicalize, normalize_skill_name


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _like(col: Any, value: str) -> Any:
    return col.ilike(f"%{_escape_like(value.strip())}%", escape="\\")


# Words that mark a job as based in Bangladesh. Matched against the location text, so
# "Dhaka", "Gulshan, Dhaka" and "Chattogram, Bangladesh" all count. Kept to names that
# are unlikely to appear in foreign locations.
BANGLADESH_PLACES = (
    "bangladesh",
    "dhaka",
    "chittagong",
    "chattogram",
    "sylhet",
    "khulna",
    "rajshahi",
    "barishal",
    "barisal",
    "rangpur",
    "mymensingh",
    "comilla",
    "cumilla",
    "gazipur",
    "narayanganj",
    "savar",
    "bogura",
    "jessore",
    "jashore",
)


def build_job_query(f: JobFilters) -> Select[Any]:
    stmt = select(Job).outerjoin(JobMatch, JobMatch.job_id == Job.id)
    if not f.include_inactive:
        stmt = stmt.where(Job.is_active.is_(True))
    if not f.include_duplicates:
        stmt = stmt.where(Job.duplicate_of_id.is_(None))
    if f.q:
        terms = [t for t in f.q.split() if t][:8]
        for term in terms:
            stmt = stmt.where(
                or_(_like(Job.title, term), _like(Job.company, term), _like(Job.description, term), _like(Job.location, term))
            )
    if f.title:
        stmt = stmt.where(_like(Job.title, f.title))
    if f.company:
        stmt = stmt.where(_like(Job.company, f.company))
    if f.location:
        stmt = stmt.where(_like(Job.location, f.location))
    if f.in_bangladesh:
        stmt = stmt.where(or_(*(_like(Job.location, place) for place in BANGLADESH_PLACES)))
    if f.remote_type:
        stmt = stmt.where(Job.remote_type.in_(f.remote_type))
    if f.employment_type:
        stmt = stmt.where(Job.employment_type.in_(f.employment_type))
    if f.experience_level:
        stmt = stmt.where(Job.experience_level.in_(f.experience_level))
    if f.salary_min is not None:
        stmt = stmt.where(or_(Job.salary_max >= f.salary_min, and_(Job.salary_max.is_(None), Job.salary_min >= f.salary_min)))
    if f.skills:
        for name in f.skills[:10]:
            norm = normalize_skill_name(canonicalize(name))
            stmt = stmt.where(
                Job.id.in_(select(JobSkill.job_id).join(Skill, Skill.id == JobSkill.skill_id).where(Skill.normalized_name == norm))
            )
    if f.posted_after:
        stmt = stmt.where(Job.posted_at >= f.posted_after)
    if f.deadline_before:
        stmt = stmt.where(Job.deadline.is_not(None), Job.deadline <= f.deadline_before)
    if f.source_id:
        stmt = stmt.where(Job.source_id.in_(f.source_id))
    if f.min_score is not None:
        stmt = stmt.where(JobMatch.overall_score >= f.min_score)
    order = {
        "newest": [Job.posted_at.desc().nulls_last(), Job.first_discovered_at.desc()],
        "oldest": [Job.posted_at.asc().nulls_last()],
        "score": [JobMatch.overall_score.desc().nulls_last(), Job.posted_at.desc().nulls_last()],
        "deadline": [Job.deadline.asc().nulls_last()],
        "company": [Job.company.asc(), Job.title.asc()],
        "title": [Job.title.asc()],
        "salary": [func.coalesce(Job.salary_max, Job.salary_min).desc().nulls_last()],
        "discovered": [Job.first_discovered_at.desc()],
    }[f.sort]
    return stmt.order_by(*order, Job.id)


def list_jobs(db: Session, f: JobFilters, offset: int, limit: int) -> tuple[list[Job], int]:
    stmt = build_job_query(f)
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows = db.scalars(stmt.options(selectinload(Job.match)).offset(offset).limit(limit)).unique().all()
    return list(rows), total


def get_job(db: Session, job_id: uuid.UUID) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise NotFoundError("Job not found")
    return job


def apps_by_job(db: Session, job_ids: list[uuid.UUID]) -> dict[uuid.UUID, Application]:
    if not job_ids:
        return {}
    return {a.job_id: a for a in db.scalars(select(Application).where(Application.job_id.in_(job_ids))).all()}


def jobs_to_out(db: Session, jobs: list[Job]) -> list[JobOut]:
    apps = apps_by_job(db, [j.duplicate_of_id or j.id for j in jobs])
    return [job_to_out(j, apps.get(j.duplicate_of_id or j.id)) for j in jobs]


def job_to_out(job: Job, app: Application | None = None, detail: bool = False) -> JobOut:
    m = job.match
    data: dict[str, Any] = {
        "id": job.id,
        "source_id": job.source_id,
        "source_name": job.source.name,
        "source_type": job.source.source_type.value,
        "external_id": job.external_id,
        "title": job.title,
        "company": job.company,
        "location": job.location,
        "salary_min": job.salary_min,
        "salary_max": job.salary_max,
        "salary_currency": job.salary_currency,
        "salary_period": job.salary_period,
        "employment_type": job.employment_type,
        "experience_level": job.experience_level,
        "remote_type": job.remote_type,
        "required_years": job.required_years,
        "posted_at": job.posted_at,
        "deadline": job.deadline,
        "apply_url": job.apply_url,
        "first_discovered_at": job.first_discovered_at,
        "updated_at": job.updated_at,
        "is_active": job.is_active,
        "duplicate_of_id": job.duplicate_of_id,
        "required_skills": [s.skill.name for s in job.skills if s.is_required],
        "preferred_skills": [s.skill.name for s in job.skills if not s.is_required],
        "match": MatchBrief(
            id=m.id,
            overall_score=m.overall_score,
            skill_score=m.skill_score,
            title_score=m.title_score,
            location_score=m.location_score,
            experience_score=m.experience_score,
        )
        if m
        else None,
        "application_id": app.id if app else None,
        "application_status": app.status.value if app else None,
    }
    if detail:
        return JobDetail(**data, description=job.description)
    return JobOut(**data)


def job_detail(db: Session, job: Job) -> JobDetail:
    app = apps_by_job(db, [job.duplicate_of_id or job.id]).get(job.duplicate_of_id or job.id)
    out = job_to_out(job, app, detail=True)
    assert isinstance(out, JobDetail)
    conditions = [Job.duplicate_of_id == job.id]
    if job.duplicate_of_id:
        conditions += [Job.id == job.duplicate_of_id, and_(Job.duplicate_of_id == job.duplicate_of_id, Job.id != job.id)]
    dups = db.scalars(select(Job).where(or_(*conditions))).all()
    out.duplicates = [{"id": str(d.id), "source": d.source.name, "apply_url": d.apply_url} for d in dups]
    return out


def match_to_out(m: JobMatch, app_id: uuid.UUID | None = None) -> MatchOut:
    d = m.details or {}
    return MatchOut(
        id=m.id,
        job_id=m.job_id,
        job_title=m.job.title,
        company=m.job.company,
        location=m.job.location,
        remote_type=m.job.remote_type.value,
        overall_score=m.overall_score,
        skill_score=m.skill_score,
        title_score=m.title_score,
        location_score=m.location_score,
        experience_score=m.experience_score,
        weights=m.weights or {},
        matched_skills=d.get("matched_skills", []),
        missing_skills=d.get("missing_skills", []),
        matched_preferred_skills=d.get("matched_preferred_skills", []),
        missing_preferred_skills=d.get("missing_preferred_skills", []),
        required_qualifications=d.get("required_qualifications", []),
        experience_gaps=d.get("experience_gaps", []),
        location_compatibility=d.get("location_compatibility", ""),
        explanation=d.get("explanation", ""),
        ai_explanation=m.ai_explanation or "",
        application_id=app_id,
        updated_at=m.updated_at,
    )


def list_matches(db: Session, *, min_score: float | None, offset: int, limit: int) -> tuple[list[MatchOut], int]:
    stmt = select(JobMatch).join(Job, Job.id == JobMatch.job_id).where(Job.is_active.is_(True), Job.duplicate_of_id.is_(None))
    if min_score is not None:
        stmt = stmt.where(JobMatch.overall_score >= min_score)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(JobMatch.overall_score.desc(), JobMatch.id).offset(offset).limit(limit)).all()
    apps = apps_by_job(db, [m.job_id for m in rows])
    return [match_to_out(m, apps[m.job_id].id if m.job_id in apps else None) for m in rows], total


def application_to_out(app: Application) -> ApplicationOut:
    job = app.job
    return ApplicationOut(
        id=app.id,
        job_id=app.job_id,
        job_title=job.title,
        company=job.company,
        location=job.location,
        apply_url=job.apply_url,
        source_name=job.source.name,
        status=app.status,
        notes=app.notes,
        match_score=app.match_score if app.match_score is not None else (job.match.overall_score if job.match else None),
        applied_at=app.applied_at,
        deadline=app.deadline,
        next_follow_up_at=app.next_follow_up_at,
        interview_dates=app.interview_dates or [],
        submission_method=app.submission_method,
        submission_confirmed=app.submission_confirmed,
        submission_reference=app.submission_reference,
        resume_id=app.resume_id,
        board_position=app.board_position,
        document_count=len(app.documents),
        created_at=app.created_at,
        updated_at=app.updated_at,
    )


def source_job_counts(db: Session) -> dict[uuid.UUID, int]:
    return dict(db.execute(select(Job.source_id, func.count(Job.id)).where(Job.is_active.is_(True)).group_by(Job.source_id)).all())


def source_by_id(db: Session, source_id: uuid.UUID) -> JobSource:
    s = db.get(JobSource, source_id)
    if s is None:
        raise NotFoundError("Source not found")
    return s
