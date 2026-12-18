"""Admin panel API: users, usage, the shared job catalog and its sources."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import AdminUser, Pagination, SystemDb
from app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from app.models import AIUsage, Application, Job, JobSource, Resume, SyncRun, User
from app.models.enums import SourceType
from app.schemas.common import make_page
from app.schemas.job import SyncRequest
from app.services.job_discovery import sync_sources, validate_source_config
from app.services.usage_service import limit_for, today

router = APIRouter(prefix="/admin", tags=["admin"])


class UserUpdate(BaseModel):
    is_active: bool | None = None
    is_admin: bool | None = None
    # null = use the default limit; 0 = unlimited
    ai_daily_limit: int | None = Field(None, ge=0, le=10_000)
    reset_ai_limit: bool = False


class SourceImportItem(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    source_type: SourceType
    config: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True
    min_request_interval_seconds: float = Field(1.0, ge=0, le=60)


class SourceImport(BaseModel):
    sources: list[SourceImportItem] = Field(max_length=1000)


@router.get("/stats")
def stats(_: AdminUser, db: SystemDb) -> dict[str, Any]:
    week = datetime.now(UTC) - timedelta(days=7)
    count = lambda stmt: db.scalar(stmt) or 0  # noqa: E731
    return {
        "users": count(select(func.count(User.id))),
        "verified_users": count(select(func.count(User.id)).where(User.email_verified_at.is_not(None))),
        "active_users_7d": count(select(func.count(User.id)).where(User.last_login_at >= week)),
        "new_users_7d": count(select(func.count(User.id)).where(User.created_at >= week)),
        "disabled_users": count(select(func.count(User.id)).where(User.is_active.is_(False))),
        "jobs_active": count(select(func.count(Job.id)).where(Job.is_active.is_(True), Job.duplicate_of_id.is_(None))),
        "sources": count(select(func.count(JobSource.id))),
        "sources_enabled": count(select(func.count(JobSource.id)).where(JobSource.enabled.is_(True))),
        "applications": count(select(func.count(Application.id))),
        "resumes": count(select(func.count(Resume.id))),
        "ai_requests_today": count(select(func.coalesce(func.sum(AIUsage.count), 0)).where(AIUsage.day == today())),
        "last_sync_at": (db.scalar(select(func.max(SyncRun.started_at))) or None),
    }


def _user_row(user: User, used: int) -> dict[str, Any]:
    return {
        "id": str(user.id),
        "email": user.email,
        "is_admin": user.is_admin,
        "is_active": user.is_active,
        "email_verified": user.email_verified,
        "created_at": user.created_at.isoformat() if user.created_at else None,
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
        "ai_daily_limit": limit_for(user),
        "ai_limit_is_custom": user.ai_daily_limit is not None,
        "ai_used_today": used,
    }


@router.get("/users")
def list_users(_: AdminUser, db: SystemDb, page: Pagination, q: str | None = Query(None, max_length=200)) -> dict[str, Any]:
    stmt = select(User)
    if q:
        stmt = stmt.where(User.email.contains(q.strip().lower()))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    users = db.scalars(stmt.order_by(User.created_at.desc()).offset(page.offset).limit(page.page_size)).all()
    usage = dict(
        db.execute(select(AIUsage.user_id, AIUsage.count).where(AIUsage.day == today(), AIUsage.user_id.in_([u.id for u in users]))).all()
    )
    return make_page([_user_row(u, usage.get(u.id, 0)) for u in users], total, page)


@router.patch("/users/{user_id}")
def update_user(user_id: uuid.UUID, payload: UserUpdate, admin: AdminUser, db: SystemDb) -> dict[str, Any]:
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found")
    if user.id == admin.id and (payload.is_admin is False or payload.is_active is False):
        raise ConflictError("You cannot remove your own admin rights or disable your own account.")
    if payload.is_active is not None:
        user.is_active = payload.is_active
        if not payload.is_active:
            from app.services.auth_service import revoke_sessions

            revoke_sessions(db, user)
    if payload.is_admin is not None:
        user.is_admin = payload.is_admin
    if payload.reset_ai_limit:
        user.ai_daily_limit = None
    elif "ai_daily_limit" in payload.model_fields_set:
        user.ai_daily_limit = payload.ai_daily_limit
    db.commit()
    used = db.scalar(select(AIUsage.count).where(AIUsage.user_id == user.id, AIUsage.day == today())) or 0
    return _user_row(user, used)


@router.post("/sources/import")
def import_sources(payload: SourceImport, _: AdminUser, db: SystemDb) -> dict[str, Any]:
    """Bulk-add sources (e.g. applyflow-sources.json). Existing names are skipped, invalid configs reported."""
    existing = {n.lower() for n in db.scalars(select(JobSource.name)).all()}
    created, skipped, invalid = [], [], []
    for item in payload.sources:
        name = item.name.strip()
        if name.lower() in existing:
            skipped.append(name)
            continue
        try:
            config = validate_source_config(item.source_type.value, item.config)
        except ValidationAppError as exc:
            invalid.append({"name": name, "error": exc.message})
            continue
        db.add(
            JobSource(
                name=name,
                source_type=item.source_type,
                config=config,
                enabled=item.enabled,
                min_request_interval_seconds=item.min_request_interval_seconds,
            )
        )
        existing.add(name.lower())
        created.append(name)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("Import failed because of a duplicate source name; nothing was added.") from exc
    return {"created": len(created), "skipped_existing": skipped, "invalid": invalid}


@router.delete("/sources/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_source(source_id: uuid.UUID, _: AdminUser, db: SystemDb) -> None:
    """Delete a source. Refused when users have applications for its jobs (disable it instead)."""
    src = db.get(JobSource, source_id)
    if src is None:
        raise NotFoundError("Source not found")
    in_use = db.scalar(select(func.count(Application.id)).join(Job, Job.id == Application.job_id).where(Job.source_id == src.id)) or 0
    if in_use:
        raise ConflictError(f"{in_use} saved/tracked applications use jobs from this source. Disable it instead of deleting.")
    db.delete(src)
    db.commit()


@router.post("/sync")
async def sync_all(_: AdminUser, payload: SyncRequest | None = None) -> dict[str, Any]:
    """Body is optional: {} (or none) syncs every enabled source, {"source_ids": [...]} only those."""
    results = await sync_sources((payload.source_ids if payload else None) or None, trigger="admin")
    return {"results": results}


@router.get("/sources/problems")
def failing_sources(_: AdminUser, db: SystemDb) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(JobSource)
        .where(or_(JobSource.last_sync_status == "failed", JobSource.last_sync_status == "partial"))
        .order_by(JobSource.name)
    ).all()
    return [
        {
            "id": str(s.id),
            "name": s.name,
            "status": s.last_sync_status,
            "last_synced_at": s.last_synced_at.isoformat() if s.last_synced_at else None,
        }
        for s in rows
    ]
