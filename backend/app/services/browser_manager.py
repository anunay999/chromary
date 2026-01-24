"""Browser lifecycle management using Playwright."""

import asyncio
import logging
import socket
import uuid
from dataclasses import dataclass
from typing import Any

from playwright.async_api import Browser, Playwright, async_playwright

logger = logging.getLogger(__name__)


def _find_free_port() -> int:
    """Find a free port on localhost."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("", 0))
        s.listen(1)
        port = s.getsockname()[1]
    return port


@dataclass
class BrowserInfo:
    """Information about a running browser instance."""

    browser: Browser
    ws_endpoint: str
    process_id: int | None
    cdp_port: int


class BrowserManager:
    """Manages Chromium browser process lifecycle.

    This class handles:
    - Launching browser processes via Playwright
    - Tracking running browsers
    - Graceful shutdown of browsers
    - Health checks for browser processes
    """

    def __init__(self) -> None:
        self._browsers: dict[uuid.UUID, BrowserInfo] = {}
        self._playwright: Playwright | None = None
        self._lock = asyncio.Lock()
        self._initialized = False

    async def initialize(self) -> None:
        """Initialize Playwright. Must be called before using the manager."""
        if self._initialized:
            return

        async with self._lock:
            if self._initialized:
                return
            self._playwright = await async_playwright().start()
            self._initialized = True
            logger.info("BrowserManager initialized")

    async def shutdown(self) -> None:
        """Shutdown all browsers and cleanup Playwright."""
        async with self._lock:
            # Stop all browsers
            for instance_id in list(self._browsers.keys()):
                await self._stop_browser_internal(instance_id)

            # Stop Playwright
            if self._playwright:
                await self._playwright.stop()
                self._playwright = None

            self._initialized = False
            logger.info("BrowserManager shutdown complete")

    async def start_browser(
        self,
        instance_id: uuid.UUID,
        browser_config: dict[str, Any] | None = None,
    ) -> tuple[str, int | None, int]:
        """Launch a Chromium browser and return connection info.

        Args:
            instance_id: UUID of the browser instance
            browser_config: Optional configuration (viewport, user_agent, etc.)

        Returns:
            Tuple of (websocket_url, process_id, cdp_port)

        Raises:
            RuntimeError: If manager not initialized or browser already exists
        """
        if not self._initialized or not self._playwright:
            raise RuntimeError("BrowserManager not initialized")

        if instance_id in self._browsers:
            raise RuntimeError(f"Browser {instance_id} already running")

        async with self._lock:
            # Find a free port for CDP
            cdp_port = _find_free_port()

            # Build launch arguments
            launch_args = [
                "--disable-gpu",
                "--disable-dev-shm-usage",
                "--disable-setuid-sandbox",
                "--no-sandbox",
                f"--remote-debugging-port={cdp_port}",
            ]

            # Apply additional args from config if provided
            if browser_config and "args" in browser_config:
                launch_args.extend(browser_config["args"])

            # Launch browser with CDP enabled on the specific port
            browser = await self._playwright.chromium.launch(
                headless=True,
                args=launch_args,
            )

            # Wait a moment for the browser to be ready
            await asyncio.sleep(0.5)

            # The CDP WebSocket endpoint
            ws_endpoint = f"ws://127.0.0.1:{cdp_port}"

            # Try to get process ID (not always available)
            process_id = None

            self._browsers[instance_id] = BrowserInfo(
                browser=browser,
                ws_endpoint=ws_endpoint,
                process_id=process_id,
                cdp_port=cdp_port,
            )

            logger.info(f"Browser {instance_id} started on port {cdp_port}")
            logger.info(f"CDP endpoint: {ws_endpoint}")

            return (
                ws_endpoint,
                process_id,
                cdp_port,
            )

    async def stop_browser(self, instance_id: uuid.UUID) -> bool:
        """Stop a browser instance.

        Args:
            instance_id: UUID of the browser instance to stop

        Returns:
            True if browser was stopped, False if not found
        """
        async with self._lock:
            return await self._stop_browser_internal(instance_id)

    async def _stop_browser_internal(self, instance_id: uuid.UUID) -> bool:
        """Internal method to stop browser without acquiring lock."""
        if instance_id not in self._browsers:
            return False

        browser_info = self._browsers.pop(instance_id)
        try:
            await browser_info.browser.close()
            logger.info(f"Browser {instance_id} stopped")
        except Exception as e:
            logger.error(f"Error stopping browser {instance_id}: {e}")

        return True

    async def is_healthy(self, instance_id: uuid.UUID) -> bool:
        """Check if a browser instance is healthy and responsive.

        Args:
            instance_id: UUID of the browser instance

        Returns:
            True if browser is healthy, False otherwise
        """
        if instance_id not in self._browsers:
            return False

        browser_info = self._browsers[instance_id]
        try:
            # Check if browser is connected
            if not browser_info.browser.is_connected():
                return False
            return True
        except Exception as e:
            logger.warning(f"Health check failed for browser {instance_id}: {e}")
            return False

    def get_browser(self, instance_id: uuid.UUID) -> Browser | None:
        """Get a browser instance by ID.

        Args:
            instance_id: UUID of the browser instance

        Returns:
            Browser instance or None if not found
        """
        browser_info = self._browsers.get(instance_id)
        return browser_info.browser if browser_info else None

    def get_browser_info(self, instance_id: uuid.UUID) -> BrowserInfo | None:
        """Get browser info by ID.

        Args:
            instance_id: UUID of the browser instance

        Returns:
            BrowserInfo or None if not found
        """
        return self._browsers.get(instance_id)

    def get_cdp_endpoint(self, instance_id: uuid.UUID) -> str | None:
        """Get the CDP WebSocket endpoint for a browser.

        Args:
            instance_id: UUID of the browser instance

        Returns:
            CDP WebSocket URL or None if not found
        """
        browser_info = self._browsers.get(instance_id)
        return browser_info.ws_endpoint if browser_info else None

    @property
    def active_count(self) -> int:
        """Get count of active browsers."""
        return len(self._browsers)

    @property
    def is_initialized(self) -> bool:
        """Check if manager is initialized."""
        return self._initialized


# Global singleton instance
browser_manager = BrowserManager()
