"""Job sources, jobs, job skills, matches and sync runs."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UTCDateTime, UUIDPrimaryKeyMixin, utcnow
from app.models.enums import EmploymentType, ExperienceLevel, RemoteType, SourceType, SyncStatus
from app.models.profile import Skill
from app.models.types import enum_column


class JobSource(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "job_sources"

    name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    source_type: Mapped[SourceType] = mapped_column(enum_column(SourceType), nullable=False)
    config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    min_request_interval_seconds: Mapped[float] = mapped_column(Float, default=1.0)
    last_synced_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    last_sync_status: Mapped[str] = mapped_column(String(20), default="")

    jobs: Mapped[list[Job]] = relationship(back_populates="source", cascade="all, delete-orphan", passive_deletes=True)
    sync_runs: Mapped[list[SyncRun]] = relationship(back_populates="source", cascade="all, delete-orphan", passive_deletes=True)


class Job(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("source_id", "external_id"),
        Index("ix_jobs_fingerprint", "fingerprint"),
        Index("ix_jobs_posted_at", "posted_at"),
        Index("ix_jobs_company_title", "company", "title"),
    )

    source_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("job_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    external_id: Mapped[str] = mapped_column(String(255), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    company: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    location: Mapped[str] = mapped_column(String(300), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    salary_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    salary_max: Mapped[int | None] = mapped_column(Integer, nullable=True)
    salary_currency: Mapped[str] = mapped_column(String(10), default="")
    salary_period: Mapped[str] = mapped_column(String(20), default="")
    employment_type: Mapped[EmploymentType] = mapped_column(enum_column(EmploymentType), default=EmploymentType.UNKNOWN, index=True)
    experience_level: Mapped[ExperienceLevel] = mapped_column(enum_column(ExperienceLevel), default=ExperienceLevel.UNKNOWN, index=True)
    remote_type: Mapped[RemoteType] = mapped_column(enum_column(RemoteType), default=RemoteType.UNKNOWN, index=True)
    required_years: Mapped[float | None] = mapped_column(Float, nullable=True)
    posted_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    deadline: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    apply_url: Mapped[str] = mapped_column(String(1000), default="")
    first_discovered_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), default="")
    fingerprint: Mapped[str] = mapped_column(String(64), default="")
    duplicate_of_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    raw: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    source: Mapped[JobSource] = relationship(back_populates="jobs", lazy="joined")
    skills: Mapped[list[JobSkill]] = relationship(back_populates="job", cascade="all, delete-orphan", lazy="selectin", passive_deletes=True)
    # The *current user's* match: tenant scoping (app.core.tenancy) filters job_matches by profile.
    # Loaded on access (not eagerly) so background jobs never load every user's match at once.
    match: Mapped[JobMatch | None] = relationship(
        back_populates="job", cascade="all, delete-orphan", uselist=False, lazy="select", passive_deletes=True
    )


class JobSkill(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "job_skills"
    __table_args__ = (UniqueConstraint("job_id", "skill_id"),)

    job_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    skill_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("skills.id", ondelete="CASCADE"), nullable=False, index=True)
    is_required: Mapped[bool] = mapped_column(Boolean, default=True)

    job: Mapped[Job] = relationship(back_populates="skills")
    skill: Mapped[Skill] = relationship(lazy="joined")


class JobMatch(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "job_matches"
    __table_args__ = (UniqueConstraint("job_id", "profile_id"), Index("ix_job_matches_score", "overall_score"))

    job_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False)
    profile_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("candidate_profile.id", ondelete="CASCADE"), nullable=False, index=True)
    overall_score: Mapped[float] = mapped_column(Float, nullable=False)
    skill_score: Mapped[float] = mapped_column(Float, nullable=False)
    title_score: Mapped[float] = mapped_column(Float, nullable=False)
    location_score: Mapped[float] = mapped_column(Float, nullable=False)
    experience_score: Mapped[float] = mapped_column(Float, nullable=False)
    weights: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    ai_explanation: Mapped[str] = mapped_column(Text, default="")
    notified: Mapped[bool] = mapped_column(Boolean, default=False)

    job: Mapped[Job] = relationship(back_populates="match")


class SyncRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "sync_runs"
    __table_args__ = (
        # At most one *running* sync per source: prevents duplicate concurrent synchronizations.
        Index(
            "uq_sync_runs_one_running_per_source",
            "source_id",
            unique=True,
            sqlite_where=text("status = 'running'"),
            postgresql_where=text("status = 'running'"),
        ),
        Index("ix_sync_runs_started_at", "started_at"),
    )

    source_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("job_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    status: Mapped[SyncStatus] = mapped_column(enum_column(SyncStatus), default=SyncStatus.RUNNING)
    trigger: Mapped[str] = mapped_column(String(20), default="manual")
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    fetched_count: Mapped[int] = mapped_column(Integer, default=0)
    created_count: Mapped[int] = mapped_column(Integer, default=0)
    updated_count: Mapped[int] = mapped_column(Integer, default=0)
    unchanged_count: Mapped[int] = mapped_column(Integer, default=0)
    duplicate_count: Mapped[int] = mapped_column(Integer, default=0)
    error_count: Mapped[int] = mapped_column(Integer, default=0)
    pages_fetched: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str] = mapped_column(Text, default="")

    source: Mapped[JobSource] = relationship(back_populates="sync_runs")


class SavedSearch(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "saved_searches"
    __table_args__ = (UniqueConstraint("profile_id", "name"),)

    profile_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("candidate_profile.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    filters: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
