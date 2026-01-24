"""Cleanup tasks for browser instance lifecycle management."""

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_
from sqlmodel import Session, select

from app.core.db import engine
from app.models import BrowserInstance, BrowserStatus
from app.services.browser_manager import browser_manager

logger = logging.getLogger(__name__)


async def health_check_browsers() -> int:
    """Check health of all running browsers and mark unhealthy ones as ERROR.

    Returns:
        Number of browsers marked as ERROR
    """
    error_count = 0

    with Session(engine) as session:
        # Get all running browsers
        statement = select(BrowserInstance).where(
            BrowserInstance.status == BrowserStatus.RUNNING
        )
        browsers = session.exec(statement).all()

        for browser in browsers:
            is_healthy = await browser_manager.is_healthy(browser.id)
            if not is_healthy:
                logger.warning(f"Browser {browser.id} failed health check")
                browser.status = BrowserStatus.ERROR
                browser.error_message = "Health check failed"
                browser.updated_at = datetime.now(timezone.utc)
                session.add(browser)
                error_count += 1

        session.commit()

    if error_count > 0:
        logger.info(f"Health check: {error_count} browsers marked as ERROR")

    return error_count


async def cleanup_idle_browsers() -> int:
    """Transition idle browsers to SLEEPING state.

    A browser is considered idle if it hasn't had activity
    for longer than its idle_timeout_seconds.

    Returns:
        Number of browsers transitioned to SLEEPING
    """
    sleep_count = 0
    now = datetime.now(timezone.utc)

    with Session(engine) as session:
        # Get all running browsers
        statement = select(BrowserInstance).where(
            BrowserInstance.status == BrowserStatus.RUNNING
        )
        browsers = session.exec(statement).all()

        for browser in browsers:
            idle_threshold = browser.last_activity_at + timedelta(
                seconds=browser.idle_timeout_seconds
            )
            if now > idle_threshold:
                logger.info(f"Browser {browser.id} is idle, transitioning to SLEEPING")
                browser.status = BrowserStatus.SLEEPING
                browser.updated_at = now
                session.add(browser)

                # Stop the actual browser process
                await browser_manager.stop_browser(browser.id)
                sleep_count += 1

        session.commit()

    if sleep_count > 0:
        logger.info(f"Idle cleanup: {sleep_count} browsers transitioned to SLEEPING")

    return sleep_count


async def cleanup_expired_browsers() -> int:
    """Stop browsers that have exceeded their max lifetime.

    Returns:
        Number of browsers stopped due to expiration
    """
    stopped_count = 0
    now = datetime.now(timezone.utc)

    with Session(engine) as session:
        # Get all active browsers (we'll check expiration in Python to handle timezone issues)
        statement = select(BrowserInstance).where(
            BrowserInstance.status.in_(
                [BrowserStatus.RUNNING, BrowserStatus.SLEEPING, BrowserStatus.PENDING]
            ),
            BrowserInstance.expires_at.isnot(None),
        )
        browsers = session.exec(statement).all()

        for browser in browsers:
            # Normalize expires_at to timezone-aware UTC for comparison
            expires_at = browser.expires_at
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            
            if expires_at < now:
                logger.info(f"Browser {browser.id} has expired (expired at {expires_at}, now {now}), stopping")
                browser.status = BrowserStatus.STOPPED
                # Ensure expired browsers show past expiry
                browser.expires_at = now
                browser.updated_at = now
                session.add(browser)

                # Stop the actual browser process if running
                await browser_manager.stop_browser(browser.id)
                stopped_count += 1

        session.commit()

    if stopped_count > 0:
        logger.info(f"Expiry cleanup: {stopped_count} browsers stopped")

    return stopped_count


async def cleanup_old_stopped_browsers(max_age_hours: int = 24) -> int:
    """Delete old STOPPED and ERROR browser records from the database.

    Args:
        max_age_hours: Maximum age in hours before deletion (default 24)

    Returns:
        Number of browser records deleted
    """
    deleted_count = 0
    cutoff = datetime.now(timezone.utc) - timedelta(hours=max_age_hours)

    with Session(engine) as session:
        # Get old stopped/error browsers
        statement = select(BrowserInstance).where(
            BrowserInstance.status.in_([BrowserStatus.STOPPED, BrowserStatus.ERROR]),
            BrowserInstance.updated_at < cutoff,
        )
        browsers = session.exec(statement).all()

        for browser in browsers:
            logger.info(f"Deleting old browser record {browser.id}")
            session.delete(browser)
            deleted_count += 1

        session.commit()

    if deleted_count > 0:
        logger.info(f"Old record cleanup: {deleted_count} browser records deleted")

    return deleted_count
