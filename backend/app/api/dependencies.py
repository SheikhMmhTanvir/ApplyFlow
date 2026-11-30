"""Shared FastAPI dependencies."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.common import PageParams
from app.services.ai_service import AIService, get_ai_service

DbSession = Annotated[Session, Depends(get_db)]


def page_params(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)) -> PageParams:
    return PageParams(page=page, page_size=page_size)


Pagination = Annotated[PageParams, Depends(page_params)]
AI = Annotated[AIService, Depends(get_ai_service)]
