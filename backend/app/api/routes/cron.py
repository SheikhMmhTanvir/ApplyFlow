"""Endpoints for an external scheduler (cron-job.org, GitHub Actions, Render cron).

Free hosts put the API to sleep when idle, so the in-process scheduler cannot be relied
on there. Call these with the header ``X-Cron-Secret: <CRON_SECRET>``. Long work runs
in the background after the response, so the caller's short timeout is not a problem.
"""

from __future__ import annotations

import hmac
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, Header, status
from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError, ServiceUnavailableError
from app.core.logging import get_logger
from app.core.tenancy import SYSTEM, set_session_tenant
from app.database.session import session_scope

router = APIRouter(prefix="/cron", tags=["cron"])
logger = get_logger(__name__)


def check_secret(x_cron_secret: Annotated[str | None, Header()] = None) -> None:
    expected = get_settings().CRON_SECRET.get_secret_value()
    if not expected:
        raise ServiceUnavailableError("CRON_SECRET is not configured on the server.")
    if not x_cron_secret or not hmac.compare_digest(x_cron_secret.encode(), expected.encode()):
        raise AuthenticationError("Invalid cron secret.")


Secret = Annotated[None, Depends(check_secret)]


async def _sync_job() -> None:
    from app.services.job_discovery import sync_sources

    results = await sync_sources(trigger="cron")
    logger.info("Cron sync finished", extra={"sources": len(results), "failed": sum(1 for r in results if r.get("status") == "failed")})


def _reminders_job() -> dict[str, int]:
    from app.services.auth_service import cleanup_expired
    from app.services.notification_service import process_due_reminders, send_pending_emails

    with session_scope() as db:
        set_session_tenant(db, SYSTEM)
        delivered = process_due_reminders(db)
        emailed = send_pending_emails(db)
        cleaned = cleanup_expired(db)
    return {"delivered": delivered, "emailed": emailed, **{f"expired_{k}": v for k, v in cleaned.items()}}


@router.post("/sync", status_code=status.HTTP_202_ACCEPTED)
async def cron_sync(_: Secret, background: BackgroundTasks) -> dict[str, Any]:
    """Sync every enabled job source, then score new jobs for all users (runs in the background)."""
    background.add_task(_sync_job)
    return {"status": "started"}


@router.post("/reminders")
async def cron_reminders(_: Secret) -> dict[str, int]:
    """Deliver due reminders, email opted-in users and clean up expired sessions (quick)."""
    return await run_in_threadpool(_reminders_job)
