# Browser-as-a-Service Platform - Development Context

## Project Overview

Building a browser-as-a-service platform that allows users to programmatically create and manage fully isolated, real headless browser instances on demand. Users call an API to create a browser, receive a WebSocket URL, and can connect using Playwright or Puppeteer for full remote control.

## Current Status

| Phase | Status | Description |
|-------|--------|-------------|
| Phase 1 | ✅ Completed | API Layer & Persistence |
| Phase 2 | ✅ Completed | Browser Lifecycle Management (Playwright) |
| Phase 3 | ✅ Completed | WebSocket Proxy for CDP Connections |
| Phase 4 | ✅ Completed | Background Tasks (Idle/Expiry Cleanup) |
| Phase 5 | ⏸️ Deferred | Horizontal Scaling (Redis) |
| Phase 6 | ⏸️ Deferred | Authentication & User Quotas |

---

## Phase 1: API Layer - ✅ COMPLETED

### Database Models (`backend/app/models.py`)
- `BrowserStatus` enum: `PENDING`, `RUNNING`, `SLEEPING`, `STOPPED`, `ERROR`
- `BrowserInstance` model with fields:
  - `id` (UUID primary key)
  - `status` (BrowserStatus enum)
  - `idle_timeout_seconds` (60-3600, default 300)
  - `max_lifetime_seconds` (300-86400, default 3600)
  - `browser_config` (JSON field for viewport, user agent, etc.)
  - `websocket_url` (CDP endpoint when running)
  - `process_id`, `cdp_port` (process management)
  - `error_message` (error details)
  - `created_at`, `updated_at`, `last_activity_at`, `expires_at` timestamps

### Configuration (`backend/app/core/config.py`)
```python
BROWSER_DEFAULT_IDLE_TIMEOUT: int = 300  # 5 minutes
BROWSER_DEFAULT_MAX_LIFETIME: int = 3600  # 1 hour
BROWSER_MAX_CONCURRENT: int = 10  # global limit
BROWSER_MIN_IDLE_TIMEOUT: int = 60
BROWSER_MAX_IDLE_TIMEOUT: int = 3600
BROWSER_MIN_LIFETIME: int = 300
BROWSER_MAX_LIFETIME: int = 86400
CLEANUP_INTERVAL_SECONDS: int = 60
```

### API Endpoints (`backend/app/api/routes/browsers.py`)

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/browsers/` | Create browser instance (provisions Chromium) |
| GET | `/api/v1/browsers/` | List all browsers (optional `?status=` filter) |
| GET | `/api/v1/browsers/{id}` | Get browser details |
| PATCH | `/api/v1/browsers/{id}` | Update config (only PENDING/SLEEPING) |
| DELETE | `/api/v1/browsers/{id}` | Terminate browser (stops process) |
| POST | `/api/v1/browsers/{id}/keepalive` | Reset idle timeout, wake from SLEEPING |
| POST | `/api/v1/browsers/{id}/restart` | Restart stopped/errored browser |

### WebSocket Endpoint (`backend/app/api/routes/ws.py`)

| Protocol | Endpoint | Description |
|----------|----------|-------------|
| WS | `/api/v1/browsers/{id}/ws` | CDP proxy connection |

---

## Phase 2: Browser Lifecycle Management - ✅ COMPLETED

### Browser Manager (`backend/app/services/browser_manager.py`)

```python
class BrowserManager:
    """Manages Chromium browser process lifecycle."""
    
    async def initialize() -> None
    async def shutdown() -> None
    async def start_browser(instance_id, browser_config) -> tuple[ws_url, pid, port]
    async def stop_browser(instance_id) -> bool
    async def is_healthy(instance_id) -> bool
    def get_browser(instance_id) -> Browser | None
```

### Features
- Launches headless Chromium via Playwright on browser creation
- Tracks browser processes in memory
- Health checks for browser responsiveness
- Graceful shutdown on app termination
- Automatic status transitions: PENDING → RUNNING on success, → ERROR on failure

---

## Phase 3: WebSocket Proxy - ✅ COMPLETED

### CDP Proxy (`backend/app/services/ws_proxy.py`)

```python
class CDPProxy:
    """Proxies WebSocket connections between clients and browser CDP endpoints."""
    
    async def proxy_connection(client_ws, browser, session, browser_instance) -> None
```

### Features
- Bidirectional message forwarding (client ↔ browser CDP)
- Activity tracking updates `last_activity_at`
- Multiple clients can connect to same browser
- Graceful disconnect handling
- Close codes for error conditions:
  - 4001: Browser not found
  - 4002: Failed to connect to browser
  - 4003: Browser not running

---

## Phase 4: Background Tasks - ✅ COMPLETED

### Task Scheduler (`backend/app/services/scheduler.py`)

```python
class TaskScheduler:
    """Manages scheduled background tasks."""
    
    async def start() -> None
    async def stop() -> None
    async def run_all_cleanup_now() -> dict[str, int]
```

### Scheduled Tasks (`backend/app/tasks/cleanup.py`)

| Task | Interval | Description |
|------|----------|-------------|
| `health_check_browsers` | 15 sec | Mark crashed browsers as ERROR |
| `cleanup_idle_browsers` | 60 sec | Transition idle → SLEEPING |
| `cleanup_expired_browsers` | 30 sec | Stop browsers past `expires_at` |
| `cleanup_old_stopped_browsers` | 1 hour | Delete old STOPPED/ERROR records |

### Features
- APScheduler-based async scheduling
- Automatic startup/shutdown with FastAPI lifespan
- Error isolation per task

---

## Phase 5: Horizontal Scaling - ⏸️ DEFERRED

### Planned Features
- Redis-based coordination
- Worker node registration
- Load balancing across nodes
- WebSocket routing to correct node

---

## Phase 6: Authentication & User Quotas - ⏸️ DEFERRED

### Planned Features
- Add `owner_id` to `BrowserInstance`
- Add `max_concurrent_browsers` to `User`
- Per-user quota enforcement
- Permission checks on all browser operations

---

## Project Structure

```
backend/app/
├── main.py                      # FastAPI app with lifespan
├── models.py                    # SQLModel database models
├── api/
│   ├── main.py                  # API router registration
│   ├── deps.py                  # Dependencies (auth, db session)
│   └── routes/
│       ├── browsers.py          # Browser CRUD endpoints
│       └── ws.py                # WebSocket endpoints
├── core/
│   ├── config.py                # Settings and configuration
│   └── db.py                    # Database engine
├── services/
│   ├── __init__.py
│   ├── browser_manager.py       # Playwright browser management
│   ├── ws_proxy.py              # CDP WebSocket proxy
│   └── scheduler.py             # Background task scheduler
├── tasks/
│   ├── __init__.py
│   └── cleanup.py               # Cleanup task implementations
└── alembic/versions/
    ├── e8c21de150b2_add_browser_instance_model.py
    └── 148987902d22_add_browser_process_fields.py

backend/tests/api/routes/
├── test_browsers.py             # 26 browser API tests
└── test_ws.py                   # 4 WebSocket tests
```

---

## Test Coverage

**30 tests passing** covering:
- Browser CRUD operations (create, list, get, update, delete)
- Quota enforcement
- Status-based restrictions
- Keepalive and restart functionality
- WebSocket connection handling

```bash
uv run pytest tests/api/routes/test_browsers.py tests/api/routes/test_ws.py -v
```

---

## Development Environment

### Stack
- **Backend**: FastAPI 0.114.2+, Python 3.10+
- **Database**: PostgreSQL 17
- **ORM**: SQLModel (SQLAlchemy-based)
- **Migrations**: Alembic
- **Browser Automation**: Playwright
- **Task Scheduling**: APScheduler
- **Package Manager**: `uv`
- **Testing**: pytest

### Dependencies
```toml
"playwright>=1.40.0"
"aiohttp>=3.9.0"
"apscheduler>=3.10.0"
```

### Quick Start

```bash
# Start database
docker compose up -d db

# Install dependencies
cd backend && uv sync

# Install Playwright browsers
uv run playwright install chromium

# Run migrations
uv run alembic upgrade head

# Start dev server
uv run fastapi dev app/main.py

# Run tests
uv run pytest tests/api/routes/test_browsers.py tests/api/routes/test_ws.py -v
```

### Example Usage

```bash
# Create browser (automatically provisions Chromium)
curl -X POST http://localhost:8000/api/v1/browsers/ \
  -H "Content-Type: application/json" \
  -d '{"idle_timeout_seconds": 300, "max_lifetime_seconds": 3600}'

# Response - browser is RUNNING with WebSocket URL
{
  "id": "b104a805-05fd-43ce-9564-25fdddbb8e2e",
  "status": "running",
  "websocket_url": "ws://127.0.0.1/devtools/browser/b104a805-...",
  "process_id": null,
  "cdp_port": null,
  "idle_timeout_seconds": 300,
  "max_lifetime_seconds": 3600,
  ...
}

# Connect via WebSocket
# ws://localhost:8000/api/v1/browsers/{id}/ws

# Keepalive (reset idle timeout)
curl -X POST http://localhost:8000/api/v1/browsers/{id}/keepalive

# Restart a stopped/error browser
curl -X POST http://localhost:8000/api/v1/browsers/{id}/restart

# Terminate browser
curl -X DELETE http://localhost:8000/api/v1/browsers/{id}
```

---

## Design Decisions

1. **No Authentication (Phase 6 deferred)**: Uses global concurrent browser quota instead of per-user limits
2. **Soft Delete**: DELETE endpoint sets status to STOPPED rather than removing from database
3. **Status-Based Lifecycle**: Browser can only be updated when PENDING or SLEEPING
4. **Keepalive Wakes Browsers**: Calling keepalive on SLEEPING browser transitions to RUNNING
5. **Background Cleanup**: Automatic idle/expiry enforcement via scheduled tasks
6. **Restart Capability**: Stopped/errored browsers can be restarted if not expired

---

## Important Notes

- Browsers are **actually running** - Chromium processes spawned via Playwright
- WebSocket connections proxy to real CDP endpoints
- Background tasks handle lifecycle (idle → sleeping, expiry → stopped)
- Global quota enforced (default: 10 concurrent browsers)
- All browsers visible to all clients (no auth/ownership yet)

---

Last Updated: 2026-01-22
Phases 1-4 Completed By: Claude (Opus 4.5)
