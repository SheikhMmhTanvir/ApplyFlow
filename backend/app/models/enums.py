"""Enumerations shared by models, schemas and services."""

from __future__ import annotations

from enum import StrEnum


class RemoteType(StrEnum):
    REMOTE = "remote"
    HYBRID = "hybrid"
    ONSITE = "onsite"
    UNKNOWN = "unknown"


class EmploymentType(StrEnum):
    FULL_TIME = "full_time"
    PART_TIME = "part_time"
    INTERNSHIP = "internship"
    CONTRACT = "contract"
    TEMPORARY = "temporary"
    UNKNOWN = "unknown"


class ExperienceLevel(StrEnum):
    INTERNSHIP = "internship"
    ENTRY = "entry"
    JUNIOR = "junior"
    MID = "mid"
    SENIOR = "senior"
    LEAD = "lead"
    UNKNOWN = "unknown"


class RemotePreference(StrEnum):
    REMOTE_ONLY = "remote_only"
    HYBRID = "hybrid"
    ONSITE = "onsite"
    ANY = "any"


class SourceType(StrEnum):
    GREENHOUSE = "greenhouse"
    LEVER = "lever"
    ASHBY = "ashby"
    WORKABLE = "workable"
    SMARTRECRUITERS = "smartrecruiters"
    RSS = "rss"
    JSON_API = "json_api"
    CAREER_PAGE = "career_page"
    REMOTIVE = "remotive"
    DEMO = "demo"


class SyncStatus(StrEnum):
    RUNNING = "running"
    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"


class ApplicationStatus(StrEnum):
    SAVED = "saved"
    INTERESTED = "interested"
    PREPARING = "preparing"
    READY_TO_APPLY = "ready_to_apply"
    APPLIED = "applied"
    ASSESSMENT = "assessment"
    INTERVIEW = "interview"
    OFFER = "offer"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


PRE_SUBMISSION_STATUSES = {
    ApplicationStatus.SAVED,
    ApplicationStatus.INTERESTED,
    ApplicationStatus.PREPARING,
    ApplicationStatus.READY_TO_APPLY,
}
RESPONSE_STATUSES = {
    ApplicationStatus.ASSESSMENT,
    ApplicationStatus.INTERVIEW,
    ApplicationStatus.OFFER,
    ApplicationStatus.REJECTED,
}


class DocumentType(StrEnum):
    TAILORED_RESUME = "tailored_resume"
    COVER_LETTER = "cover_letter"
    ANSWERS = "answers"


class DocumentStatus(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"


class EventType(StrEnum):
    CREATED = "created"
    STATUS_CHANGED = "status_changed"
    NOTE_ADDED = "note_added"
    UPDATED = "updated"
    DOCUMENT_GENERATED = "document_generated"
    DOCUMENT_APPROVED = "document_approved"
    AUTOFILL_RUN = "autofill_run"
    SUBMISSION_ATTEMPT = "submission_attempt"
    SUBMISSION_CONFIRMED = "submission_confirmed"
    INTERVIEW_SCHEDULED = "interview_scheduled"


class AutomationKind(StrEnum):
    DISCOVER = "discover"
    MATCH = "match"
    PREPARE = "prepare"
    AUTOFILL = "autofill"
    SUBMIT = "submit"
    EXECUTE = "execute"


class AutomationStatus(StrEnum):
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    BLOCKED = "blocked"
    SKIPPED = "skipped"


class ReminderKind(StrEnum):
    DEADLINE = "deadline"
    INTERVIEW = "interview"
    FOLLOW_UP = "follow_up"
    CUSTOM = "custom"


class ReminderStatus(StrEnum):
    PENDING = "pending"
    SENT = "sent"
    DISMISSED = "dismissed"


class NotificationKind(StrEnum):
    NEW_MATCH = "new_match"
    DEADLINE = "deadline"
    INTERVIEW = "interview"
    FOLLOW_UP = "follow_up"
    AUTOMATION_FAILED = "automation_failed"
    SYNC_FAILED = "sync_failed"
    INFO = "info"


class ParseStatus(StrEnum):
    PENDING = "pending"
    PARSED = "parsed"
    NO_TEXT = "no_text"
    FAILED = "failed"
