from __future__ import annotations

from fastapi import APIRouter

from app.api.dependencies import DbSession
from app.core.config import get_settings
from app.schemas.application import SettingsOut, SettingsUpdate
from app.services.job_matching import match_jobs, normalize_weights
from app.services.notification_service import email_enabled
from app.services.settings_service import all_settings, set_setting

router = APIRouter(prefix="/settings", tags=["settings"])


def _out(db: DbSession) -> SettingsOut:
    s = get_settings()
    values = all_settings(db)
    return SettingsOut(
        match_weights=normalize_weights(values.get("match_weights")),
        match_threshold=float(values["match_threshold"]),
        automation_level=int(values["automation_level"]),
        auto_save_threshold=float(values["auto_save_threshold"]),
        email_notifications=bool(values.get("email_notifications")),
        runtime={
            "app_env": s.APP_ENV,
            "ai_provider": s.AI_PROVIDER,
            "ai_model": s.AI_MODEL,
            "ai_key_configured": bool(s.AI_API_KEY.get_secret_value()),
            "browser_automation_enabled": s.ENABLE_BROWSER_AUTOMATION,
            "auto_submission_enabled": s.ENABLE_AUTO_SUBMISSION,
            "automation_allowed_domains": s.allowed_automation_domains,
            "job_sync_interval_hours": s.JOB_SYNC_INTERVAL_HOURS,
            "scheduler_enabled": s.SCHEDULER_ENABLED,
            "demo_mode": s.DEMO_MODE,
            "email_notifications": email_enabled(),
            "ai_daily_limit": s.AI_DAILY_LIMIT_PER_USER,
            "storage_backend": s.STORAGE_BACKEND,
            "max_resume_size_mb": s.MAX_RESUME_SIZE_MB,
            "database": "sqlite" if s.is_sqlite else "postgresql",
        },
    )


@router.get("", response_model=SettingsOut)
def read_settings(db: DbSession) -> SettingsOut:
    return _out(db)


@router.patch("", response_model=SettingsOut)
def update_settings(payload: SettingsUpdate, db: DbSession) -> SettingsOut:
    data = payload.model_dump(exclude_unset=True, exclude_none=True)
    for key, value in data.items():
        if key == "match_weights":
            value = normalize_weights(value)
        set_setting(db, key, value)
    db.commit()
    if "match_weights" in data:
        match_jobs(db, notify_new=False)
    return _out(db)
