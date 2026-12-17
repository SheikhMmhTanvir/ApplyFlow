"""Application, document, automation, notification, analytics and settings schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.models.enums import (
    ApplicationStatus,
    AutomationKind,
    AutomationStatus,
    DocumentStatus,
    DocumentType,
    EventType,
    NotificationKind,
    ParseStatus,
)
from app.schemas.common import ORMModel


class ApplicationCreate(BaseModel):
    job_id: uuid.UUID
    status: ApplicationStatus = ApplicationStatus.SAVED
    notes: str = Field(default="", max_length=20000)


class ApplicationUpdate(BaseModel):
    status: ApplicationStatus | None = None
    status_reason: str | None = Field(default=None, max_length=500)
    note: str | None = Field(default=None, max_length=5000, description="Append a timestamped note")
    notes: str | None = Field(default=None, max_length=20000, description="Replace all notes")
    deadline: datetime | None = None
    next_follow_up_at: datetime | None = None
    interview_dates: list[datetime] | None = Field(default=None, max_length=20)
    resume_id: uuid.UUID | None = None
    board_position: int | None = Field(default=None, ge=0)


class EventOut(ORMModel):
    id: uuid.UUID
    event_type: EventType
    from_status: str
    to_status: str
    message: str
    data: dict[str, Any]
    created_at: datetime


class DocumentOut(ORMModel):
    id: uuid.UUID
    application_id: uuid.UUID
    doc_type: DocumentType
    version: int
    title: str
    tone: str
    content: dict[str, Any]
    generated_by: str
    status: DocumentStatus
    edited_by_user: bool
    warnings: list[str]
    created_at: datetime
    updated_at: datetime


class DocumentUpdate(BaseModel):
    content: dict[str, Any] | None = None
    approve: bool | None = None


class ApplicationOut(BaseModel):
    id: uuid.UUID
    job_id: uuid.UUID
    job_title: str
    company: str
    location: str
    apply_url: str
    source_name: str
    status: ApplicationStatus
    notes: str
    match_score: float | None
    applied_at: datetime | None
    deadline: datetime | None
    next_follow_up_at: datetime | None
    interview_dates: list[str]
    submission_method: str
    submission_confirmed: bool
    submission_reference: str
    resume_id: uuid.UUID | None
    board_position: int
    document_count: int
    created_at: datetime
    updated_at: datetime


class ApplicationDetail(ApplicationOut):
    events: list[EventOut]
    documents: list[DocumentOut]


class CoverLetterRequest(BaseModel):
    tone: Literal["professional", "concise", "technical", "internship"] = "professional"


class AnswersRequest(BaseModel):
    questions: list[str] | None = Field(default=None, max_length=20)

    @field_validator("questions")
    @classmethod
    def _clean(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return v
        cleaned = [q.strip()[:500] for q in v if q.strip()]
        return cleaned or None


class PrepareRequest(BaseModel):
    tone: Literal["professional", "concise", "technical", "internship"] = "professional"


class SubmitRequest(BaseModel):
    mode: Literal["manual_confirmation", "browser", "api"] = "manual_confirmation"
    confirm: bool = False
    reference: str = Field(default="", max_length=500)


class AutofillRequest(BaseModel):
    pass


class AutomationRunOut(ORMModel):
    id: uuid.UUID
    kind: AutomationKind
    status: AutomationStatus
    trigger: str
    application_id: uuid.UUID | None
    started_at: datetime
    finished_at: datetime | None
    log: list[dict[str, Any]]
    result: dict[str, Any]
    error_message: str
    evidence_path: str


class ExecuteRequest(BaseModel):
    level: int | None = Field(default=None, ge=1, le=4)


class NotificationOut(ORMModel):
    id: uuid.UUID
    kind: NotificationKind
    title: str
    body: str
    link: str
    read_at: datetime | None
    created_at: datetime


class NotificationUpdate(BaseModel):
    read: bool = True


class SettingsOut(BaseModel):
    match_weights: dict[str, float]
    match_threshold: float
    automation_level: int
    auto_save_threshold: float
    email_notifications: bool = False
    runtime: dict[str, Any]


class SettingsUpdate(BaseModel):
    match_weights: dict[str, float] | None = None
    match_threshold: float | None = Field(default=None, ge=0, le=100)
    automation_level: int | None = Field(default=None, ge=1, le=4)
    auto_save_threshold: float | None = Field(default=None, ge=0, le=100)
    email_notifications: bool | None = None

    @field_validator("match_weights")
    @classmethod
    def _weights(cls, v: dict[str, float] | None) -> dict[str, float] | None:
        if v is None:
            return v
        allowed = {"skills", "title", "location", "experience"}
        if set(v) - allowed:
            raise ValueError(f"weights must only contain {sorted(allowed)}")
        if any(x < 0 or x > 100 for x in v.values()):
            raise ValueError("weights must be between 0 and 100")
        if sum(v.values()) <= 0:
            raise ValueError("at least one weight must be positive")
        return v


class ResumeOut(ORMModel):
    id: uuid.UUID
    label: str
    original_filename: str
    file_type: str
    size_bytes: int
    sha256: str
    is_default: bool
    parse_status: ParseStatus
    parse_error: str
    parsed_at: datetime | None
    corrected_by_user: bool
    created_at: datetime


class ResumeDetail(ResumeOut):
    extracted_text: str
    parsed_data: dict[str, Any]


class ResumeUpdate(BaseModel):
    label: str | None = Field(default=None, max_length=200)
    parsed_data: dict[str, Any] | None = None
    is_default: bool | None = None


class ApplyToProfileRequest(BaseModel):
    overwrite: bool = False
