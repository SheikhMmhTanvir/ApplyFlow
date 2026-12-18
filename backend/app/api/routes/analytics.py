from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from app.api.dependencies import AdminUser, DbSession
from app.services import analytics_service

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/summary")
def summary(db: DbSession) -> dict[str, Any]:
    return analytics_service.summary(db)


@router.get("/sources")
def sources(_: AdminUser, db: DbSession) -> list[dict[str, Any]]:
    return analytics_service.sources(db)


@router.get("/activity")
def activity(db: DbSession, weeks: int = Query(12, ge=1, le=52)) -> list[dict[str, Any]]:
    return analytics_service.activity(db, weeks)
