"""Background task scheduler for browser lifecycle management."""

import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.core.config import settings
from app.tasks.cleanup import (
    cleanup_expired_browsers,
    cleanup_idle_browsers,
    cleanup_old_stopped_browsers,
    health_check_browsers,
)

logger = logging.getLogger(__name__)


class TaskScheduler:
    """Manages scheduled background tasks for browser lifecycle.

    Tasks include:
    - Health checks for running browsers
    - Idle timeout enforcement (RUNNING -> SLEEPING)
    - Expiration enforcement (any -> STOPPED)
    - Cleanup of old stopped/error records
    """

    def __init__(self) -> None:
        self._scheduler = AsyncIOScheduler()
        self._started = False

    async def start(self) -> None:
        """Start the scheduler and register all tasks."""
        if self._started:
            return

        # Health check task - runs frequently
        self._scheduler.add_job(
            health_check_browsers,
            trigger=IntervalTrigger(seconds=15),
            id="health_check",
            name="Browser Health Check",
            replace_existing=True,
        )

        # Idle cleanup task
        self._scheduler.add_job(
            cleanup_idle_browsers,
            trigger=IntervalTrigger(seconds=settings.CLEANUP_INTERVAL_SECONDS),
            id="idle_cleanup",
            name="Idle Browser Cleanup",
            replace_existing=True,
        )

        # Expiry cleanup task
        self._scheduler.add_job(
            cleanup_expired_browsers,
            trigger=IntervalTrigger(seconds=30),
            id="expiry_cleanup",
            name="Expired Browser Cleanup",
            replace_existing=True,
        )

        # Old record cleanup task - runs hourly
        self._scheduler.add_job(
            cleanup_old_stopped_browsers,
            trigger=IntervalTrigger(hours=1),
            id="old_record_cleanup",
            name="Old Record Cleanup",
            replace_existing=True,
        )

        self._scheduler.start()
        self._started = True
        logger.info("TaskScheduler started with cleanup tasks")

    async def stop(self) -> None:
        """Stop the scheduler."""
        if not self._started:
            return

        self._scheduler.shutdown(wait=False)
        self._started = False
        logger.info("TaskScheduler stopped")

    @property
    def is_running(self) -> bool:
        """Check if scheduler is running."""
        return self._started

    async def run_all_cleanup_now(self) -> dict[str, int]:
        """Run all cleanup tasks immediately (useful for testing).

        Returns:
            Dictionary with counts of affected browsers per task
        """
        results = {
            "health_check": await health_check_browsers(),
            "idle_cleanup": await cleanup_idle_browsers(),
            "expiry_cleanup": await cleanup_expired_browsers(),
            "old_record_cleanup": await cleanup_old_stopped_browsers(),
        }
        return results


# Global singleton instance
scheduler = TaskScheduler()
