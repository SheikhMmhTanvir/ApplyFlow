"""Key/value application settings persisted in the ``settings`` table."""

from __future__ import annotations

import copy
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import SETTINGS_DEFAULTS
from app.models import AppSetting


def get_setting(db: Session, key: str) -> Any:
    row = db.get(AppSetting, key)
    if row is None:
        return copy.deepcopy(SETTINGS_DEFAULTS.get(key))
    return row.value


def set_setting(db: Session, key: str, value: Any) -> Any:
    row = db.get(AppSetting, key)
    if row is None:
        row = AppSetting(key=key, value=value)
        db.add(row)
    else:
        row.value = value
    db.flush()
    return value


def all_settings(db: Session) -> dict[str, Any]:
    values = copy.deepcopy(SETTINGS_DEFAULTS)
    for row in db.query(AppSetting).all():
        values[row.key] = row.value
    return values
