"""Settings.

* Per-user preferences (match weights, thresholds, automation level, email opt-in) live in
  ``user_settings``, keyed by profile. They default to :data:`SETTINGS_DEFAULTS`.
* Instance-wide values managed by admins live in ``settings`` (:func:`get_app_setting`).
"""

from __future__ import annotations

import copy
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import SETTINGS_DEFAULTS
from app.models import AppSetting, UserSetting


def _pid(db: Session, profile_id: uuid.UUID | None) -> uuid.UUID:
    from app.services.profile_service import current_profile_id

    return profile_id or current_profile_id(db)


def get_setting(db: Session, key: str, profile_id: uuid.UUID | None = None) -> Any:
    row = db.get(UserSetting, (_pid(db, profile_id), key))
    if row is None:
        return copy.deepcopy(SETTINGS_DEFAULTS.get(key))
    return row.value


def set_setting(db: Session, key: str, value: Any, profile_id: uuid.UUID | None = None) -> Any:
    pid = _pid(db, profile_id)
    row = db.get(UserSetting, (pid, key))
    if row is None:
        db.add(UserSetting(profile_id=pid, key=key, value=value))
    else:
        row.value = value
    db.flush()
    return value


def all_settings(db: Session, profile_id: uuid.UUID | None = None) -> dict[str, Any]:
    pid = _pid(db, profile_id)
    values = copy.deepcopy(SETTINGS_DEFAULTS)
    for row in db.scalars(select(UserSetting).where(UserSetting.profile_id == pid)).all():
        values[row.key] = row.value
    return values


def get_app_setting(db: Session, key: str, default: Any = None) -> Any:
    row = db.get(AppSetting, key)
    return copy.deepcopy(default) if row is None else row.value


def set_app_setting(db: Session, key: str, value: Any) -> Any:
    row = db.get(AppSetting, key)
    if row is None:
        db.add(AppSetting(key=key, value=value))
    else:
        row.value = value
    db.flush()
    return value
