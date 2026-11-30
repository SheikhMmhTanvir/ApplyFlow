"""In-app notifications, reminders and optional (free) SMTP email delivery."""

from __future__ import annotations

import smtplib
import uuid
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import NotFoundError
from app.core.logging import get_logger
from app.models import Application, Notification, Reminder
from app.models.enums import NotificationKind, ReminderKind, ReminderStatus

logger = get_logger(__name__)

DEADLINE_LEAD = timedelta(days=2)
INTERVIEW_LEAD = timedelta(days=1)


def notify(
    db: Session, kind: NotificationKind, title: str, body: str = "", *, link: str = "", dedupe_key: str | None = None
) -> Notification | None:
    """Create an in-app notification. A repeated ``dedupe_key`` is ignored (no duplicates)."""
    if dedupe_key and db.scalars(select(Notification.id).where(Notification.dedupe_key == dedupe_key)).first():
        return None
    n = Notification(kind=kind, title=title[:300], body=body[:4000], link=link[:500], dedupe_key=dedupe_key)
    try:
        with db.begin_nested():
            db.add(n)
    except IntegrityError:
        return None
    return n


def mark_read(db: Session, notification_id: uuid.UUID, read: bool = True) -> Notification:
    n = db.get(Notification, notification_id)
    if n is None:
        raise NotFoundError("Notification not found")
    n.read_at = datetime.now(UTC) if read else None
    db.commit()
    return n


def mark_all_read(db: Session) -> int:
    now = datetime.now(UTC)
    rows = db.scalars(select(Notification).where(Notification.read_at.is_(None))).all()
    for n in rows:
        n.read_at = now
    db.commit()
    return len(rows)


def _upsert_reminder(db: Session, key: str, kind: ReminderKind, due: datetime | None, message: str, application_id: uuid.UUID) -> None:
    existing = db.scalars(select(Reminder).where(Reminder.dedupe_key == key)).first()
    if due is None:
        if existing and existing.status == ReminderStatus.PENDING:
            existing.status = ReminderStatus.DISMISSED
        return
    if existing is None:
        db.add(Reminder(dedupe_key=key, kind=kind, due_at=due, message=message, application_id=application_id))
    elif existing.due_at != due or existing.message != message:
        existing.due_at, existing.message = due, message
        existing.status, existing.notified_at = ReminderStatus.PENDING, None


def sync_application_reminders(db: Session, app: Application) -> None:
    """Keep deadline / interview / follow-up reminders in step with an application's dates."""
    label = f"{app.job.title} at {app.job.company}"
    from app.models.enums import PRE_SUBMISSION_STATUSES

    deadline_due = app.deadline - DEADLINE_LEAD if app.deadline and app.status in PRE_SUBMISSION_STATUSES else None
    _upsert_reminder(
        db,
        f"deadline:{app.id}",
        ReminderKind.DEADLINE,
        deadline_due,
        f"Application deadline for {label} is {app.deadline:%Y-%m-%d %H:%M} UTC" if app.deadline else "",
        app.id,
    )
    _upsert_reminder(
        db, f"followup:{app.id}", ReminderKind.FOLLOW_UP, app.next_follow_up_at, f"Follow up on your application: {label}", app.id
    )
    for idx, raw in enumerate(app.interview_dates or []):
        try:
            when = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        except ValueError:
            continue
        when = when if when.tzinfo else when.replace(tzinfo=UTC)
        _upsert_reminder(
            db,
            f"interview:{app.id}:{idx}",
            ReminderKind.INTERVIEW,
            when - INTERVIEW_LEAD,
            f"Interview for {label} on {when:%Y-%m-%d %H:%M} UTC",
            app.id,
        )
    db.flush()


_KIND_MAP = {
    ReminderKind.DEADLINE: NotificationKind.DEADLINE,
    ReminderKind.INTERVIEW: NotificationKind.INTERVIEW,
    ReminderKind.FOLLOW_UP: NotificationKind.FOLLOW_UP,
    ReminderKind.CUSTOM: NotificationKind.INFO,
}


def process_due_reminders(db: Session, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    due = db.scalars(select(Reminder).where(Reminder.status == ReminderStatus.PENDING, Reminder.due_at <= now)).all()
    for r in due:
        notify(
            db,
            _KIND_MAP[r.kind],
            r.message or f"{r.kind.value} reminder",
            "",
            link=f"/applications?focus={r.application_id}" if r.application_id else "",
            dedupe_key=f"reminder:{r.id}:{r.due_at.isoformat()}",
        )
        r.status, r.notified_at = ReminderStatus.SENT, now
    db.commit()
    send_pending_emails(db)
    return len(due)


def email_enabled() -> bool:
    s = get_settings()
    return bool(s.SMTP_HOST and s.NOTIFY_EMAIL_TO and s.SMTP_FROM)


def send_pending_emails(db: Session) -> int:
    """Optional: email unsent notifications via any SMTP server (e.g. a free Gmail app password)."""
    if not email_enabled():
        return 0
    s = get_settings()
    pending = db.scalars(select(Notification).where(Notification.emailed.is_(False)).limit(50)).all()
    if not pending:
        return 0
    try:
        with smtplib.SMTP(s.SMTP_HOST, s.SMTP_PORT, timeout=20) as smtp:
            smtp.starttls()
            if s.SMTP_USERNAME:
                smtp.login(s.SMTP_USERNAME, s.SMTP_PASSWORD.get_secret_value())
            for n in pending:
                msg = EmailMessage()
                msg["Subject"] = f"[ApplyFlow] {n.title}"
                msg["From"], msg["To"] = s.SMTP_FROM, s.NOTIFY_EMAIL_TO
                msg.set_content(f"{n.title}\n\n{n.body}\n\n{s.FRONTEND_URL.rstrip('/')}{n.link}")
                smtp.send_message(msg)
                n.emailed = True
        db.commit()
    except (OSError, smtplib.SMTPException) as exc:
        logger.warning("Email delivery failed", extra={"error": type(exc).__name__})
        db.rollback()
        return 0
    return len(pending)
