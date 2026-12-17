"""Shared FastAPI dependencies: database session, signed-in user, admin, AI service."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Query, Request
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError, PermissionDeniedError
from app.core.tenancy import SYSTEM, set_context_tenant, set_session_tenant, system_scope
from app.database.session import get_db
from app.models import User
from app.schemas.common import PageParams
from app.services.ai_service import AIQuotaError, AIService, build_provider

DbSession = Annotated[Session, Depends(get_db)]


def page_params(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)) -> PageParams:
    return PageParams(page=page, page_size=page_size)


Pagination = Annotated[PageParams, Depends(page_params)]


def session_token(request: Request) -> str | None:
    token = request.cookies.get(get_settings().SESSION_COOKIE_NAME)
    if token:
        return token
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip() or None
    return None


@dataclass
class Principal:
    user: User
    profile_id: object  # uuid.UUID
    token: str | None


async def current_principal(request: Request, db: DbSession) -> Principal:
    """Resolve the signed-in user and scope every query of this request to their data.

    Async on purpose: a context variable set here is visible to the endpoint and to any
    session the endpoint opens (e.g. the automation pipeline).
    """
    from app.services.auth_service import profile_id_for, user_for_token

    token = session_token(request)

    def _lookup() -> Principal | None:
        with system_scope(db):
            user = user_for_token(db, token)
            if user is None:
                return None
            pid = profile_id_for(db, user)
            db.commit()
            return Principal(user=user, profile_id=pid, token=token)

    principal = await run_in_threadpool(_lookup)
    if principal is None:
        raise AuthenticationError("Please sign in.")
    set_session_tenant(db, principal.profile_id)  # type: ignore[arg-type]
    set_context_tenant(principal.profile_id)  # type: ignore[arg-type]
    request.state.user_id = str(principal.user.id)
    return principal


CurrentPrincipal = Annotated[Principal, Depends(current_principal)]


async def require_user(principal: CurrentPrincipal) -> User:
    return principal.user


async def require_admin(principal: CurrentPrincipal) -> User:
    if not principal.user.is_admin:
        raise PermissionDeniedError("Admins only.")
    return principal.user


CurrentUser = Annotated[User, Depends(require_user)]
AdminUser = Annotated[User, Depends(require_admin)]


def system_db(db: DbSession) -> Session:
    """A request session without per-user scoping (sign-up/sign-in, admin pages)."""
    set_session_tenant(db, SYSTEM)
    return db


SystemDb = Annotated[Session, Depends(system_db)]


def ai_for_user(user: CurrentUser) -> AIService:
    from app.services.usage_service import limit_for, try_consume

    s = get_settings()
    user_id, verified, limit = user.id, user.email_verified, limit_for(user)

    def gate() -> None:
        if s.REQUIRE_VERIFIED_EMAIL_FOR_AI and not verified:
            raise AIQuotaError("Verify your email address to use AI writing help.")
        if not try_consume(user_id, limit):
            raise AIQuotaError(f"You have used today's {limit} AI requests. The limit resets at midnight UTC.")

    return AIService(build_provider(), gate=gate)


AI = Annotated[AIService, Depends(ai_for_user)]
