"""Re-score one user's job matches in the background after their profile changes.

Re-scoring the whole catalog takes a while (thousands of jobs), so doing it inside the
profile request made "Save profile" and "Apply resume to profile" spin until the proxy
timed out. Routes now save the profile, answer at once, and schedule this afterwards.

Only one re-score runs per user at a time. A change that arrives while one is running
marks it to run once more when it finishes, so the last edit always wins without piling
up parallel runs on a small (512 MB) server.
"""

from __future__ import annotations

import threading
import uuid

from app.core.logging import get_logger
from app.core.tenancy import set_session_tenant, tenant_scope
from app.database.session import SessionLocal

log = get_logger(__name__)

_lock = threading.Lock()
_running: set[uuid.UUID] = set()
_pending: set[uuid.UUID] = set()


def profile_is_ready(profile) -> bool:  # type: ignore[no-untyped-def]
    """Scores are meaningless until the profile has skills or preferred titles."""
    return bool(profile.skills or profile.preferred_job_titles)


def is_rescoring(profile_id: uuid.UUID) -> bool:
    with _lock:
        return profile_id in _running or profile_id in _pending


def mark_pending(profile_id: uuid.UUID) -> None:
    """Call before scheduling, so the profile reads as "updating" straight away."""
    with _lock:
        _pending.add(profile_id)


def rescore_profile(profile_id: uuid.UUID) -> None:
    from app.services.job_matching import match_jobs

    with _lock:
        if profile_id in _running:
            _pending.add(profile_id)  # the running pass will go again when it ends
            return
        _running.add(profile_id)
        _pending.discard(profile_id)
    try:
        while True:
            try:
                with tenant_scope(profile_id), SessionLocal() as db:
                    set_session_tenant(db, profile_id)
                    match_jobs(db, profile_id=profile_id, notify_new=False)
                    db.commit()
            except Exception:  # noqa: BLE001 - a background task must not crash the worker
                log.exception("background re-score failed", extra={"profile_id": str(profile_id)})
            with _lock:
                if profile_id not in _pending:
                    break
                _pending.discard(profile_id)
    finally:
        with _lock:
            _running.discard(profile_id)
