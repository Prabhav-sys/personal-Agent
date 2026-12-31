"""Daily briefing scheduler.

Runs the editorial pipeline every day at 07:00 Asia/Kolkata by default
(``CRON_SCHEDULE`` + ``TIMEZONE`` in the environment). Disabled unless
``SCHEDULER_ENABLED=true``.
"""

from __future__ import annotations

import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.core.config import settings
from app.workers.pipeline_worker import run_pipeline_job

logger = logging.getLogger(__name__)

_scheduler: AsyncIOScheduler | None = None


def start_scheduler() -> AsyncIOScheduler | None:
    """Start the APScheduler with the configured daily cron job."""

    global _scheduler
    if not settings.scheduler_enabled:
        logger.info("Scheduler is disabled (SCHEDULER_ENABLED=false)")
        return None

    if _scheduler is not None and _scheduler.running:
        return _scheduler

    scheduler = AsyncIOScheduler(timezone=settings.timezone)
    scheduler.add_job(
        run_pipeline_job,
        trigger=CronTrigger.from_crontab(settings.cron_schedule, timezone=settings.timezone),
        id="daily_editorial_pipeline",
        name="Daily editorial pipeline",
        replace_existing=True,
    )
    scheduler.start()
    _scheduler = scheduler
    logger.info(
        "Scheduler started: %s (%s, %s)",
        settings.cron_schedule,
        settings.timezone,
        "07:00 IST",
    )
    return scheduler


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("Scheduler stopped")
    _scheduler = None


__all__ = ["start_scheduler", "stop_scheduler"]
