"""Applications, documents, event history, automation runs, reminders, notifications and settings."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UTCDateTime, UUIDPrimaryKeyMixin, utcnow
from app.models.enums import (
    ApplicationStatus,
    AutomationKind,
    AutomationStatus,
    DocumentStatus,
    DocumentType,
    EventType,
    NotificationKind,
    ReminderKind,
    ReminderStatus,
)
from app.models.job import Job
from app.models.types import enum_column


class Application(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "applications"
    # Exactly one application record per job per user -> no duplicate applications.
    __table_args__ = (UniqueConstraint("profile_id", "job_id"),)

    job_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("jobs.id", ondelete="RESTRICT"), nullable=False, index=True)
    profile_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("candidate_profile.id", ondelete="CASCADE"), nullable=False, index=True)
    resume_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[ApplicationStatus] = mapped_column(enum_column(ApplicationStatus), default=ApplicationStatus.SAVED, index=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    match_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    applied_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    deadline: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    next_follow_up_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    interview_dates: Mapped[list[str]] = mapped_column(JSON, default=list)
    submission_method: Mapped[str] = mapped_column(String(30), default="")
    submission_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    submission_reference: Mapped[str] = mapped_column(String(500), default="")
    board_position: Mapped[int] = mapped_column(Integer, default=0)

    job: Mapped[Job] = relationship(lazy="joined")
    documents: Mapped[list[ApplicationDocument]] = relationship(
        back_populates="application", cascade="all, delete-orphan", passive_deletes=True
    )
    events: Mapped[list[ApplicationEvent]] = relationship(
        back_populates="application",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ApplicationEvent.created_at",
    )


class ApplicationDocument(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "application_documents"
    __table_args__ = (Index("ix_app_docs_app_type", "application_id", "doc_type"),)

    profile_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("candidate_profile.id", ondelete="CASCADE"), nullable=False, index=True)
    application_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("applications.id", ondelete="CASCADE"), nullable=False)
    source_resume_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True)
    doc_type: Mapped[DocumentType] = mapped_column(enum_column(DocumentType), nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1)
    title: Mapped[str] = mapped_column(String(300), default="")
    tone: Mapped[str] = mapped_column(String(30), default="")
    content: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    generated_by: Mapped[str] = mapped_column(String(50), default="template")
    status: Mapped[DocumentStatus] = mapped_column(enum_column(DocumentStatus), default=DocumentStatus.DRAFT)
    edited_by_user: Mapped[bool] = mapped_column(Boolean, default=False)
    warnings: Mapped[list[str]] = mapped_column(JSON, default=list)

    application: Mapped[Application] = relationship(back_populates="documents")


class ApplicationEvent(UUIDPrimaryKeyMixin, Base):
    """Append-only history. Events are never updated or deleted by the API."""

    __tablename__ = "application_events"

    profile_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("candidate_profile.id", ondelete="CASCADE"), nullable=False, index=True)

    application_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type: Mapped[EventType] = mapped_column(enum_column(EventType), nullable=False)
    from_status: Mapped[str] = mapped_column(String(32), default="")
    to_status: Mapped[str] = mapped_column(String(32), default="")
    message: Mapped[str] = mapped_column(Text, default="")
    data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False, index=True)

    application: Mapped[Application] = relationship(back_populates="events")


class AutomationRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "automation_runs"
    __table_args__ = (Index("ix_automation_runs_started", "started_at"),)

    profile_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("candidate_profile.id", ondelete="CASCADE"), nullable=False, index=True)
    kind: Mapped[AutomationKind] = mapped_column(enum_column(AutomationKind), nullable=False)
    status: Mapped[AutomationStatus] = mapped_column(enum_column(AutomationStatus), default=AutomationStatus.RUNNING)
    trigger: Mapped[str] = mapped_column(String(20), default="manual")
    application_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("applications.id", ondelete="SET NULL"), nullable=True, index=True
    )
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    log: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    result: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    error_message: Mapped[str] = mapped_column(Text, default="")
    evidence_path: Mapped[str] = mapped_column(String(500), default="")


class Reminder(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "reminders"
    __table_args__ = (Index("ix_reminders_due", "status", "due_at"),)

    profile_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("candidate_profile.id", ondelete="CASCADE"), nullable=False, index=True)

    application_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("applications.id", ondelete="CASCADE"), nullable=True, index=True
    )
    kind: Mapped[ReminderKind] = mapped_column(enum_column(ReminderKind), nullable=False)
    due_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    message: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[ReminderStatus] = mapped_column(enum_column(ReminderStatus), default=ReminderStatus.PENDING)
    notified_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    # Deterministic key (e.g. "deadline:<app_id>") so reminders are upserted, never duplicated.
    dedupe_key: Mapped[str | None] = mapped_column(String(200), nullable=True, unique=True)


class Notification(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_read", "read_at", "created_at"),
        UniqueConstraint("profile_id", "dedupe_key"),
    )

    profile_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("candidate_profile.id", ondelete="CASCADE"), nullable=False, index=True)
    kind: Mapped[NotificationKind] = mapped_column(enum_column(NotificationKind), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[str] = mapped_column(Text, default="")
    link: Mapped[str] = mapped_column(String(500), default="")
    read_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    emailed: Mapped[bool] = mapped_column(Boolean, default=False)
    dedupe_key: Mapped[str | None] = mapped_column(String(200), nullable=True)


class AppSetting(TimestampMixin, Base):
    """Instance-wide settings managed by admins (per-user preferences live in ``user_settings``)."""

    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON, nullable=True)
