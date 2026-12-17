"""Candidate profile, skills and resumes."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, ForeignKey, Index, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UTCDateTime, UUIDPrimaryKeyMixin
from app.models.enums import ParseStatus, RemotePreference
from app.models.types import enum_column


class CandidateProfile(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A user's candidate profile (exactly one per user)."""

    __tablename__ = "candidate_profile"

    # Nullable only for a profile created by the old single-user edition; it is claimed by the first admin.
    user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, unique=True)

    full_name: Mapped[str] = mapped_column(String(200), default="")
    email: Mapped[str] = mapped_column(String(320), default="")
    phone: Mapped[str] = mapped_column(String(50), default="")
    location: Mapped[str] = mapped_column(String(200), default="")
    linkedin_url: Mapped[str] = mapped_column(String(500), default="")
    github_url: Mapped[str] = mapped_column(String(500), default="")
    portfolio_url: Mapped[str] = mapped_column(String(500), default="")
    summary: Mapped[str] = mapped_column(Text, default="")

    university: Mapped[str] = mapped_column(String(300), default="")
    degree: Mapped[str] = mapped_column(String(300), default="")
    graduation_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Stored as text so the exact value the candidate typed is preserved (never rounded or changed).
    cgpa: Mapped[str] = mapped_column(String(20), default="")

    education: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    experience: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    projects: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    certifications: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)

    preferred_job_titles: Mapped[list[str]] = mapped_column(JSON, default=list)
    preferred_locations: Mapped[list[str]] = mapped_column(JSON, default=list)
    remote_preference: Mapped[RemotePreference] = mapped_column(enum_column(RemotePreference), default=RemotePreference.ANY)
    min_salary: Mapped[int | None] = mapped_column(Integer, nullable=True)
    salary_currency: Mapped[str] = mapped_column(String(10), default="")
    employment_types: Mapped[list[str]] = mapped_column(JSON, default=list)
    availability: Mapped[str] = mapped_column(String(200), default="")

    skills: Mapped[list[CandidateSkill]] = relationship(back_populates="profile", cascade="all, delete-orphan", lazy="selectin")
    resumes: Mapped[list[Resume]] = relationship(back_populates="profile", cascade="all, delete-orphan")


class Skill(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Canonical skill vocabulary shared by candidates and jobs."""

    __tablename__ = "skills"

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True, index=True)
    category: Mapped[str] = mapped_column(String(50), default="other")


class CandidateSkill(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "candidate_skills"
    __table_args__ = (UniqueConstraint("profile_id", "skill_id"),)

    profile_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("candidate_profile.id", ondelete="CASCADE"), nullable=False, index=True)
    skill_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("skills.id", ondelete="CASCADE"), nullable=False)
    source: Mapped[str] = mapped_column(String(20), default="manual")  # manual | resume

    profile: Mapped[CandidateProfile] = relationship(back_populates="skills")
    skill: Mapped[Skill] = relationship(lazy="joined")


class Resume(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """An uploaded original CV. The stored file is never modified."""

    __tablename__ = "resumes"
    __table_args__ = (
        UniqueConstraint("profile_id", "sha256"),
        Index("ix_resumes_profile_default", "profile_id", "is_default"),
    )

    profile_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("candidate_profile.id", ondelete="CASCADE"), nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(200), default="")
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    file_type: Mapped[str] = mapped_column(String(10), nullable=False)  # pdf | docx
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    extracted_text: Mapped[str] = mapped_column(Text, default="")
    parsed_data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    parse_status: Mapped[ParseStatus] = mapped_column(enum_column(ParseStatus), default=ParseStatus.PENDING)
    parse_error: Mapped[str] = mapped_column(Text, default="")
    parsed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    corrected_by_user: Mapped[bool] = mapped_column(Boolean, default=False)

    profile: Mapped[CandidateProfile] = relationship(back_populates="resumes")
