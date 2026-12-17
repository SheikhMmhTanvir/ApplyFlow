"""ORM models. Importing this package registers every table on ``Base.metadata``."""

from app.models.application import (
    Application,
    ApplicationDocument,
    ApplicationEvent,
    AppSetting,
    AutomationRun,
    Notification,
    Reminder,
)
from app.models.job import Job, JobMatch, JobSkill, JobSource, SavedSearch, SyncRun
from app.models.profile import CandidateProfile, CandidateSkill, Resume, Skill
from app.models.user import AIUsage, AuthToken, User, UserSession, UserSetting

__all__ = [
    "AIUsage",
    "AuthToken",
    "User",
    "UserSession",
    "UserSetting",
    "AppSetting",
    "Application",
    "ApplicationDocument",
    "ApplicationEvent",
    "AutomationRun",
    "CandidateProfile",
    "CandidateSkill",
    "Job",
    "JobMatch",
    "JobSkill",
    "JobSource",
    "Notification",
    "Reminder",
    "Resume",
    "SavedSearch",
    "Skill",
    "SyncRun",
]
