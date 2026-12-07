"""The Mac at a glance (item 2834), the last section of the run's side panel: three rows (CPU, Memory, Disk), each a
label, a thin bar and its value; read every five seconds only while the rows can be seen: no read while the panel is
shut, none while the page is hidden or the section is folded, and one at once when they come back. The daemon's answer
is a fixed one (``tests/smoke/test_mac_stats.py`` and the unit test read the real route). Served by a real server over
a run seeded in a real store."""

import asyncio
import json
import time
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from panel_seed import open_page, runtime_in, seed, serve
from playwright.async_api import Browser, Locator, Page, Route, async_playwright, expect

from dotagent.runtime import Runtime
from dotagent.store.models import RunRecord

pytestmark = [pytest.mark.browser, pytest.mark.asyncio(loop_scope="module")]

_GIB: int = 1024**3
_GB: int = 1000**3
_STATS: dict[str, object] = {
    "cpu_percent": 41.6,
    "memory_used_bytes": round(10.3 * _GIB),
    "memory_total_bytes": 16 * _GIB,
    "disk_free_bytes": round(67.7 * _GB),
    "disk_total_bytes": 500 * _GB,
    "volume": "Macintosh HD",
}
# A little more than the page's five seconds between two reads.
_POLL_WAIT_MS: int = 6000
_HIDE: str = """() => {
  Object.defineProperty(document, 'visibilityState', { get: () => 'hidden', configurable: true });
  document.dispatchEvent(new Event('visibilitychange'));
}"""
_SHOW: str = """() => {
  Object.defineProperty(document, 'visibilityState', { get: () => 'visible', configurable: true });
  document.dispatchEvent(new Event('visibilitychange'));
}"""


async def _more_than(reads: list[str], count: int, seconds: float) -> None:
    """Wait until the page has read the stats more than ``count`` times, at most ``seconds``."""
    deadline: float = time.monotonic() + seconds
    while len(reads) <= count:
        assert time.monotonic() < deadline, f"no read after {seconds} s: {reads}"
        await asyncio.sleep(0.1)


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def runtime(tmp_path_factory: pytest.TempPathFactory) -> AsyncIterator[Runtime]:
    async for built in runtime_in(tmp_path_factory):
        yield built


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def address(runtime: Runtime) -> AsyncIterator[str]:
    async for served in serve(runtime):
        yield served


async def test_the_card_shows_three_rows_and_reads_only_while_it_can_be_seen(runtime: Runtime, address: str) -> None:
    run: RunRecord = await seed(runtime)
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(headless=True)
        try:
            page: Page = await open_page(browser, address, run.id, 1440, 900, "light", False)
            reads: list[str] = []
            page.on(
                "request", lambda request: reads.append(request.url) if "/api/system/stats" in request.url else None
            )

            async def answer(route: Route) -> None:
                await route.fulfill(status=200, content_type="application/json", body=json.dumps(_STATS))

            await page.route("**/api/system/stats", answer)
            # The panel is shut: nothing is read for it.
            await page.wait_for_timeout(1000)
            assert reads == [], reads
            await page.get_by_role("button", name="Task details").click()
            panel: Locator = page.locator(".inspector")
            card: Locator = panel.locator("[data-section='macStats']")
            await card.scroll_into_view_if_needed()
            # Three rows, each with its label and its value, the bars filled as far as the values say.
            rows: Locator = card.locator(".mac-stat")
            await expect(rows).to_have_count(3)
            await expect(rows.nth(0).locator(".mac-stat-label")).to_have_text("CPU")
            await expect(rows.nth(0).locator(".mac-stat-value")).to_have_text("42%")
            await expect(rows.nth(1).locator(".mac-stat-label")).to_have_text("Memory")
            await expect(rows.nth(1).locator(".mac-stat-value")).to_have_text("10.3 GB / 16.0 GB")
            await expect(rows.nth(2).locator(".mac-stat-label")).to_have_text("Disk")
            await expect(rows.nth(2).locator(".mac-stat-value")).to_have_text("67.7 GB free")
            await expect(rows.nth(0).locator(".mac-stat-fill")).to_have_attribute("style", "width: 41.6%;")
            # A screen reader reads each row as one meter with its values.
            await expect(card.get_by_role("meter", name="CPU")).to_have_attribute(
                "aria-valuetext", "CPU, 42 percent in use"
            )
            await expect(card.get_by_role("meter", name="Memory")).to_have_attribute(
                "aria-valuetext", "Memory, 10.3 GB of 16.0 GB in use"
            )
            await expect(card.get_by_role("meter", name="Disk")).to_have_attribute(
                "aria-valuetext", "Disk Macintosh HD, 67.7 GB free of 500.0 GB"
            )
            # It is the panel's last section, and folds like the others.
            titles: list[str] = await page.evaluate(
                "() => [...document.querySelectorAll('.inspector-group:not([hidden]) .panel-section-title')]"
                ".filter((node) => node.checkVisibility()).map((node) => node.textContent.trim())"
            )
            assert titles[-1] == "Mac at a glance", titles
            # It goes on reading while the page is in front.
            await _more_than(reads, 1, 9)
            # Hidden page: no more reads, even after the time of one.
            await page.evaluate(_HIDE)
            settled: int = len(reads)
            await page.wait_for_timeout(_POLL_WAIT_MS)
            assert len(reads) == settled, (settled, reads)
            # In front again: one read at once.
            await page.evaluate(_SHOW)
            await _more_than(reads, settled, 3)
            # Folded: none, and none either after the time of one; unfolded, one at once.
            toggle: Locator = card.get_by_role("button", name="Mac at a glance", exact=True)
            await toggle.click()
            await expect(toggle).to_have_attribute("aria-expanded", "false")
            await page.wait_for_timeout(300)
            folded: int = len(reads)
            await page.wait_for_timeout(_POLL_WAIT_MS)
            assert len(reads) == folded, (folded, reads)
            await toggle.click()
            await _more_than(reads, folded, 3)
            await page.close()
        finally:
            await browser.close()
