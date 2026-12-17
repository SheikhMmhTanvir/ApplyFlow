"""Per-user daily AI usage limits (protects the shared AI key's free quota)."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.tenancy import SYSTEM, set_session_tenant
from app.database.session import SessionLocal
from app.models import AIUsage, User


def today() -> date:
    return datetime.now(UTC).date()


def limit_for(user: User) -> int:
    """0 means unlimited."""
    return user.ai_daily_limit if user.ai_daily_limit is not None else get_settings().AI_DAILY_LIMIT_PER_USER


def used_today(user_id: uuid.UUID) -> int:
    with SessionLocal() as db:
        set_session_tenant(db, SYSTEM)
        return db.scalar(select(AIUsage.count).where(AIUsage.user_id == user_id, AIUsage.day == today())) or 0


def try_consume(user_id: uuid.UUID, limit: int) -> bool:
    """Atomically count one AI call. Returns False when today's limit is already reached."""
    day = today()
    with SessionLocal() as db:
        set_session_tenant(db, SYSTEM)
        stmt = update(AIUsage).where(AIUsage.user_id == user_id, AIUsage.day == day).values(count=AIUsage.count + 1)
        if limit > 0:
            stmt = stmt.where(AIUsage.count < limit)
        if (db.execute(stmt).rowcount or 0) == 1:
            db.commit()
            return True
        exists = db.scalar(select(AIUsage.id).where(AIUsage.user_id == user_id, AIUsage.day == day))
        if exists is not None:
            db.rollback()
            return False  # row exists and is at the limit
        try:
            db.add(AIUsage(user_id=user_id, day=day, count=1))
            db.commit()
            return True
        except IntegrityError:  # another request created today's row first
            db.rollback()
            return try_consume(user_id, limit)
