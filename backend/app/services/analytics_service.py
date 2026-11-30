"""Analytics computed directly from database records (no estimates, no sample data)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import case, distinct, func, select
from sqlalchemy.orm import Session

from app.models import Application, ApplicationDocument, ApplicationEvent, Job, JobMatch, JobSource
from app.models.enums import PRE_SUBMISSION_STATUSES, ApplicationStatus, EventType
from app.services.settings_service import get_setting


def _ever_reached(db: Session, statuses: set[ApplicationStatus]) -> int:
    """Applications that are in, or have ever been moved to, one of *statuses* (uses event history)."""
    values = [s.value for s in statuses]
    via_events = select(ApplicationEvent.application_id).where(
        ApplicationEvent.event_type == EventType.STATUS_CHANGED, ApplicationEvent.to_status.in_(values)
    )
    current = select(Application.id).where(Application.status.in_(statuses))
    return db.scalar(select(func.count(distinct(Application.id))).where(Application.id.in_(via_events.union(current)))) or 0


def summary(db: Session) -> dict[str, Any]:
    threshold = float(get_setting(db, "match_threshold") or 60)
    active_jobs = select(Job.id).where(Job.duplicate_of_id.is_(None))
    total_jobs = db.scalar(select(func.count()).select_from(active_jobs.subquery())) or 0
    open_jobs = db.scalar(select(func.count(Job.id)).where(Job.duplicate_of_id.is_(None), Job.is_active.is_(True))) or 0
    duplicates = db.scalar(select(func.count(Job.id)).where(Job.duplicate_of_id.is_not(None))) or 0
    matching = (
        db.scalar(
            select(func.count(JobMatch.id))
            .join(Job, Job.id == JobMatch.job_id)
            .where(JobMatch.overall_score >= threshold, Job.is_active.is_(True))
        )
        or 0
    )
    total_apps = db.scalar(select(func.count(Application.id))) or 0
    saved = (
        db.scalar(select(func.count(Application.id)).where(Application.status.in_([ApplicationStatus.SAVED, ApplicationStatus.INTERESTED])))
        or 0
    )
    prepared = db.scalar(select(func.count(distinct(ApplicationDocument.application_id)))) or 0
    submitted = db.scalar(select(func.count(Application.id)).where(Application.applied_at.is_not(None))) or 0
    responded = _ever_reached(
        db, {ApplicationStatus.ASSESSMENT, ApplicationStatus.INTERVIEW, ApplicationStatus.OFFER, ApplicationStatus.REJECTED}
    )
    interviews = _ever_reached(db, {ApplicationStatus.INTERVIEW, ApplicationStatus.OFFER})
    offers = _ever_reached(db, {ApplicationStatus.OFFER})
    rejections = db.scalar(select(func.count(Application.id)).where(Application.status == ApplicationStatus.REJECTED)) or 0
    by_status = {s.value: 0 for s in ApplicationStatus}
    for status, count in db.execute(select(Application.status, func.count()).group_by(Application.status)).all():
        by_status[status.value if hasattr(status, "value") else status] = count
    avg_score = db.scalar(select(func.avg(JobMatch.overall_score)))
    return {
        "total_jobs_discovered": total_jobs,
        "open_jobs": open_jobs,
        "duplicates_prevented": duplicates,
        "jobs_matching_profile": matching,
        "match_threshold": threshold,
        "average_match_score": round(float(avg_score), 1) if avg_score is not None else None,
        "applications_total": total_apps,
        "jobs_saved": saved,
        "applications_prepared": prepared,
        "applications_submitted": submitted,
        "responses": responded,
        "interviews": interviews,
        "offers": offers,
        "rejections": rejections,
        "response_rate": round(100 * responded / submitted, 1) if submitted else None,
        "interview_conversion_rate": round(100 * interviews / submitted, 1) if submitted else None,
        "by_status": by_status,
        "pending_applications": sum(by_status[s.value] for s in PRE_SUBMISSION_STATUSES),
    }


def sources(db: Session) -> list[dict[str, Any]]:
    rows = db.execute(
        select(
            JobSource.id, JobSource.name, JobSource.source_type, func.count(Job.id), func.sum(case((Job.is_active.is_(True), 1), else_=0))
        )
        .outerjoin(Job, (Job.source_id == JobSource.id) & Job.duplicate_of_id.is_(None))
        .group_by(JobSource.id, JobSource.name, JobSource.source_type)
        .order_by(func.count(Job.id).desc())
    ).all()
    dup_rows = dict(
        db.execute(select(Job.source_id, func.count(Job.id)).where(Job.duplicate_of_id.is_not(None)).group_by(Job.source_id)).all()
    )
    app_rows = dict(
        db.execute(
            select(Job.source_id, func.count(Application.id)).join(Application, Application.job_id == Job.id).group_by(Job.source_id)
        ).all()
    )
    return [
        {
            "source_id": str(r[0]),
            "source": r[1],
            "type": r[2].value if hasattr(r[2], "value") else r[2],
            "jobs": r[3],
            "open_jobs": int(r[4] or 0),
            "duplicates": dup_rows.get(r[0], 0),
            "applications": app_rows.get(r[0], 0),
        }
        for r in rows
    ]


def activity(db: Session, weeks: int = 12) -> list[dict[str, Any]]:
    """Per ISO week: applications created, submitted, interviews scheduled and jobs discovered."""
    now = datetime.now(UTC)
    start = (now - timedelta(weeks=weeks - 1)).date()
    start = start - timedelta(days=start.weekday())
    buckets: dict[str, dict[str, Any]] = {}
    for i in range(weeks):
        day = start + timedelta(weeks=i)
        buckets[day.isoformat()] = {"week_start": day.isoformat(), "created": 0, "applied": 0, "interviews": 0, "discovered": 0}
    since = datetime.combine(start, datetime.min.time(), tzinfo=UTC)

    def week_key(dt: datetime) -> str:
        d = dt.astimezone(UTC).date()
        return (d - timedelta(days=d.weekday())).isoformat()

    for (created,) in db.execute(select(Application.created_at).where(Application.created_at >= since)).all():
        if (k := week_key(created)) in buckets:
            buckets[k]["created"] += 1
    for (applied,) in db.execute(select(Application.applied_at).where(Application.applied_at >= since)).all():
        if (k := week_key(applied)) in buckets:
            buckets[k]["applied"] += 1
    for (at,) in db.execute(
        select(ApplicationEvent.created_at).where(
            ApplicationEvent.event_type == EventType.STATUS_CHANGED,
            ApplicationEvent.to_status == ApplicationStatus.INTERVIEW.value,
            ApplicationEvent.created_at >= since,
        )
    ).all():
        if (k := week_key(at)) in buckets:
            buckets[k]["interviews"] += 1
    for (found,) in db.execute(
        select(Job.first_discovered_at).where(Job.first_discovered_at >= since, Job.duplicate_of_id.is_(None))
    ).all():
        if (k := week_key(found)) in buckets:
            buckets[k]["discovered"] += 1
    return list(buckets.values())
