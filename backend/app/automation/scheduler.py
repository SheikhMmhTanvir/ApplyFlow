"""APScheduler jobs: periodic job discovery and reminder processing."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings
from app.core.logging import get_logger
from app.database.session import session_scope
from app.services.job_discovery import sync_sources
from app.services.notification_service import process_due_reminders

logger = get_logger(__name__)


async def scheduled_discovery() -> None:
    results = await sync_sources(trigger="scheduled")
    logger.info("Scheduled discovery finished", extra={"sources": len(results)})


def _reminders() -> int:
    with session_scope() as db:
        return process_due_reminders(db)


async def scheduled_reminders() -> None:
    count = await run_in_threadpool(_reminders)
    if count:
        logger.info("Reminders delivered", extra={"count": count})


def create_scheduler() -> AsyncIOScheduler:
    s = get_settings()
    scheduler = AsyncIOScheduler(timezone="UTC", job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": 3600})
    scheduler.add_job(
        scheduled_discovery,
        "interval",
        hours=s.JOB_SYNC_INTERVAL_HOURS,
        id="job_discovery",
        next_run_time=datetime.now(UTC) + timedelta(minutes=1),
        replace_existing=True,
    )
    scheduler.add_job(
        scheduled_reminders,
        "interval",
        minutes=s.REMINDER_CHECK_INTERVAL_MINUTES,
        id="reminders",
        next_run_time=datetime.now(UTC) + timedelta(seconds=30),
        replace_existing=True,
    )
    return scheduler
