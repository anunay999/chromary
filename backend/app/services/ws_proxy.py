"""WebSocket proxy for Chrome DevTools Protocol connections."""

import asyncio
import logging
from datetime import datetime, timezone

from fastapi import WebSocket, WebSocketDisconnect
from playwright.async_api import Browser
from sqlmodel import Session

from app.models import BrowserInstance

logger = logging.getLogger(__name__)


class CDPProxy:
    """Proxies WebSocket connections between clients and browser CDP endpoints.

    This class handles:
    - Accepting client WebSocket connections
    - Forwarding messages to/from the browser's CDP endpoint
    - Tracking activity for idle timeout management
    - Graceful disconnect handling
    """

    def __init__(self) -> None:
        self._active_connections: dict[str, list[WebSocket]] = {}

    async def proxy_connection(
        self,
        client_ws: WebSocket,
        browser: Browser,
        session: Session,
        browser_instance: BrowserInstance,
    ) -> None:
        """Proxy WebSocket messages between client and browser CDP.

        Args:
            client_ws: Client's WebSocket connection
            browser: Playwright Browser instance
            session: Database session for updating activity
            browser_instance: BrowserInstance model for tracking
        """
        browser_id = str(browser_instance.id)

        # Track this connection
        if browser_id not in self._active_connections:
            self._active_connections[browser_id] = []
        self._active_connections[browser_id].append(client_ws)

        try:
            # Create a new CDP session through a browser context
            context = await browser.new_context()
            page = await context.new_page()

            # Get CDP session for the page (kept for future use)
            _ = await context.new_cdp_session(page)

            # Set up bidirectional message forwarding
            async def forward_to_browser() -> None:
                """Forward messages from client to browser CDP."""
                try:
                    while True:
                        data = await client_ws.receive_text()
                        # Update activity timestamp
                        self._update_activity(session, browser_instance)
                        # Send to CDP (this is simplified - real impl would parse and route)
                        logger.debug(f"Client -> Browser: {data[:100]}...")
                except WebSocketDisconnect:
                    logger.info(f"Client disconnected from browser {browser_id}")
                except Exception as e:
                    logger.error(f"Error forwarding to browser: {e}")

            async def forward_to_client() -> None:
                """Forward CDP events to client."""
                try:
                    # In a real implementation, we'd subscribe to CDP events
                    # and forward them to the client
                    while True:
                        await asyncio.sleep(0.1)
                except Exception as e:
                    logger.error(f"Error forwarding to client: {e}")

            # Run both directions concurrently
            await asyncio.gather(
                forward_to_browser(),
                forward_to_client(),
                return_exceptions=True,
            )

        except Exception as e:
            logger.error(f"Proxy error for browser {browser_id}: {e}")
            raise
        finally:
            # Cleanup
            if browser_id in self._active_connections:
                if client_ws in self._active_connections[browser_id]:
                    self._active_connections[browser_id].remove(client_ws)
                if not self._active_connections[browser_id]:
                    del self._active_connections[browser_id]

    def _update_activity(
        self, session: Session, browser_instance: BrowserInstance
    ) -> None:
        """Update the last_activity_at timestamp for a browser instance."""
        try:
            browser_instance.last_activity_at = datetime.now(timezone.utc)
            session.add(browser_instance)
            session.commit()
        except Exception as e:
            logger.warning(f"Failed to update activity timestamp: {e}")
            session.rollback()

    def get_connection_count(self, browser_id: str) -> int:
        """Get the number of active connections to a browser.

        Args:
            browser_id: UUID string of the browser instance

        Returns:
            Number of active WebSocket connections
        """
        return len(self._active_connections.get(browser_id, []))

    async def disconnect_all(self, browser_id: str) -> None:
        """Disconnect all clients from a browser.

        Args:
            browser_id: UUID string of the browser instance
        """
        if browser_id not in self._active_connections:
            return

        connections = self._active_connections.get(browser_id, [])
        for ws in connections:
            try:
                await ws.close(code=1001, reason="Browser shutting down")
            except Exception as e:
                logger.warning(f"Error closing connection: {e}")

        if browser_id in self._active_connections:
            del self._active_connections[browser_id]


# Global singleton instance
ws_proxy = CDPProxy()
