"""Job, source, match and saved-search schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models.enums import EmploymentType, ExperienceLevel, RemoteType, SourceType, SyncStatus
from app.schemas.common import ORMModel


class SourceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    source_type: SourceType
    config: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True
    min_request_interval_seconds: float = Field(default=1.0, ge=0, le=60)


class SourceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    config: dict[str, Any] | None = None
    enabled: bool | None = None
    min_request_interval_seconds: float | None = Field(default=None, ge=0, le=60)


class SourceOut(ORMModel):
    id: uuid.UUID
    name: str
    source_type: SourceType
    config: dict[str, Any]
    enabled: bool
    min_request_interval_seconds: float
    last_synced_at: datetime | None
    last_sync_status: str
    job_count: int = 0
    created_at: datetime


class SyncRunOut(ORMModel):
    id: uuid.UUID
    source_id: uuid.UUID
    source_name: str = ""
    status: SyncStatus
    trigger: str
    started_at: datetime
    finished_at: datetime | None
    fetched_count: int
    created_count: int
    updated_count: int
    unchanged_count: int
    duplicate_count: int
    error_count: int
    pages_fetched: int
    error_message: str


class SyncRequest(BaseModel):
    source_ids: list[uuid.UUID] | None = None


class MatchBrief(BaseModel):
    id: uuid.UUID
    overall_score: float
    skill_score: float
    title_score: float
    location_score: float
    experience_score: float


class JobOut(BaseModel):
    id: uuid.UUID
    source_id: uuid.UUID
    source_name: str
    source_type: str
    external_id: str
    title: str
    company: str
    location: str
    salary_min: int | None
    salary_max: int | None
    salary_currency: str
    salary_period: str
    employment_type: EmploymentType
    experience_level: ExperienceLevel
    remote_type: RemoteType
    required_years: float | None
    posted_at: datetime | None
    deadline: datetime | None
    apply_url: str
    first_discovered_at: datetime
    updated_at: datetime
    is_active: bool
    duplicate_of_id: uuid.UUID | None
    required_skills: list[str]
    preferred_skills: list[str]
    match: MatchBrief | None
    application_id: uuid.UUID | None = None
    application_status: str | None = None


class JobDetail(JobOut):
    description: str
    duplicates: list[dict[str, Any]] = Field(default_factory=list)


class JobFilters(BaseModel):
    q: str | None = Field(default=None, max_length=200)
    title: str | None = Field(default=None, max_length=200)
    company: str | None = Field(default=None, max_length=200)
    location: str | None = Field(default=None, max_length=200)
    in_bangladesh: bool = False
    remote_type: list[RemoteType] | None = None
    employment_type: list[EmploymentType] | None = None
    experience_level: list[ExperienceLevel] | None = None
    salary_min: int | None = Field(default=None, ge=0)
    skills: list[str] | None = None
    posted_after: datetime | None = None
    deadline_before: datetime | None = None
    source_id: list[uuid.UUID] | None = None
    min_score: float | None = Field(default=None, ge=0, le=100)
    include_inactive: bool = False
    include_duplicates: bool = False
    sort: Literal["newest", "oldest", "score", "deadline", "company", "title", "salary", "discovered"] = "newest"


class SavedSearchIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    filters: dict[str, Any] = Field(default_factory=dict)


class SavedSearchOut(ORMModel):
    id: uuid.UUID
    name: str
    filters: dict[str, Any]
    created_at: datetime


class MatchOut(BaseModel):
    id: uuid.UUID
    job_id: uuid.UUID
    job_title: str
    company: str
    location: str
    remote_type: str
    overall_score: float
    skill_score: float
    title_score: float
    location_score: float
    experience_score: float
    weights: dict[str, float]
    matched_skills: list[str]
    missing_skills: list[str]
    matched_preferred_skills: list[str]
    missing_preferred_skills: list[str]
    required_qualifications: list[str]
    experience_gaps: list[str]
    location_compatibility: str
    explanation: str
    ai_explanation: str
    application_id: uuid.UUID | None = None
    updated_at: datetime


class MatchRequest(BaseModel):
    include_ai_explanation: bool = False
