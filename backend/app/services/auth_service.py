"""Accounts: sign-up, sign-in sessions, email verification, password reset and account deletion.

All functions here run with tenant scoping lifted (they only ever touch the rows of the
user they were given), see :func:`app.core.tenancy.system_scope`.
"""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    AuthenticationError,
    ConflictError,
    EmailNotVerifiedError,
    PermissionDeniedError,
    RateLimitedError,
    ValidationAppError,
)
from app.core.logging import get_logger
from app.core.security import DUMMY_HASH, hash_password, new_token, password_problems, token_digest, verify_password
from app.models import AuthToken, CandidateProfile, Resume, User, UserSession
from app.services.email_service import email_configured, send_email

logger = get_logger(__name__)

VERIFY = "verify_email"
RESET = "reset_password"
_EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")
_SEEN_EVERY = timedelta(minutes=5)


def normalize_email(email: str) -> str:
    value = (email or "").strip().lower()
    if len(value) > 254 or not _EMAIL_RE.match(value):
        raise ValidationAppError("Enter a valid email address.")
    return value


def _check_password(password: str, email: str) -> None:
    problems = password_problems(password, email)
    if problems:
        raise ValidationAppError(" ".join(problems), details={"password": problems})


def _now() -> datetime:
    return datetime.now(UTC)


def profile_id_for(db: Session, user: User) -> uuid.UUID:
    pid = db.scalars(select(CandidateProfile.id).where(CandidateProfile.user_id == user.id)).first()
    if pid is None:  # defensive: every account gets a profile at sign-up
        profile = CandidateProfile(user_id=user.id, email=user.email)
        db.add(profile)
        db.flush()
        pid = profile.id
    return pid


def _claim_legacy_profile(db: Session, user: User) -> bool:
    """Give the profile created by the old single-user edition to the first admin."""
    legacy = db.scalars(select(CandidateProfile).where(CandidateProfile.user_id.is_(None)).order_by(CandidateProfile.created_at)).first()
    if legacy is None:
        return False
    legacy.user_id = user.id
    if not legacy.email:
        legacy.email = user.email
    db.flush()
    logger.info("Existing single-user data was attached to the first admin account")
    return True


# ------------------------------------------------------------------------------ verification gate
def _email_reaches_users() -> bool:
    """True when confirmation emails really leave the server (not just printed to the log)."""
    return get_settings().EMAIL_PROVIDER not in ("console", "none") and email_configured()


def verification_required_to_sign_in() -> bool:
    return get_settings().REQUIRE_VERIFIED_EMAIL_TO_SIGN_IN and _email_reaches_users()


def must_verify_before_sign_in(user: User) -> bool:
    """Unverified accounts cannot sign in. Admins are exempt so the operator can never be locked out."""
    if user.email_verified or user.is_admin or user.email in get_settings().admin_emails:
        return False
    return verification_required_to_sign_in()


NOT_VERIFIED_MESSAGE = "Confirm your email first. Open the link we sent to your inbox (check spam too), then sign in."


# ------------------------------------------------------------------------------ sign-up
def register(db: Session, email: str, password: str, *, accept_terms: bool) -> User:
    s = get_settings()
    email = normalize_email(email)
    is_first_user = db.scalars(select(User.id).limit(1)).first() is None
    # Outside production, on a local FRONTEND_URL, the very first account becomes admin (handy for local Docker). Otherwise
    # only ADMIN_EMAILS can be admins, so a stranger who signs up first never gets admin rights.
    is_admin = email in s.admin_emails or (is_first_user and not s.admin_emails and s.dev_conveniences)
    if not s.ALLOW_SIGNUPS and not is_admin:
        raise PermissionDeniedError("New sign-ups are closed at the moment.")
    if not accept_terms:
        raise ValidationAppError("Please accept the terms of use and privacy policy.")
    _check_password(password, email)
    if db.scalars(select(User.id).where(User.email == email)).first():
        raise ConflictError("An account with this email already exists. Sign in or reset your password.")
    user = User(email=email, password_hash=hash_password(password), is_admin=is_admin, accepted_terms_at=_now())
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("An account with this email already exists. Sign in or reset your password.") from exc
    if not (is_admin and _claim_legacy_profile(db, user)):
        db.add(CandidateProfile(user_id=user.id, email=email))
    db.commit()
    send_verification(db, user)
    logger.info("Account created", extra={"user_id": str(user.id), "admin": is_admin})
    return user


def ensure_admins(db: Session) -> None:
    """On start-up: promote existing accounts listed in ADMIN_EMAILS."""
    emails = get_settings().admin_emails
    if not emails:
        return
    for user in db.scalars(select(User).where(User.email.in_(emails), User.is_admin.is_(False))).all():
        user.is_admin = True
    db.commit()


# ------------------------------------------------------------------------------ sessions
def login(db: Session, email: str, password: str, user_agent: str = "") -> tuple[User, str]:
    try:
        email = normalize_email(email)
    except ValidationAppError:
        email = ""
    user = db.scalars(select(User).where(User.email == email)).first() if email else None
    if user is None:
        verify_password(password, DUMMY_HASH)  # same work either way: no account enumeration by timing
        raise AuthenticationError("Wrong email or password.")
    if not verify_password(password, user.password_hash):
        raise AuthenticationError("Wrong email or password.")
    if not user.is_active:
        raise PermissionDeniedError("This account has been disabled. Contact the site operator.")
    if must_verify_before_sign_in(user):
        raise EmailNotVerifiedError(NOT_VERIFIED_MESSAGE, details={"email": user.email})
    user.last_login_at = _now()
    token = create_session(db, user, user_agent)
    db.commit()
    return user, token


def create_session(db: Session, user: User, user_agent: str = "") -> str:
    token = new_token()
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=token_digest(token),
            expires_at=_now() + timedelta(days=get_settings().SESSION_DAYS),
            last_seen_at=_now(),
            user_agent=(user_agent or "")[:300],
        )
    )
    db.flush()
    return token


def user_for_token(db: Session, token: str | None) -> User | None:
    if not token or len(token) > 200:
        return None
    sess = db.scalars(select(UserSession).where(UserSession.token_hash == token_digest(token))).first()
    if sess is None:
        return None
    now = _now()
    if must_verify_before_sign_in(sess.user):
        return None  # e.g. a session opened before sign-in started to require a confirmed email
    if sess.expires_at <= now or not sess.user.is_active:
        db.delete(sess)
        db.commit()
        return None
    if sess.last_seen_at is None or now - sess.last_seen_at > _SEEN_EVERY:
        sess.last_seen_at = now
        db.commit()
    return sess.user


def logout(db: Session, token: str | None) -> None:
    if token:
        db.execute(delete(UserSession).where(UserSession.token_hash == token_digest(token)))
        db.commit()


def revoke_sessions(db: Session, user: User, *, keep_token: str | None = None) -> None:
    stmt = delete(UserSession).where(UserSession.user_id == user.id)
    if keep_token:
        stmt = stmt.where(UserSession.token_hash != token_digest(keep_token))
    db.execute(stmt)


# ------------------------------------------------------------------------------ email tokens
def _issue(db: Session, user: User, purpose: str, ttl: timedelta) -> str:
    db.execute(delete(AuthToken).where(AuthToken.user_id == user.id, AuthToken.purpose == purpose, AuthToken.used_at.is_(None)))
    token = new_token()
    db.add(AuthToken(user_id=user.id, purpose=purpose, token_hash=token_digest(token), expires_at=_now() + ttl))
    db.commit()
    return token


def _consume(db: Session, token: str, purpose: str) -> User:
    row = db.scalars(select(AuthToken).where(AuthToken.token_hash == token_digest(token or ""), AuthToken.purpose == purpose)).first()
    if row is None or row.used_at is not None or row.expires_at <= _now():
        raise ValidationAppError("This link is invalid or has expired. Request a new one.")
    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        raise ValidationAppError("This link is invalid or has expired. Request a new one.")
    row.used_at = _now()
    return user


def _link(path: str, token: str) -> str:
    return f"{get_settings().FRONTEND_URL.rstrip('/')}{path}?token={token}"


def send_verification(db: Session, user: User, *, cooldown: bool = False) -> bool:
    if user.email_verified:
        return False
    if cooldown:
        wait = get_settings().VERIFY_RESEND_COOLDOWN_SECONDS
        last = db.scalars(
            select(AuthToken.created_at)
            .where(AuthToken.user_id == user.id, AuthToken.purpose == VERIFY)
            .order_by(AuthToken.created_at.desc())
        ).first()
        if last is not None and wait > 0:
            if last.tzinfo is None:
                last = last.replace(tzinfo=UTC)
            left = int(wait - (_now() - last).total_seconds())
            if left > 0:
                raise RateLimitedError(f"We just sent a confirmation email. Wait {left} seconds before asking for another.")
    token = _issue(db, user, VERIFY, timedelta(hours=get_settings().VERIFY_TOKEN_HOURS))
    return send_email(
        user.email,
        "Confirm your email",
        "Welcome to ApplyFlow!\n\nConfirm your email address to unlock AI writing help:\n"
        f"{_link('/verify-email', token)}\n\nThis link expires in {get_settings().VERIFY_TOKEN_HOURS} hours. "
        "If you did not create an account, ignore this email.",
    )


def resend_verification_for_login(db: Session, email: str, password: str) -> bool:
    """From the sign-in page: resend the confirmation email. Needs the password, so nobody can flood a stranger's inbox."""
    try:
        email = normalize_email(email)
    except ValidationAppError:
        email = ""
    user = db.scalars(select(User).where(User.email == email)).first() if email else None
    if user is None:
        verify_password(password, DUMMY_HASH)
        raise AuthenticationError("Wrong email or password.")
    if not verify_password(password, user.password_hash):
        raise AuthenticationError("Wrong email or password.")
    if not user.is_active:
        raise PermissionDeniedError("This account has been disabled. Contact the site operator.")
    return send_verification(db, user, cooldown=True)


def verify_email(db: Session, token: str) -> User:
    user = _consume(db, token, VERIFY)
    if user.email_verified_at is None:
        user.email_verified_at = _now()
    db.commit()
    return user


def request_password_reset(db: Session, email: str) -> None:
    """Always succeeds from the caller's view, so it cannot be used to discover accounts."""
    try:
        email = normalize_email(email)
    except ValidationAppError:
        return
    user = db.scalars(select(User).where(User.email == email)).first()
    if user is None or not user.is_active:
        return
    minutes = get_settings().RESET_TOKEN_MINUTES
    token = _issue(db, user, RESET, timedelta(minutes=minutes))
    send_email(
        user.email,
        "Reset your password",
        f"Someone asked to reset the password for this ApplyFlow account.\n\nSet a new password here:\n"
        f"{_link('/reset-password', token)}\n\nThis link expires in {minutes} minutes and works once. "
        "If it was not you, ignore this email; your password stays the same.",
    )


def reset_password(db: Session, token: str, new_password: str) -> User:
    user = _consume(db, token, RESET)
    _check_password(new_password, user.email)
    user.password_hash = hash_password(new_password)
    if user.email_verified_at is None:
        user.email_verified_at = _now()  # the reset link proved they own the mailbox
    revoke_sessions(db, user)
    db.commit()
    return user


def change_password(db: Session, user: User, current: str, new_password: str, keep_token: str | None) -> None:
    if not verify_password(current, user.password_hash):
        raise PermissionDeniedError("Your current password is not correct.")
    _check_password(new_password, user.email)
    user.password_hash = hash_password(new_password)
    revoke_sessions(db, user, keep_token=keep_token)
    db.commit()


# ------------------------------------------------------------------------------ deletion
def delete_account(db: Session, user: User, password: str) -> dict[str, Any]:
    """Permanently delete the user, their profile and everything they own (database rows and files)."""
    from app.services.storage import get_storage, resume_key

    if not verify_password(password, user.password_hash):
        raise PermissionDeniedError("Your password is not correct.")
    if user.is_admin:
        others = db.scalars(select(User.id).where(User.is_admin.is_(True), User.is_active.is_(True), User.id != user.id).limit(1)).first()
        if others is None:
            raise ConflictError("You are the only admin. Make another user an admin before deleting your account.")
    pid = db.scalars(select(CandidateProfile.id).where(CandidateProfile.user_id == user.id)).first()
    files = list(db.scalars(select(Resume.stored_filename).where(Resume.profile_id == pid)).all()) if pid else []
    if pid:
        db.execute(delete(CandidateProfile).where(CandidateProfile.id == pid))
    db.execute(delete(User).where(User.id == user.id))
    db.commit()
    storage = get_storage()
    removed = 0
    for name in files:
        try:
            storage.delete(resume_key(name))
            removed += 1
        except Exception:  # noqa: BLE001 - the account is gone either way; log and continue
            logger.warning("Could not delete a stored file during account deletion")
    logger.info("Account deleted", extra={"files_removed": removed})
    return {"deleted": True, "files_removed": removed}


def cleanup_expired(db: Session) -> dict[str, int]:
    now = _now()
    sessions = db.execute(delete(UserSession).where(UserSession.expires_at <= now)).rowcount or 0
    tokens = db.execute(delete(AuthToken).where(AuthToken.expires_at <= now - timedelta(days=1))).rowcount or 0
    db.commit()
    return {"sessions": sessions, "tokens": tokens}
