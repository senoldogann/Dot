"""One type scale for the chat, the sidebar and the details panel, and a size and a family each of the last two can be
given (the owner's ask of 2026-12-07).

The same role has the same computed size wherever it is drawn: a section's label, the first line of a row, the line
under it, and the words of a message and the box they are typed in. The Sidebar and Details panel settings of Settings ›
Appearance change what the page computes in their area alone, and are there after a reload. Served by a real server
over runs and schedules seeded in a real store, in Chrome.
"""

from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from panel_seed import open_page, runtime_in, seed, serve
from playwright.async_api import Page, async_playwright, expect

from dotagent.runtime import Runtime

pytestmark = [pytest.mark.browser, pytest.mark.asyncio(loop_scope="module")]

# The computed font size of the first visible node of each selector, in pixels.
_SIZES: str = """(selectors) => Object.fromEntries(selectors.map((selector) => {
  const node = [...document.querySelectorAll(selector)].find((candidate) => candidate.offsetParent !== null);
  return [selector, node === undefined ? null : getComputedStyle(node).fontSize];
}))"""
_FAMILY: str = "(selector) => getComputedStyle(document.querySelector(selector)).fontFamily"


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def runtime(tmp_path_factory: pytest.TempPathFactory) -> AsyncIterator[Runtime]:
    async for built in runtime_in(tmp_path_factory):
        yield built


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def address(runtime: Runtime) -> AsyncIterator[str]:
    async for served in serve(runtime):
        yield served


async def _sizes(page: Page, *selectors: str) -> dict[str, str | None]:
    sizes: dict[str, str | None] = await page.evaluate(_SIZES, list(selectors))
    return sizes


async def _family(page: Page, selector: str) -> str:
    family: str = await page.evaluate(_FAMILY, selector)
    return family


async def test_the_same_role_is_the_same_size_in_the_chat_the_sidebar_and_the_details_panel(
    runtime: Runtime, address: str
) -> None:
    run = await seed(runtime)
    # The sidebar draws a section's label only over what is pinned, what works and a channel's chats (item 2763): the
    # chat is pinned, so that the label this test reads is there.
    await runtime.store.pin_thread(run.thread_id, True)
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        try:
            page: Page = await open_page(browser, address, run.id, 1440, 900, "light", False)
            await expect(page.locator(".side-label", has_text="Pinned")).to_be_visible()
            await page.get_by_role("button", name="Task details").click()
            await expect(page.locator(".inspector")).to_be_visible()
            for part in (".lineage-title", ".lineage-age", ".automation-title", ".automation-line"):
                await expect(page.locator(f".inspector {part}:visible").first).to_be_visible()
            seen: dict[str, str | None] = await _sizes(
                page,
                ".prose p",
                ".composer textarea",
                ".side-run-goal",
                ".inspector .lineage-title",
                ".inspector .automation-title",
                ".side-label",
                ".inspector .panel-section-title",
                ".side-agent",
                ".inspector .lineage-age",
                ".inspector .automation-line",
            )
            # The words of the chat: what is read and what is typed are one size (the phone's own 16).
            assert seen[".prose p"] == "16px", seen
            assert seen[".composer textarea"] == seen[".prose p"], seen
            # ... on a line of 1.6 (item 2920).
            leading: float = await page.evaluate(
                "() => parseFloat(getComputedStyle(document.querySelector('.prose p')).lineHeight)"
            )
            assert leading == 25.6, leading
            # The title of a row of the sidebar is --text-lg (16 px, the owner's ask of 2026-12-08); the first line of a
            # row of the details panel stays --text-sm.
            assert seen[".side-run-goal"] == "16px", seen
            assert seen[".inspector .lineage-title"] == "13px", seen
            assert seen[".inspector .automation-title"] == seen[".inspector .lineage-title"], seen
            # A section's label, and a row's agent name and the lines of the panel: --text-xs.
            assert seen[".side-label"] == "12px", seen
            assert seen[".inspector .panel-section-title"] == seen[".side-label"], seen
            assert seen[".side-agent"] == "12px", seen
            assert seen[".inspector .lineage-age"] == seen[".side-agent"], seen
            assert seen[".inspector .automation-line"] == seen[".side-agent"], seen
        finally:
            await browser.close()


async def test_the_sidebar_and_the_details_panel_take_a_size_and_a_family_of_their_own_and_keep_them(
    runtime: Runtime, address: str
) -> None:
    run = await seed(runtime)
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        try:
            page: Page = await open_page(browser, address, run.id, 1440, 900, "light", False)
            await page.get_by_role("button", name="Task details").click()
            await expect(page.locator(".inspector .lineage-title:visible").first).to_be_visible()
            row: str = ".inspector .lineage-title"
            before: dict[str, str | None] = await _sizes(page, ".side-run-goal", row, ".prose p")
            assert (before[".side-run-goal"], before[row]) == ("16px", "13px"), before
            assert (await _family(page, ".sidebar")).startswith("system-ui")

            await page.goto(f"{address}/#/settings/appearance")
            await page.get_by_role("slider", name="Sidebar size").fill("17")
            await page.get_by_role("combobox", name="Sidebar font").select_option("serif")
            await page.get_by_role("slider", name="Details panel size").fill("12")
            await page.get_by_role("combobox", name="Details panel font").select_option("geist-mono")
            # The sidebar is on the page beside the settings: its body is the size picked and its family the one picked.
            assert (await _sizes(page, ".sidebar"))[".sidebar"] == "17px"
            assert (await _family(page, ".sidebar")).startswith("ui-serif")
            # The line shown under each setting is drawn in it.
            assert (await _sizes(page, ".type-preview[data-preview='details']"))[
                ".type-preview[data-preview='details']"
            ] == "12px"
            assert (await _family(page, ".type-preview[data-preview='details']")).startswith('"Geist Mono"')
            # Nothing outside the two areas moved.
            assert (await _sizes(page, ".type-preview[data-preview='interface']"))[
                ".type-preview[data-preview='interface']"
            ] == "14px"

            # Kept in this browser, and there again after a reload, on the run's page with its panel open.
            await page.goto(f"{address}/#/runs/{run.id}")
            await page.reload()
            await expect(page.locator(".prose a.msg-link").first).to_be_visible()
            # The panel stays open across a reload; open it only if it is not.
            if not await page.locator(".inspector").is_visible():
                await page.get_by_role("button", name="Task details").click()
            await expect(page.locator(".inspector .lineage-title:visible").first).to_be_visible()
            after: dict[str, str | None] = await _sizes(page, ".side-run-goal", row, ".prose p")
            # 16 px (the sidebar's title) and 13 px (the panel's row) at the interface's 14 scale with the areas' 17
            # and 12 (a browser computes four decimals).
            assert after[".side-run-goal"] == f"{round(16 * 17 / 14, 4)}px", after
            assert after[row] == f"{round(13 * 12 / 14, 4)}px", after
            assert after[".prose p"] == before[".prose p"], after
            assert (await _family(page, ".sidebar")).startswith("ui-serif")
            assert (await _family(page, ".inspector")).startswith('"Geist Mono"')
            kept: dict[str, str | None] = await page.evaluate(
                "() => Object.fromEntries(['dot.sizeSidebar', 'dot.fontSidebar', 'dot.sizeDetails', 'dot.fontDetails']"
                ".map((key) => [key, localStorage.getItem(key)]))"
            )
            assert kept == {
                "dot.sizeSidebar": "17",
                "dot.fontSidebar": "serif",
                "dot.sizeDetails": "12",
                "dot.fontDetails": "geist-mono",
            }

            # Set back to its default, nothing of it is kept and the page is as it was.
            await page.goto(f"{address}/#/settings/appearance")
            await page.get_by_role("slider", name="Sidebar size").fill("14")
            await page.get_by_role("combobox", name="Sidebar font").select_option("")
            await page.get_by_role("slider", name="Details panel size").fill("14")
            await page.get_by_role("combobox", name="Details panel font").select_option("")
            cleared: list[str | None] = await page.evaluate(
                "() => ['dot.sizeSidebar', 'dot.fontSidebar', 'dot.sizeDetails', 'dot.fontDetails']"
                ".map((key) => localStorage.getItem(key))"
            )
            assert cleared == [None, None, None, None]
            assert (await _sizes(page, ".sidebar"))[".sidebar"] == "14px"
        finally:
            await browser.close()
