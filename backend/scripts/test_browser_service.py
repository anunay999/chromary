#!/usr/bin/env python3
# ruff: noqa: T201
"""
Sample script to test the Browser-as-a-Service API.

This script demonstrates:
1. Creating a browser instance via the REST API
2. Connecting to the browser using Playwright via the CDP endpoint
3. Running browser automation (navigate, screenshot, extract data)
4. Cleaning up (terminating the browser)

Prerequisites:
    - The backend server must be running: uv run fastapi dev app/main.py
    - Playwright must be installed: uv run playwright install chromium

Usage:
    cd backend
    uv run python scripts/test_browser_service.py
"""

import asyncio
import sys
from datetime import datetime
from pathlib import Path

import httpx
from playwright.async_api import async_playwright

# Configuration
API_BASE_URL = "http://localhost:8000/api/v1"

# Screenshots directory
SCREENSHOTS_DIR = Path("/tmp/browser_service_screenshots")


async def create_browser_instance() -> dict:
    """Create a new browser instance via the API."""
    print("📦 Creating browser instance...")

    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{API_BASE_URL}/browsers/",
            json={
                "idle_timeout_seconds": 300,  # 5 minutes
                "max_lifetime_seconds": 3600,  # 1 hour
                "browser_config": {
                    "viewport": {"width": 1280, "height": 720}
                }
            },
            timeout=30.0
        )

        if response.status_code != 201:
            print(f"❌ Failed to create browser: {response.status_code}")
            print(response.text)
            sys.exit(1)

        browser_data = response.json()
        status = browser_data['status']
        status_emoji = "✅" if status == "running" else "❌"
        print(f"{status_emoji} Browser created: {browser_data['id']}")
        print(f"   Status: {status}")
        print(f"   CDP Port: {browser_data.get('cdp_port', 'N/A')}")
        print(f"   WebSocket URL: {browser_data.get('websocket_url', 'N/A')}")
        if browser_data.get('error_message'):
            print(f"   ⚠️  Error: {browser_data['error_message']}")
        return browser_data


async def get_browser_status(browser_id: str) -> dict:
    """Get the current status of a browser instance."""
    async with httpx.AsyncClient() as client:
        response = await client.get(f"{API_BASE_URL}/browsers/{browser_id}")
        return response.json()


async def keepalive_browser(browser_id: str) -> dict:
    """Send keepalive to reset idle timeout."""
    async with httpx.AsyncClient() as client:
        response = await client.post(f"{API_BASE_URL}/browsers/{browser_id}/keepalive")
        return response.json()


async def terminate_browser(browser_id: str) -> None:
    """Terminate a browser instance."""
    print(f"\n🗑️  Terminating browser {browser_id[:8]}...")

    async with httpx.AsyncClient() as client:
        response = await client.delete(f"{API_BASE_URL}/browsers/{browser_id}")

        if response.status_code == 200:
            print("✅ Browser terminated")
        else:
            print(f"⚠️  Failed to terminate: {response.status_code}")


async def save_screenshot(page, name: str) -> str:
    """Save a screenshot and return the path."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{timestamp}_{name}.png"
    filepath = SCREENSHOTS_DIR / filename
    await page.screenshot(path=str(filepath))
    return str(filepath)


async def run_browser_automation(browser_data: dict) -> None:
    """Connect to the browser via CDP and run automation tasks."""
    cdp_port = browser_data.get("cdp_port")
    websocket_url = browser_data.get("websocket_url")

    if not cdp_port:
        print("❌ No CDP port available. Cannot connect to browser.")
        return

    # The CDP endpoint URL
    cdp_url = f"http://127.0.0.1:{cdp_port}"
    print("\n🌐 Connecting to browser via CDP...")
    print(f"   CDP URL: {cdp_url}")
    print(f"   WebSocket: {websocket_url}")

    # Create screenshots directory
    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    print(f"📁 Screenshots will be saved to: {SCREENSHOTS_DIR}")

    async with async_playwright() as p:
        try:
            # Connect to the browser's CDP endpoint
            browser = await p.chromium.connect_over_cdp(cdp_url)
            print("✅ Connected to browser via CDP!")

            # Get the default context or create a new one
            contexts = browser.contexts
            if contexts:
                context = contexts[0]
            else:
                context = await browser.new_context(
                    viewport={"width": 1280, "height": 720}
                )

            # Create a new page
            page = await context.new_page()
            print("✅ New page created")

            # ============================================
            # Demo 1: Navigate to example.com
            # ============================================
            print("\n" + "=" * 50)
            print("🔗 Demo 1: Navigate to example.com")
            print("=" * 50)

            await page.goto("https://example.com")
            title = await page.title()
            print(f"   Title: {title}")

            screenshot_path = await save_screenshot(page, "01_example_com")
            print(f"   📸 Screenshot: {screenshot_path}")

            # Extract content
            heading = await page.locator("h1").text_content()
            print(f"   H1: {heading}")

            # ============================================
            # Demo 2: Navigate to Hacker News
            # ============================================
            print("\n" + "=" * 50)
            print("🔗 Demo 2: Navigate to Hacker News")
            print("=" * 50)

            await page.goto("https://news.ycombinator.com")
            title = await page.title()
            print(f"   Title: {title}")

            screenshot_path = await save_screenshot(page, "02_hacker_news")
            print(f"   📸 Screenshot: {screenshot_path}")

            # Extract top 5 story titles
            stories = await page.locator(".titleline > a").all()
            print("   Top 5 Stories:")
            for i, story in enumerate(stories[:5], 1):
                story_title = await story.text_content()
                print(f"      {i}. {story_title[:60]}...")

            # ============================================
            # Demo 3: Search on DuckDuckGo
            # ============================================
            print("\n" + "=" * 50)
            print("🔗 Demo 3: Search on DuckDuckGo")
            print("=" * 50)

            await page.goto("https://duckduckgo.com")
            screenshot_path = await save_screenshot(page, "03_duckduckgo_home")
            print(f"   📸 Screenshot: {screenshot_path}")

            # Type search query
            await page.fill('input[name="q"]', "browser automation playwright")
            screenshot_path = await save_screenshot(page, "04_duckduckgo_typed")
            print(f"   📸 Screenshot (after typing): {screenshot_path}")

            # Submit search
            await page.press('input[name="q"]', "Enter")
            await page.wait_for_load_state("networkidle")

            screenshot_path = await save_screenshot(page, "05_duckduckgo_results")
            print(f"   📸 Screenshot (search results): {screenshot_path}")

            # ============================================
            # Demo 4: Fill a form on httpbin
            # ============================================
            print("\n" + "=" * 50)
            print("🔗 Demo 4: Fill form on httpbin")
            print("=" * 50)

            await page.goto("https://httpbin.org/forms/post")
            screenshot_path = await save_screenshot(page, "06_httpbin_form_empty")
            print(f"   📸 Screenshot (empty form): {screenshot_path}")

            # Fill the form
            await page.fill('input[name="custname"]', "Test User")
            await page.fill('input[name="custtel"]', "123-456-7890")
            await page.fill('input[name="custemail"]', "test@example.com")
            await page.fill('textarea[name="comments"]', "This is an automated test!")

            # Select pizza size
            await page.check('input[value="medium"]')

            # Select toppings
            await page.check('input[value="cheese"]')
            await page.check('input[value="mushroom"]')

            screenshot_path = await save_screenshot(page, "07_httpbin_form_filled")
            print(f"   📸 Screenshot (filled form): {screenshot_path}")
            print("   ✅ Form filled successfully!")

            # ============================================
            # Demo 5: Execute JavaScript
            # ============================================
            print("\n" + "=" * 50)
            print("⚡ Demo 5: Execute JavaScript")
            print("=" * 50)

            user_agent = await page.evaluate("() => window.navigator.userAgent")
            print(f"   User Agent: {user_agent[:70]}...")

            screen_info = await page.evaluate("""() => {
                return {
                    width: window.innerWidth,
                    height: window.innerHeight,
                    devicePixelRatio: window.devicePixelRatio
                }
            }""")
            print(f"   Window: {screen_info['width']}x{screen_info['height']}")
            print(f"   Device Pixel Ratio: {screen_info['devicePixelRatio']}")

            # ============================================
            # Demo 6: Take full-page screenshot
            # ============================================
            print("\n" + "=" * 50)
            print("📸 Demo 6: Full-page screenshot")
            print("=" * 50)

            await page.goto("https://en.wikipedia.org/wiki/Web_browser")
            await page.wait_for_load_state("networkidle")

            screenshot_path = SCREENSHOTS_DIR / "08_wikipedia_fullpage.png"
            await page.screenshot(path=str(screenshot_path), full_page=True)
            print(f"   📸 Full-page screenshot: {screenshot_path}")

            # Close the page
            await page.close()

            print("\n" + "=" * 50)
            print("✅ All automation demos completed!")
            print("=" * 50)

            # List all screenshots
            print(f"\n📁 Screenshots saved to: {SCREENSHOTS_DIR}")
            screenshots = sorted(SCREENSHOTS_DIR.glob("*.png"))
            for ss in screenshots:
                size_kb = ss.stat().st_size / 1024
                print(f"   - {ss.name} ({size_kb:.1f} KB)")

        except Exception as e:
            print(f"❌ Automation error: {e}")
            raise


async def list_all_browsers() -> None:
    """List all browser instances."""
    print("\n📋 Listing all browser instances...")

    async with httpx.AsyncClient() as client:
        response = await client.get(f"{API_BASE_URL}/browsers/")
        data = response.json()

        print(f"   Total browsers: {data['count']}")
        for browser in data['data']:
            status_emoji = {
                "running": "🟢",
                "sleeping": "😴",
                "stopped": "🔴",
                "error": "❌",
                "pending": "⏳"
            }.get(browser['status'], "❓")
            print(f"   {status_emoji} {browser['id'][:8]}... | {browser['status']} | port: {browser.get('cdp_port', 'N/A')}")


async def main() -> None:
    """Main function to demonstrate the browser service."""
    print("=" * 60)
    print("🚀 Browser-as-a-Service Demo")
    print("   Using real CDP connection to remote browser")
    print("=" * 60)

    browser_data = None

    try:
        # Step 1: Create a browser instance
        browser_data = await create_browser_instance()
        browser_id = browser_data["id"]

        # Step 2: Check status
        print("\n📊 Checking browser status...")
        status = await get_browser_status(browser_id)
        print(f"   Status: {status['status']}")
        print(f"   CDP Port: {status.get('cdp_port', 'N/A')}")

        # Step 3: Run browser automation using CDP (only if running)
        if browser_data.get('status') == 'running':
            await run_browser_automation(browser_data)
        else:
            print("\n⚠️  Skipping automation - browser is not running")
            print(f"   Status: {browser_data.get('status')}")
            print(f"   Error: {browser_data.get('error_message', 'Unknown')}")

        # Step 4: Send keepalive (only if browser is running)
        if browser_data.get('status') == 'running':
            print("\n💓 Sending keepalive...")
            updated = await keepalive_browser(browser_id)
            print(f"   Updated last_activity_at: {updated.get('last_activity_at', 'N/A')}")

        # Step 5: List all browsers
        await list_all_browsers()

    except httpx.ConnectError:
        print("\n❌ Error: Could not connect to the API server.")
        print("   Make sure the backend is running:")
        print("   cd backend && uv run fastapi dev app/main.py")
        sys.exit(1)

    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()

    finally:
        # Step 6: Cleanup - terminate the browser
        if browser_data:
            print("\n" + "-" * 60)
            await terminate_browser(browser_data["id"])

    print("\n" + "=" * 60)
    print("✨ Demo completed!")
    print(f"📁 Check screenshots in: {SCREENSHOTS_DIR}")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
