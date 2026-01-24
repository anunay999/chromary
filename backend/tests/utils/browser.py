"""Test utilities for browser instance testing."""

from datetime import datetime, timedelta, timezone

from sqlmodel import Session

from app.models import BrowserInstance, BrowserStatus


def create_browser_instance(
    db: Session,
    *,
    status: BrowserStatus = BrowserStatus.PENDING,
    idle_timeout_seconds: int = 300,
    max_lifetime_seconds: int = 3600,
    websocket_url: str | None = None,
    process_id: int | None = None,
    cdp_port: int | None = None,
    error_message: str | None = None,
    expires_at: datetime | None = None,
) -> BrowserInstance:
    """Create a browser instance for testing.

    Args:
        db: Database session
        status: Browser status (default PENDING)
        idle_timeout_seconds: Idle timeout (default 300)
        max_lifetime_seconds: Max lifetime (default 3600)
        websocket_url: Optional WebSocket URL
        process_id: Optional process ID
        cdp_port: Optional CDP port
        error_message: Optional error message
        expires_at: Optional expiry time (default: now + max_lifetime)

    Returns:
        Created BrowserInstance
    """
    now = datetime.now(timezone.utc)
    if expires_at is None:
        expires_at = now + timedelta(seconds=max_lifetime_seconds)

    browser = BrowserInstance(
        status=status,
        idle_timeout_seconds=idle_timeout_seconds,
        max_lifetime_seconds=max_lifetime_seconds,
        websocket_url=websocket_url,
        process_id=process_id,
        cdp_port=cdp_port,
        error_message=error_message,
        created_at=now,
        updated_at=now,
        last_activity_at=now,
        expires_at=expires_at,
    )
    db.add(browser)
    db.commit()
    db.refresh(browser)
    return browser
