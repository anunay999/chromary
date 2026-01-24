"""Browser instance management API routes."""

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from sqlmodel import func, select

from app.api.deps import SessionDep
from app.core.config import settings
from app.models import (
    BrowserInstance,
    BrowserInstanceCreate,
    BrowserInstancePublic,
    BrowserInstancesPublic,
    BrowserInstanceUpdate,
    BrowserStatus,
    Message,
)
from app.services.browser_manager import browser_manager

router = APIRouter(prefix="/browsers", tags=["browsers"])


def _generate_public_websocket_url(browser_id: uuid.UUID) -> str:
    """Generate public WebSocket URL for a browser instance.
    
    Args:
        browser_id: UUID of the browser instance
        
    Returns:
        Public WebSocket URL pointing to FastAPI proxy endpoint
    """
    api_base = settings.PUBLIC_API_BASE_URL
    if api_base.startswith("https://"):
        ws_scheme = "wss://"
        api_host = api_base.replace("https://", "")
    elif api_base.startswith("http://"):
        ws_scheme = "ws://"
        api_host = api_base.replace("http://", "")
    else:
        # Fallback for localhost without scheme
        ws_scheme = "ws://"
        api_host = api_base
    
    return f"{ws_scheme}{api_host}{settings.API_V1_STR}/browsers/{browser_id}/ws"


@router.post("/", response_model=BrowserInstancePublic, status_code=201)
async def create_browser(
    session: SessionDep,
    browser_in: BrowserInstanceCreate,
) -> Any:
    """Create a new browser instance and provision a Chromium process."""
    # Check global quota
    active_count = session.exec(
        select(func.count())
        .select_from(BrowserInstance)
        .where(
            BrowserInstance.status.in_(
                [BrowserStatus.PENDING, BrowserStatus.RUNNING, BrowserStatus.SLEEPING]
            )
        )
    ).one()

    if active_count >= settings.BROWSER_MAX_CONCURRENT:
        raise HTTPException(
            status_code=429,
            detail=f"Maximum concurrent browsers ({settings.BROWSER_MAX_CONCURRENT}) reached",
        )

    now = datetime.now(timezone.utc)
    # Ensure max_lifetime_seconds is set (use default if not provided)
    max_lifetime = browser_in.max_lifetime_seconds or settings.BROWSER_DEFAULT_MAX_LIFETIME
    expires_at = now + timedelta(seconds=max_lifetime)
    
    # Validate expires_at is in the future
    if expires_at <= now:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid max_lifetime_seconds: expiration time must be in the future",
        )

    browser = BrowserInstance.model_validate(
        browser_in,
        update={
            "expires_at": expires_at,
            "created_at": now,
            "updated_at": now,
            "last_activity_at": now,
        },
    )
    session.add(browser)
    session.commit()
    session.refresh(browser)

    # Start the browser process
    try:
        ws_url, process_id, cdp_port = await browser_manager.start_browser(
            browser.id, browser_in.browser_config
        )
        browser.status = BrowserStatus.RUNNING
        # Generate public WebSocket URL through FastAPI proxy endpoint
        browser.websocket_url = _generate_public_websocket_url(browser.id)
        browser.process_id = process_id
        browser.cdp_port = cdp_port
        browser.updated_at = datetime.now(timezone.utc)
    except Exception as e:
        browser.status = BrowserStatus.ERROR
        browser.error_message = str(e)[:1024]
        browser.updated_at = datetime.now(timezone.utc)

    session.add(browser)
    session.commit()
    session.refresh(browser)
    return browser


@router.get("/", response_model=BrowserInstancesPublic)
async def list_browsers(
    session: SessionDep,
    status: BrowserStatus | None = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
) -> Any:
    """List all browser instances."""
    now = datetime.now(timezone.utc)
    
    # Build base query
    query = select(BrowserInstance)
    count_query = select(func.count()).select_from(BrowserInstance)

    if status:
        query = query.where(BrowserInstance.status == status)
        count_query = count_query.where(BrowserInstance.status == status)

    count = session.exec(count_query).one()
    browsers = session.exec(query.offset(skip).limit(limit)).all()

    # Safety check: Automatically stop expired browsers that are still marked as active
    # This prevents showing expired browsers as RUNNING/SLEEPING/PENDING
    logger = logging.getLogger(__name__)
    
    expired_ids = []
    for browser in browsers:
        if browser.expires_at and browser.status in [BrowserStatus.RUNNING, BrowserStatus.SLEEPING, BrowserStatus.PENDING]:
            # Normalize expires_at to timezone-aware UTC for comparison
            expires_at = browser.expires_at
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            
            if expires_at < now:
                logger.warning(f"Safety check: Browser {browser.id} expired at {expires_at} (now: {now}), stopping")
                browser.status = BrowserStatus.STOPPED
                # Ensure stopped browsers show past expiry
                browser.expires_at = now
                browser.updated_at = now
                session.add(browser)
                expired_ids.append(browser.id)
                # Stop the browser process if it's still running
                try:
                    await browser_manager.stop_browser(browser.id)
                except Exception as e:
                    logger.warning(f"Failed to stop browser {browser.id} process: {e}")
        elif browser.expires_at and browser.status == BrowserStatus.STOPPED:
            expires_at = browser.expires_at
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if expires_at > now:
                logger.info(
                    f"Safety check: Browser {browser.id} is stopped but expires_at is in the future ({expires_at}); normalizing"
                )
                browser.expires_at = now
                browser.updated_at = now
                session.add(browser)
                expired_ids.append(browser.id)
    
    if expired_ids:
        session.commit()
        # Re-execute query to ensure we have the latest data
        browsers = session.exec(query.offset(skip).limit(limit)).all()

    return BrowserInstancesPublic(data=browsers, count=count)


@router.get("/{browser_id}", response_model=BrowserInstancePublic)
def get_browser(
    session: SessionDep,
    browser_id: uuid.UUID,
) -> Any:
    """Get a specific browser instance."""
    browser = session.get(BrowserInstance, browser_id)
    if not browser:
        raise HTTPException(status_code=404, detail="Browser instance not found")
    
    # Safety check: Automatically stop expired browsers that are still marked as active
    now = datetime.now(timezone.utc)
    if browser.expires_at and browser.status in [BrowserStatus.RUNNING, BrowserStatus.SLEEPING, BrowserStatus.PENDING]:
        # Normalize expires_at to timezone-aware UTC for comparison
        expires_at = browser.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        
        if expires_at < now:
            browser.status = BrowserStatus.STOPPED
            browser.expires_at = now
            browser.updated_at = now
            session.add(browser)
            session.commit()
            session.refresh(browser)
    elif browser.expires_at and browser.status == BrowserStatus.STOPPED:
        expires_at = browser.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at > now:
            browser.expires_at = now
            browser.updated_at = now
            session.add(browser)
            session.commit()
            session.refresh(browser)
    
    return browser


@router.patch("/{browser_id}", response_model=BrowserInstancePublic)
def update_browser(
    session: SessionDep,
    browser_id: uuid.UUID,
    browser_in: BrowserInstanceUpdate,
) -> Any:
    """Update a browser instance (only allowed for PENDING/SLEEPING)."""
    browser = session.get(BrowserInstance, browser_id)
    if not browser:
        raise HTTPException(status_code=404, detail="Browser instance not found")

    if browser.status not in [BrowserStatus.PENDING, BrowserStatus.SLEEPING]:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot update browser in {browser.status} status",
        )

    update_data = browser_in.model_dump(exclude_unset=True)
    update_data["updated_at"] = datetime.now(timezone.utc)
    browser.sqlmodel_update(update_data)

    session.add(browser)
    session.commit()
    session.refresh(browser)
    return browser


@router.delete("/{browser_id}", response_model=Message)
async def delete_browser(
    session: SessionDep,
    browser_id: uuid.UUID,
) -> Any:
    """Terminate a browser instance."""
    browser = session.get(BrowserInstance, browser_id)
    if not browser:
        raise HTTPException(status_code=404, detail="Browser instance not found")

    # Stop the browser process
    await browser_manager.stop_browser(browser_id)

    now = datetime.now(timezone.utc)
    browser.status = BrowserStatus.STOPPED
    # Ensure stopped browsers show past expiry
    browser.expires_at = now
    browser.updated_at = now

    session.add(browser)
    session.commit()
    return Message(message="Browser instance terminated")


@router.post("/{browser_id}/keepalive", response_model=BrowserInstancePublic)
async def keepalive_browser(
    session: SessionDep,
    browser_id: uuid.UUID,
) -> Any:
    """Reset idle timeout for a browser instance."""
    browser = session.get(BrowserInstance, browser_id)
    if not browser:
        raise HTTPException(status_code=404, detail="Browser instance not found")

    if browser.status not in [BrowserStatus.RUNNING, BrowserStatus.SLEEPING]:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot keepalive browser in {browser.status} status",
        )

    now = datetime.now(timezone.utc)
    browser.last_activity_at = now
    browser.updated_at = now

    # Wake up if sleeping - restart the browser process
    if browser.status == BrowserStatus.SLEEPING:
        try:
            ws_url, process_id, cdp_port = await browser_manager.start_browser(
                browser.id, browser.browser_config
            )
            browser.status = BrowserStatus.RUNNING
            browser.websocket_url = _generate_public_websocket_url(browser.id)
            browser.process_id = process_id
            browser.cdp_port = cdp_port
            browser.error_message = None
        except Exception as e:
            browser.status = BrowserStatus.ERROR
            browser.error_message = str(e)[:1024]

    session.add(browser)
    session.commit()
    session.refresh(browser)
    return browser


@router.post("/{browser_id}/restart", response_model=BrowserInstancePublic)
async def restart_browser(
    session: SessionDep,
    browser_id: uuid.UUID,
) -> Any:
    """Restart a stopped or errored browser instance."""
    browser = session.get(BrowserInstance, browser_id)
    if not browser:
        raise HTTPException(status_code=404, detail="Browser instance not found")

    if browser.status not in [BrowserStatus.STOPPED, BrowserStatus.ERROR]:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot restart browser in {browser.status} status. Only STOPPED or ERROR browsers can be restarted.",
        )

    now = datetime.now(timezone.utc)

    # Check if browser has expired (handle both naive and aware datetimes)
    if browser.expires_at:
        expires_at = browser.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at < now:
            raise HTTPException(
                status_code=400,
                detail="Cannot restart expired browser. Create a new browser instance.",
            )

    # Try to start the browser process
    try:
        ws_url, process_id, cdp_port = await browser_manager.start_browser(
            browser.id, browser.browser_config
        )
        browser.status = BrowserStatus.RUNNING
        browser.websocket_url = _generate_public_websocket_url(browser.id)
        browser.process_id = process_id
        browser.cdp_port = cdp_port
        browser.error_message = None
        browser.last_activity_at = now
        browser.updated_at = now
    except Exception as e:
        browser.status = BrowserStatus.ERROR
        browser.error_message = str(e)[:1024]
        browser.updated_at = now

    session.add(browser)
    session.commit()
    session.refresh(browser)
    return browser
