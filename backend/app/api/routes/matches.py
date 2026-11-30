from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Query

from app.api.dependencies import DbSession, Pagination
from app.core.exceptions import NotFoundError
from app.models import JobMatch
from app.schemas.common import Page, make_page
from app.schemas.job import MatchOut
from app.services import job_service

router = APIRouter(prefix="/matches", tags=["matches"])


@router.get("", response_model=Page[MatchOut])
def list_matches(db: DbSession, page: Pagination, min_score: float | None = Query(None, ge=0, le=100)) -> dict[str, Any]:
    items, total = job_service.list_matches(db, min_score=min_score, offset=page.offset, limit=page.page_size)
    return make_page(items, total, page)


@router.get("/{match_id}", response_model=MatchOut)
def get_match(match_id: uuid.UUID, db: DbSession) -> MatchOut:
    m = db.get(JobMatch, match_id)
    if m is None:
        raise NotFoundError("Match not found")
    app = job_service.apps_by_job(db, [m.job_id]).get(m.job_id)
    return job_service.match_to_out(m, app.id if app else None)
