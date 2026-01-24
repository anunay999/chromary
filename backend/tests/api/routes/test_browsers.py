"""Tests for browser instance API endpoints."""

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import BrowserStatus
from tests.utils.browser import create_browser_instance


class TestCreateBrowser:
    """Tests for POST /api/v1/browsers/"""

    def test_create_browser(self, client: TestClient, db: Session) -> None:
        """Test creating a browser with default values."""
        with patch(
            "app.api.routes.browsers.browser_manager.start_browser",
            new_callable=AsyncMock,
            return_value=("ws://test", 123, 9222),
        ):
            response = client.post(f"{settings.API_V1_STR}/browsers/", json={})
            assert response.status_code == 201
            content = response.json()
            assert content["status"] == BrowserStatus.RUNNING.value
            assert content["idle_timeout_seconds"] == 300
            assert content["max_lifetime_seconds"] == 3600
            assert "id" in content
            assert content["websocket_url"] == "ws://test"

    def test_create_browser_with_config(self, client: TestClient, db: Session) -> None:
        """Test creating a browser with custom config."""
        with patch(
            "app.api.routes.browsers.browser_manager.start_browser",
            new_callable=AsyncMock,
            return_value=("ws://test", 123, 9222),
        ):
            response = client.post(
                f"{settings.API_V1_STR}/browsers/",
                json={
                    "idle_timeout_seconds": 600,
                    "max_lifetime_seconds": 7200,
                    "browser_config": {"viewport": {"width": 1920, "height": 1080}},
                },
            )
            assert response.status_code == 201
            content = response.json()
            assert content["idle_timeout_seconds"] == 600
            assert content["max_lifetime_seconds"] == 7200
            assert content["browser_config"] == {"viewport": {"width": 1920, "height": 1080}}

    def test_create_browser_quota_exceeded(
        self, client: TestClient, db: Session
    ) -> None:
        """Test quota enforcement when max concurrent browsers reached."""
        # Create max browsers
        for _ in range(settings.BROWSER_MAX_CONCURRENT):
            create_browser_instance(db, status=BrowserStatus.RUNNING)

        response = client.post(f"{settings.API_V1_STR}/browsers/", json={})
        assert response.status_code == 429
        assert "Maximum concurrent browsers" in response.json()["detail"]

    def test_create_browser_error_state(
        self, client: TestClient, db: Session
    ) -> None:
        """Test browser creation when start fails."""
        with patch(
            "app.api.routes.browsers.browser_manager.start_browser",
            new_callable=AsyncMock,
            side_effect=RuntimeError("Failed to start browser"),
        ):
            response = client.post(f"{settings.API_V1_STR}/browsers/", json={})
            assert response.status_code == 201
            content = response.json()
            assert content["status"] == BrowserStatus.ERROR.value
            assert "Failed to start browser" in content["error_message"]


class TestListBrowsers:
    """Tests for GET /api/v1/browsers/"""

    def test_list_browsers_empty(self, client: TestClient, db: Session) -> None:
        """Test listing browsers when none exist."""
        response = client.get(f"{settings.API_V1_STR}/browsers/")
        assert response.status_code == 200
        content = response.json()
        assert content["data"] == []
        assert content["count"] == 0

    def test_list_browsers(self, client: TestClient, db: Session) -> None:
        """Test listing multiple browsers."""
        create_browser_instance(db, status=BrowserStatus.RUNNING)
        create_browser_instance(db, status=BrowserStatus.STOPPED)

        response = client.get(f"{settings.API_V1_STR}/browsers/")
        assert response.status_code == 200
        content = response.json()
        assert content["count"] == 2
        assert len(content["data"]) == 2

    def test_list_browsers_with_status_filter(
        self, client: TestClient, db: Session
    ) -> None:
        """Test filtering browsers by status."""
        create_browser_instance(db, status=BrowserStatus.RUNNING)
        create_browser_instance(db, status=BrowserStatus.STOPPED)

        response = client.get(
            f"{settings.API_V1_STR}/browsers/", params={"status": "running"}
        )
        assert response.status_code == 200
        content = response.json()
        assert content["count"] == 1
        assert content["data"][0]["status"] == "running"


class TestGetBrowser:
    """Tests for GET /api/v1/browsers/{id}"""

    def test_get_browser(self, client: TestClient, db: Session) -> None:
        """Test getting a specific browser."""
        browser = create_browser_instance(db)

        response = client.get(f"{settings.API_V1_STR}/browsers/{browser.id}")
        assert response.status_code == 200
        content = response.json()
        assert content["id"] == str(browser.id)

    def test_get_browser_not_found(self, client: TestClient, db: Session) -> None:
        """Test getting a non-existent browser."""
        response = client.get(f"{settings.API_V1_STR}/browsers/{uuid.uuid4()}")
        assert response.status_code == 404


class TestUpdateBrowser:
    """Tests for PATCH /api/v1/browsers/{id}"""

    def test_update_browser_pending(self, client: TestClient, db: Session) -> None:
        """Test updating a PENDING browser."""
        browser = create_browser_instance(db, status=BrowserStatus.PENDING)

        response = client.patch(
            f"{settings.API_V1_STR}/browsers/{browser.id}",
            json={"idle_timeout_seconds": 600},
        )
        assert response.status_code == 200
        assert response.json()["idle_timeout_seconds"] == 600

    def test_update_browser_sleeping(self, client: TestClient, db: Session) -> None:
        """Test updating a SLEEPING browser."""
        browser = create_browser_instance(db, status=BrowserStatus.SLEEPING)

        response = client.patch(
            f"{settings.API_V1_STR}/browsers/{browser.id}",
            json={"idle_timeout_seconds": 600},
        )
        assert response.status_code == 200

    def test_update_browser_running_fails(
        self, client: TestClient, db: Session
    ) -> None:
        """Test that updating a RUNNING browser fails."""
        browser = create_browser_instance(db, status=BrowserStatus.RUNNING)

        response = client.patch(
            f"{settings.API_V1_STR}/browsers/{browser.id}",
            json={"idle_timeout_seconds": 600},
        )
        assert response.status_code == 400

    def test_update_browser_not_found(self, client: TestClient, db: Session) -> None:
        """Test updating a non-existent browser."""
        response = client.patch(
            f"{settings.API_V1_STR}/browsers/{uuid.uuid4()}",
            json={"idle_timeout_seconds": 600},
        )
        assert response.status_code == 404


class TestDeleteBrowser:
    """Tests for DELETE /api/v1/browsers/{id}"""

    def test_delete_browser(self, client: TestClient, db: Session) -> None:
        """Test deleting a browser."""
        browser = create_browser_instance(db, status=BrowserStatus.RUNNING)

        with patch(
            "app.api.routes.browsers.browser_manager.stop_browser",
            new_callable=AsyncMock,
            return_value=True,
        ):
            response = client.delete(f"{settings.API_V1_STR}/browsers/{browser.id}")
            assert response.status_code == 200
            assert "terminated" in response.json()["message"]

        # Verify status changed
        db.refresh(browser)
        assert browser.status == BrowserStatus.STOPPED

    def test_delete_browser_not_found(self, client: TestClient, db: Session) -> None:
        """Test deleting a non-existent browser."""
        response = client.delete(f"{settings.API_V1_STR}/browsers/{uuid.uuid4()}")
        assert response.status_code == 404


class TestKeepaliveBrowser:
    """Tests for POST /api/v1/browsers/{id}/keepalive"""

    def test_keepalive_browser_running(self, client: TestClient, db: Session) -> None:
        """Test keepalive on a RUNNING browser."""
        browser = create_browser_instance(db, status=BrowserStatus.RUNNING)
        old_activity = browser.last_activity_at

        response = client.post(f"{settings.API_V1_STR}/browsers/{browser.id}/keepalive")
        assert response.status_code == 200
        assert response.json()["status"] == "running"

        db.refresh(browser)
        assert browser.last_activity_at > old_activity

    def test_keepalive_browser_sleeping_wakes_up(
        self, client: TestClient, db: Session
    ) -> None:
        """Test keepalive on a SLEEPING browser wakes it up."""
        browser = create_browser_instance(db, status=BrowserStatus.SLEEPING)

        with patch(
            "app.api.routes.browsers.browser_manager.start_browser",
            new_callable=AsyncMock,
            return_value=("ws://test", 123, 9222),
        ):
            response = client.post(
                f"{settings.API_V1_STR}/browsers/{browser.id}/keepalive"
            )
            assert response.status_code == 200
            assert response.json()["status"] == "running"

    def test_keepalive_browser_pending_fails(
        self, client: TestClient, db: Session
    ) -> None:
        """Test keepalive on a PENDING browser fails."""
        browser = create_browser_instance(db, status=BrowserStatus.PENDING)

        response = client.post(f"{settings.API_V1_STR}/browsers/{browser.id}/keepalive")
        assert response.status_code == 400

    def test_keepalive_browser_stopped_fails(
        self, client: TestClient, db: Session
    ) -> None:
        """Test keepalive on a STOPPED browser fails."""
        browser = create_browser_instance(db, status=BrowserStatus.STOPPED)

        response = client.post(f"{settings.API_V1_STR}/browsers/{browser.id}/keepalive")
        assert response.status_code == 400

    def test_keepalive_browser_not_found(
        self, client: TestClient, db: Session
    ) -> None:
        """Test keepalive on a non-existent browser."""
        response = client.post(
            f"{settings.API_V1_STR}/browsers/{uuid.uuid4()}/keepalive"
        )
        assert response.status_code == 404


class TestRestartBrowser:
    """Tests for POST /api/v1/browsers/{id}/restart"""

    def test_restart_browser_stopped(self, client: TestClient, db: Session) -> None:
        """Test restarting a STOPPED browser."""
        browser = create_browser_instance(db, status=BrowserStatus.STOPPED)

        with patch(
            "app.api.routes.browsers.browser_manager.start_browser",
            new_callable=AsyncMock,
            return_value=("ws://test", 123, 9222),
        ):
            response = client.post(
                f"{settings.API_V1_STR}/browsers/{browser.id}/restart"
            )
            assert response.status_code == 200
            assert response.json()["status"] == "running"

    def test_restart_browser_error(self, client: TestClient, db: Session) -> None:
        """Test restarting an ERROR browser."""
        browser = create_browser_instance(
            db, status=BrowserStatus.ERROR, error_message="Previous error"
        )

        with patch(
            "app.api.routes.browsers.browser_manager.start_browser",
            new_callable=AsyncMock,
            return_value=("ws://test", 123, 9222),
        ):
            response = client.post(
                f"{settings.API_V1_STR}/browsers/{browser.id}/restart"
            )
            assert response.status_code == 200
            content = response.json()
            assert content["status"] == "running"
            assert content["error_message"] is None

    def test_restart_browser_running_fails(
        self, client: TestClient, db: Session
    ) -> None:
        """Test restarting a RUNNING browser fails."""
        browser = create_browser_instance(db, status=BrowserStatus.RUNNING)

        response = client.post(f"{settings.API_V1_STR}/browsers/{browser.id}/restart")
        assert response.status_code == 400
        assert "Cannot restart" in response.json()["detail"]

    def test_restart_browser_pending_fails(
        self, client: TestClient, db: Session
    ) -> None:
        """Test restarting a PENDING browser fails."""
        browser = create_browser_instance(db, status=BrowserStatus.PENDING)

        response = client.post(f"{settings.API_V1_STR}/browsers/{browser.id}/restart")
        assert response.status_code == 400

    def test_restart_browser_expired_fails(
        self, client: TestClient, db: Session
    ) -> None:
        """Test restarting an expired browser fails."""
        browser = create_browser_instance(
            db,
            status=BrowserStatus.STOPPED,
            expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
        )

        response = client.post(f"{settings.API_V1_STR}/browsers/{browser.id}/restart")
        assert response.status_code == 400
        assert "expired" in response.json()["detail"]

    def test_restart_browser_not_found(self, client: TestClient, db: Session) -> None:
        """Test restarting a non-existent browser."""
        response = client.post(
            f"{settings.API_V1_STR}/browsers/{uuid.uuid4()}/restart"
        )
        assert response.status_code == 404
