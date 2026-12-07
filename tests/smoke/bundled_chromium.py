"""The program a test that starts a Chrome of its own runs (item 2774): Playwright's bundled Chromium, never the owner's
Google Chrome. While any process of that app runs, macOS takes it for running, and a click on its Dock icon shows
nothing. The full Chromium (``uv run playwright install chromium``), not the headless shell, as these tests give it a
profile, a debugging port and ``--headless=new`` as a Chrome would be given them."""

from pathlib import Path

import pytest
from playwright.async_api import async_playwright

_found: Path | None = None


async def bundled_chromium_program() -> Path:
    """The full Chromium Playwright installed; the test is skipped where it is not."""
    global _found
    if _found is None:
        async with async_playwright() as playwright:
            _found = Path(playwright.chromium.executable_path)
    if not _found.exists():
        pytest.skip(f"Playwright's Chromium is not installed ({_found}): uv run playwright install chromium")
    return _found
