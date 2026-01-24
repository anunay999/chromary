"""WebSocket endpoints for browser CDP connections."""

import logging
import uuid

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.api.deps import get_db
from app.models import BrowserInstance, BrowserStatus
from app.services.browser_manager import browser_manager
from app.services.ws_proxy import ws_proxy

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/browsers", tags=["websocket"])


@router.websocket("/{browser_id}/ws")
async def browser_websocket(
    websocket: WebSocket,
    browser_id: uuid.UUID,
) -> None:
    """WebSocket endpoint for CDP connection to a browser instance.

    Clients can connect to this endpoint to interact with the browser
    using the Chrome DevTools Protocol.
    """
    await websocket.accept()

    # Get database session
    session_gen = get_db()
    session = next(session_gen)

    try:
        # Get browser instance
        browser_instance = session.get(BrowserInstance, browser_id)

        if not browser_instance:
            await websocket.close(code=4001, reason="Browser instance not found")
            logger.warning(f"WebSocket connection rejected: browser {browser_id} not found")
            return

        if browser_instance.status != BrowserStatus.RUNNING:
            await websocket.close(
                code=4003,
                reason=f"Browser not running (status: {browser_instance.status.value})",
            )
            logger.warning(
                f"WebSocket connection rejected: browser {browser_id} not running"
            )
            return

        # Get the actual browser from browser_manager
        browser = browser_manager.get_browser(browser_id)

        if not browser:
            await websocket.close(code=4002, reason="Browser process not available")
            logger.error(f"Browser {browser_id} in RUNNING state but no process found")
            return

        # Proxy the connection
        logger.info(f"WebSocket client connected to browser {browser_id}")
        await ws_proxy.proxy_connection(
            client_ws=websocket,
            browser=browser,
            session=session,
            browser_instance=browser_instance,
        )

    except WebSocketDisconnect:
        logger.info(f"WebSocket client disconnected from browser {browser_id}")
    except Exception as e:
        logger.error(f"WebSocket error for browser {browser_id}: {e}")
        try:
            await websocket.close(code=1011, reason="Internal server error")
        except Exception:
            pass
    finally:
        # Close the session generator
        try:
            next(session_gen, None)
        except StopIteration:
            pass
