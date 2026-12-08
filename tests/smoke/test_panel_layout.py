"""The run's side panel as an inspector (items 1345 and 2173).

The panel stays closed until it is asked for; it is one card whose head stays where it is and whose sections scroll
under it, a hairline between two and each titled by a quiet label; it is a column beside the conversation and a sheet
on a phone, light and dark, and keeps every part it had (the Lineage with its subagents, the Automations with a
pencil, a play and a switch). Served by a real server over
runs and schedules seeded in a real store, in Chrome and in WebKit.
"""

import json
import re
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import pytest_asyncio
from panel_seed import LOOKS, NONE, computed, open_page, runtime_in, seed, serve
from playwright.async_api import Browser, Locator, Page, async_playwright, expect

from dotagent.runtime import Runtime
from dotagent.store.models import RunRecord

pytestmark = [pytest.mark.browser, pytest.mark.asyncio(loop_scope="module")]


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def runtime(tmp_path_factory: pytest.TempPathFactory) -> AsyncIterator[Runtime]:
    async for built in runtime_in(tmp_path_factory):
        yield built


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def address(runtime: Runtime) -> AsyncIterator[str]:
    async for served in serve(runtime):
        yield served


async def test_the_panel_is_closed_by_default_and_opens_as_one_card_of_sections_under_a_head_that_stays(
    runtime: Runtime, address: str, tmp_path: Path
) -> None:
    run: RunRecord = await seed(runtime)
    async with async_playwright() as playwright:
        for index, (engine, width, height, scheme) in enumerate(LOOKS):
            touch: bool = engine == "webkit"
            browser: Browser = await getattr(playwright, engine).launch(headless=True)
            try:
                page: Page = await open_page(browser, address, run.id, width, height, scheme, touch)
                panel: Locator = page.locator(".inspector")
                # Closed until it is asked for.
                await expect(panel).to_be_hidden()
                await page.get_by_role("button", name="Task details").click()
                await expect(panel).to_be_visible()
                # The head (grabber, name, checklist, close) and the body that scrolls are two parts of one column.
                assert await panel.evaluate("(el) => [...el.children].map((child) => child.classList[0])") == [
                    "inspector-head",
                    "inspector-body",
                ]
                # One card of sections, no tabs (item 2173): each section on the card's ground under a hairline, and a
                # section's head a quiet label, not a band of its own.
                await expect(panel.get_by_role("tab")).to_have_count(0)
                card: dict[str, str] = await computed(panel, "background-color")
                group: dict[str, str] = await computed(
                    panel.locator(".inspector-group:visible").first, "background-color", "border-top-width"
                )
                assert group["border-top-width"] == "1px", group
                assert group["background-color"] == card["background-color"], (group, card)
                heads: Locator = panel.locator(".inspector-group > .panel-section > .panel-section-head:visible")
                assert await heads.count() >= 3
                head_look: dict[str, str] = await computed(heads.first, "position", "background-color")
                assert head_look == {"position": "static", "background-color": NONE}, head_look
                # Every part it had is there: the Lineage with its subagents, the Automations with their controls.
                await expect(panel.locator(".inspector-list .lineage-row")).not_to_have_count(0)
                row: Locator = panel.locator(".automation-row").first
                await expect(row.locator("a.automation-edit")).to_be_visible()
                await expect(row.get_by_role("button", name="Run check the build now")).to_be_visible()
                await expect(row.locator(".automation-switch")).to_have_attribute("aria-checked", "true")
                # The sections scroll under the head, which stays where it is.
                head_top: float = await panel.locator(".inspector-head").evaluate(
                    "(el) => el.getBoundingClientRect().top"
                )
                await panel.locator(".inspector-group > .panel-section > .panel-section-body:visible").first.evaluate(
                    "(el) => { const g = document.createElement('div'); g.style.height = '1600px'; el.append(g); }"
                )
                scroller: Locator = panel.locator(".inspector-body")
                assert await scroller.evaluate("(el) => el.scrollHeight > el.clientHeight")
                await scroller.evaluate("(el) => { el.scrollTop = 400; }")
                assert await scroller.evaluate("(el) => el.scrollTop") > 0
                assert (
                    await panel.locator(".inspector-head").evaluate("(el) => el.getBoundingClientRect().top")
                ) == head_top
                box = await panel.bounding_box()
                assert box is not None, "the panel has a box"
                if touch:
                    # A sheet over the foot of what is seen, as wide as the screen.
                    assert box["width"] == width and box["y"] + box["height"] <= height + 1, box
                    assert box["height"] >= 0.7 * height, box
                else:
                    # A column beside the conversation, inside the window.
                    assert box["x"] + box["width"] <= width and box["width"] >= 280, box
                await page.screenshot(path=str(tmp_path / f"panel-{index}.png"))
                await page.close()
            finally:
                await browser.close()


async def test_a_section_the_viewer_hid_reads_nothing_until_it_is_shown_again(runtime: Runtime, address: str) -> None:
    """Item 2173: with the Automations, More and Changes hidden, the panel asks for no automations, no cost and no
    coding worktree; the Automations shown again are read at once."""
    run: RunRecord = await seed(runtime)
    hidden: str = json.dumps([{"id": section, "shown": False} for section in ("automations", "more", "changes")])
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(headless=True)
        try:
            page: Page = await open_page(browser, address, run.id, 1440, 900, "light", False)
            await page.evaluate("(kept) => localStorage.setItem('dot.panelSections', kept)", hidden)
            asked: list[str] = []
            page.on("request", lambda request: asked.append(request.url))
            await page.reload()
            await page.get_by_role("button", name="Task details").click()
            panel: Locator = page.locator(".inspector")
            await expect(panel.locator("[data-section='lineage'] .lineage-row").first).to_be_visible()
            await expect(panel.locator("[data-section='automations']")).to_be_hidden()
            # The page has read what it shows (the Lineage's helpers) and nothing of the hidden sections.
            # The page keeps its event stream open, so it is never idle: a moment for any read the page would make.
            await page.wait_for_timeout(1500)
            assert any("/helpers" in url for url in asked), asked
            # The run's cost is `/runs/<id>/stats`; the Mac's own `/api/system/stats` is read for the section of the
            # Mac's load (item 2834), which this test leaves shown.
            assert not any(re.search(r"/runs/[^/?]+/stats", url) for url in asked), ("/runs/*/stats", asked)
            assert not any("/coding-work" in url for url in asked), ("/coding-work", asked)
            assert not [url for url in asked if "/api/threads/" in url and "/automations" in url], asked
            # Shown again from the checklist, the Automations are read at once.
            await panel.get_by_role("button", name="Show in details").click()
            async with page.expect_request("**/api/threads/*/automations*"):
                await (
                    page.get_by_role("menu", name="Show in details")
                    .get_by_role("menuitemcheckbox", name="Automations")
                    .click()
                )
            await expect(panel.locator("[data-section='automations'] .automation-row")).not_to_have_count(0)
            await page.close()
        finally:
            await browser.close()
