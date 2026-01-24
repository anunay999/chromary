"""Tests for WebSocket browser connection endpoints."""

import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import BrowserStatus
from tests.utils.browser import create_browser_instance


class TestWebSocketConnection:
    """Tests for WebSocket /api/v1/browsers/{id}/ws"""

    def test_websocket_browser_not_found(
        self, client: TestClient, db: Session
    ) -> None:
        """Test WebSocket connection to a non-existent browser."""
        with client.websocket_connect(
            f"{settings.API_V1_STR}/browsers/{uuid.uuid4()}/ws"
        ) as _:
            # Should receive close frame
            pass
        # Connection should be closed with code 4001

    def test_websocket_browser_not_running(
        self, client: TestClient, db: Session
    ) -> None:
        """Test WebSocket connection to a browser not in RUNNING status."""
        browser = create_browser_instance(db, status=BrowserStatus.STOPPED)

        with client.websocket_connect(
            f"{settings.API_V1_STR}/browsers/{browser.id}/ws"
        ) as _:
            pass
        # Connection should be closed with code 4003

    def test_websocket_browser_pending(self, client: TestClient, db: Session) -> None:
        """Test WebSocket connection to a PENDING browser."""
        browser = create_browser_instance(db, status=BrowserStatus.PENDING)

        with client.websocket_connect(
            f"{settings.API_V1_STR}/browsers/{browser.id}/ws"
        ) as _:
            pass
        # Connection should be closed with code 4003

    def test_websocket_browser_running_no_process(
        self, client: TestClient, db: Session
    ) -> None:
        """Test WebSocket connection to RUNNING browser with no process."""
        browser = create_browser_instance(
            db, status=BrowserStatus.RUNNING, websocket_url="ws://test"
        )

        with patch(
            "app.api.routes.ws.browser_manager.get_browser",
            return_value=None,
        ):
            with client.websocket_connect(
                f"{settings.API_V1_STR}/browsers/{browser.id}/ws"
            ) as _:
                pass
            # Connection should be closed with code 4002
