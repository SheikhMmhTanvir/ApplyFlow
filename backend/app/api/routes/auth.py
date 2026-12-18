"""Sign-up, sign-in, sign-out, email verification, password reset and account management."""

from __future__ import annotations

import time
from collections import defaultdict, deque
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.api.dependencies import CurrentPrincipal, SystemDb
from app.core.client_ip import client_ip
from app.core.config import get_settings
from app.core.exceptions import RateLimitedError
from app.core.tenancy import system_scope
from app.database.base import utcnow
from app.models import Job, JobSource, User
from app.models.enums import SourceType
from app.services import auth_service as svc
from app.services.email_service import email_configured

router = APIRouter(tags=["auth"])


# ------------------------------------------------------------------------------ schemas
class RegisterIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)
    accept_terms: bool = False


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)


class EmailIn(BaseModel):
    email: str = Field(max_length=254)


class TokenIn(BaseModel):
    token: str = Field(max_length=200)


class ResetIn(BaseModel):
    token: str = Field(max_length=200)
    password: str = Field(max_length=128)


class ChangePasswordIn(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: str = Field(max_length=128)


class DeleteAccountIn(BaseModel):
    password: str = Field(max_length=128)
    confirm: str = Field(max_length=20, description='Must be the word "DELETE"')


def user_out(user: User) -> dict[str, Any]:
    from app.services.usage_service import limit_for, used_today

    return {
        "id": str(user.id),
        "email": user.email,
        "is_admin": user.is_admin,
        "email_verified": user.email_verified,
        "created_at": user.created_at.isoformat() if user.created_at else None,
        "ai_daily_limit": limit_for(user),
        "ai_used_today": used_today(user.id),
    }


# ------------------------------------------------------------------------------ rate limit
class _AuthLimiter:
    """Small per-IP limiter for the sign-in / sign-up / reset endpoints (brute-force protection)."""

    def __init__(self) -> None:
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, request: Request, bucket: str) -> None:
        limit = get_settings().AUTH_RATE_LIMIT_PER_MINUTE
        if limit <= 0:
            return
        key = f"{bucket}:{client_ip(request)}"
        now = time.monotonic()
        window = self.hits[key]
        while window and now - window[0] > 60:
            window.popleft()
        if len(window) >= limit:
            raise RateLimitedError("Too many attempts. Wait a minute and try again.")
        window.append(now)
        if len(self.hits) > 10_000:  # keep memory bounded
            self.hits.clear()


limiter = _AuthLimiter()


def _set_cookie(response: Response, token: str) -> None:
    s = get_settings()
    response.set_cookie(
        s.SESSION_COOKIE_NAME,
        token,
        max_age=s.SESSION_DAYS * 86400,
        httponly=True,
        secure=s.cookie_secure,
        samesite=s.SESSION_COOKIE_SAMESITE,
        path="/",
    )


def _clear_cookie(response: Response) -> None:
    s = get_settings()
    response.delete_cookie(s.SESSION_COOKIE_NAME, path="/", secure=s.cookie_secure, httponly=True, samesite=s.SESSION_COOKIE_SAMESITE)


# ------------------------------------------------------------------------------ public
@router.get("/public/config")
def public_config() -> dict[str, Any]:
    s = get_settings()
    return {
        "app_name": s.APP_NAME,
        "operator_name": s.OPERATOR_NAME,
        "contact_email": s.CONTACT_EMAIL,
        "allow_signups": s.ALLOW_SIGNUPS,
        "email_enabled": email_configured() and s.EMAIL_PROVIDER != "console",
        "ai_daily_limit": s.AI_DAILY_LIMIT_PER_USER,
        "verify_email_to_sign_in": svc.verification_required_to_sign_in(),
        "storage": s.STORAGE_BACKEND,
    }


# The landing page shows real catalog numbers and a few of the newest jobs. Demo jobs, duplicates and
# closed jobs are left out. Answers are cached briefly so a busy landing page doesn't load the database.
_PUBLIC_CACHE_SECONDS = 300
_public_cache: dict[str, tuple[float, Any]] = {}


def _cached(key: str, build: Any) -> Any:
    hit = _public_cache.get(key)
    now = time.monotonic()
    if hit and now - hit[0] < _PUBLIC_CACHE_SECONDS:
        return hit[1]
    value = build()
    _public_cache[key] = (now, value)
    return value


def _public_jobs_filter() -> list[Any]:
    return [Job.is_active.is_(True), Job.duplicate_of_id.is_(None), JobSource.source_type != SourceType.DEMO]


@router.get("/public/stats")
def public_stats(db: SystemDb) -> dict[str, Any]:
    def build() -> dict[str, Any]:
        base = select(Job).join(JobSource, Job.source_id == JobSource.id).where(*_public_jobs_filter()).subquery()
        week_ago = utcnow() - timedelta(days=7)
        return {
            "active_jobs": db.scalar(select(func.count()).select_from(base)) or 0,
            "companies": db.scalar(select(func.count(func.distinct(base.c.company))).where(base.c.company != "")) or 0,
            "new_this_week": db.scalar(select(func.count()).select_from(base).where(base.c.first_discovered_at >= week_ago)) or 0,
            "sources": db.scalar(
                select(func.count()).select_from(JobSource).where(JobSource.enabled.is_(True), JobSource.source_type != SourceType.DEMO)
            )
            or 0,
        }

    return _cached("stats", build)


@router.get("/public/latest-jobs")
def public_latest_jobs(db: SystemDb) -> dict[str, Any]:
    """A teaser of the newest jobs: no description or apply link, those need an account."""

    def build() -> dict[str, Any]:
        rows = db.scalars(
            select(Job)
            .join(JobSource, Job.source_id == JobSource.id)
            .where(*_public_jobs_filter())
            .order_by(Job.first_discovered_at.desc(), Job.posted_at.desc())
            .limit(8)
        ).all()
        return {
            "items": [
                {
                    "title": j.title,
                    "company": j.company,
                    "location": j.location,
                    "remote_type": j.remote_type.value,
                    "employment_type": j.employment_type.value,
                    "experience_level": j.experience_level.value,
                    "posted_at": j.posted_at.isoformat() if j.posted_at else None,
                    "discovered_at": j.first_discovered_at.isoformat() if j.first_discovered_at else None,
                    "skills": [js.skill.name for js in j.skills if js.is_required][:4],
                }
                for j in rows
            ]
        }

    return _cached("latest", build)


@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterIn, request: Request, response: Response, db: SystemDb) -> dict[str, Any]:
    limiter.check(request, "register")
    user = svc.register(db, payload.email, payload.password, accept_terms=payload.accept_terms)
    if svc.must_verify_before_sign_in(user):
        # No session yet: the account works once the emailed link has been opened.
        return {"user": user_out(user), "verification_required": True}
    token = svc.create_session(db, user, request.headers.get("user-agent", ""))
    db.commit()
    _set_cookie(response, token)
    return {"user": user_out(user), "token": token, "verification_required": False}


@router.post("/auth/login")
def login(payload: LoginIn, request: Request, response: Response, db: SystemDb) -> dict[str, Any]:
    limiter.check(request, "login")
    user, token = svc.login(db, payload.email, payload.password, request.headers.get("user-agent", ""))
    _set_cookie(response, token)
    return {"user": user_out(user), "token": token}


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, db: SystemDb) -> None:
    from app.api.dependencies import session_token

    svc.logout(db, session_token(request))
    _clear_cookie(response)


@router.post("/auth/verify-email")
def verify_email(payload: TokenIn, request: Request, response: Response, db: SystemDb) -> dict[str, Any]:
    limiter.check(request, "verify")
    user = svc.verify_email(db, payload.token)
    if user.is_active:  # the link proves they own the mailbox: sign them in so they can carry on at once
        token = svc.create_session(db, user, request.headers.get("user-agent", ""))
        db.commit()
        _set_cookie(response, token)
    return {"user": user_out(user)}


@router.post("/auth/login/resend-verification", status_code=status.HTTP_202_ACCEPTED)
def resend_verification_for_login(payload: LoginIn, request: Request, db: SystemDb) -> dict[str, Any]:
    """Sign-in page: an unconfirmed account asks for a new confirmation link (email + password required)."""
    limiter.check(request, "resend")
    sent = svc.resend_verification_for_login(db, payload.email, payload.password)
    return {"sent": sent}


@router.post("/auth/forgot-password", status_code=status.HTTP_202_ACCEPTED)
def forgot_password(payload: EmailIn, request: Request, db: SystemDb) -> dict[str, str]:
    limiter.check(request, "forgot")
    svc.request_password_reset(db, payload.email)
    return {"message": "If an account exists for that email, a reset link is on its way."}


@router.post("/auth/reset-password")
def reset_password(payload: ResetIn, request: Request, response: Response, db: SystemDb) -> dict[str, Any]:
    limiter.check(request, "reset")
    user = svc.reset_password(db, payload.token, payload.password)
    token = svc.create_session(db, user, request.headers.get("user-agent", ""))
    db.commit()
    _set_cookie(response, token)
    return {"user": user_out(user)}


# ------------------------------------------------------------------------------ signed in
@router.get("/auth/me")
def me(principal: CurrentPrincipal) -> dict[str, Any]:
    return {"user": user_out(principal.user)}


@router.post("/auth/resend-verification", status_code=status.HTTP_202_ACCEPTED)
def resend_verification(principal: CurrentPrincipal, request: Request, db: SystemDb) -> dict[str, Any]:
    limiter.check(request, "resend")
    user = db.get(User, principal.user.id)
    sent = svc.send_verification(db, user, cooldown=True) if user else False
    return {"sent": sent, "already_verified": bool(user and user.email_verified)}


@router.post("/auth/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(payload: ChangePasswordIn, principal: CurrentPrincipal, request: Request, db: SystemDb) -> None:
    limiter.check(request, "change")
    user = db.get(User, principal.user.id)
    assert user is not None
    svc.change_password(db, user, payload.current_password, payload.new_password, keep_token=principal.token)


@router.get("/account/export")
def export_account(principal: CurrentPrincipal, db: SystemDb) -> dict[str, Any]:
    """Everything ApplyFlow stores about you, as JSON (CV files are downloadable from the CV page)."""
    from app.models import (
        Application,
        ApplicationDocument,
        ApplicationEvent,
        CandidateProfile,
        Notification,
        Resume,
        SavedSearch,
        UserSetting,
    )

    pid = principal.profile_id

    def rows(model: Any, *exclude: str) -> list[dict[str, Any]]:
        out = []
        for row in db.scalars(select(model).where(model.profile_id == pid)).all():
            out.append({c.name: _jsonable(getattr(row, c.name)) for c in model.__table__.columns if c.name not in exclude})
        return out

    with system_scope(db):
        profile = db.get(CandidateProfile, pid)
        return {
            "account": user_out(principal.user),
            "profile": {c.name: _jsonable(getattr(profile, c.name)) for c in CandidateProfile.__table__.columns} if profile else {},
            "resumes": rows(Resume, "stored_filename"),
            "applications": rows(Application),
            "documents": rows(ApplicationDocument),
            "events": rows(ApplicationEvent),
            "notifications": rows(Notification),
            "saved_searches": rows(SavedSearch),
            "settings": rows(UserSetting),
        }


def _jsonable(value: Any) -> Any:
    import enum
    import uuid
    from datetime import date, datetime

    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, enum.Enum):
        return value.value
    return value


@router.delete("/account")
def delete_account(payload: DeleteAccountIn, principal: CurrentPrincipal, response: Response, db: SystemDb) -> dict[str, Any]:
    from app.core.exceptions import ValidationAppError

    if payload.confirm.strip().upper() != "DELETE":
        raise ValidationAppError("Type DELETE to confirm.")
    user = db.get(User, principal.user.id)
    assert user is not None
    result = svc.delete_account(db, user, payload.password)
    _clear_cookie(response)
    return result
