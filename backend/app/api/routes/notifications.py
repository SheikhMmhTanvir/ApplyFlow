from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.api.dependencies import DbSession, Pagination
from app.models import Notification, Reminder
from app.models.enums import ReminderStatus
from app.schemas.application import NotificationOut, NotificationUpdate
from app.schemas.common import make_page
from app.services.notification_service import mark_all_read, mark_read, process_due_reminders

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("")
def list_notifications(db: DbSession, page: Pagination, unread_only: bool = Query(False)) -> dict[str, Any]:
    stmt = select(Notification)
    if unread_only:
        stmt = stmt.where(Notification.read_at.is_(None))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    unread = db.scalar(select(func.count(Notification.id)).where(Notification.read_at.is_(None))) or 0
    rows = db.scalars(stmt.order_by(Notification.created_at.desc()).offset(page.offset).limit(page.page_size)).all()
    result = make_page([NotificationOut.model_validate(n) for n in rows], total, page)
    result["unread"] = unread
    return result


@router.patch("/{notification_id}/read", response_model=NotificationOut)
def read_notification(notification_id: uuid.UUID, db: DbSession, payload: NotificationUpdate | None = None) -> NotificationOut:
    return NotificationOut.model_validate(mark_read(db, notification_id, payload.read if payload else True))


@router.post("/read-all")
def read_all(db: DbSession) -> dict[str, int]:
    return {"updated": mark_all_read(db)}


@router.get("/reminders")
def upcoming_reminders(db: DbSession, limit: int = Query(20, ge=1, le=100)) -> list[dict[str, Any]]:
    rows = db.scalars(select(Reminder).where(Reminder.status == ReminderStatus.PENDING).order_by(Reminder.due_at).limit(limit)).all()
    return [
        {
            "id": str(r.id),
            "kind": r.kind.value,
            "due_at": r.due_at.isoformat(),
            "message": r.message,
            "application_id": str(r.application_id) if r.application_id else None,
        }
        for r in rows
    ]


@router.post("/reminders/process")
def process_reminders(db: DbSession) -> dict[str, int]:
    return {"delivered": process_due_reminders(db)}
