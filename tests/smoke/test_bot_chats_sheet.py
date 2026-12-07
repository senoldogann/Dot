"""A bot's chats behind the Chats segment of a phone's capsule (item 2722), on a daemon served for real, in WebKit: a
chat of Dot with another chat of Dot that waits for an approval has a Chats segment that says one chat wants a look,
opens a sheet listing both chats (the one that waits first, with its state, the open one marked) with Dot's face and
name on each row, and a tap on the other chat's row shows that chat in place. A computer's window draws no capsule.

No network and no model service is used: the scripted model plays the runs (``dock_scenario.py``)."""

import re
from typing import Literal

import pytest
import pytest_asyncio
from dock_scenario import Scene, read_login, scene
from playwright.async_api import Browser, BrowserContext, Locator, Page, async_playwright, expect

from dotagent.evals.runner import SCRIPTED_MODEL
from dotagent.server import UI_SOURCE
from dotagent.server.links import ui_url
from dotagent.store.models import RunRecord

pytestmark = [pytest.mark.browser, pytest.mark.asyncio(loop_scope="module")]

OTHER_GOAL: str = "Then answer the second chat"


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def login_env() -> dict[str, str]:
    return await read_login()


async def _page(browser: Browser, sc: Scene, run: RunRecord, width: int, scheme: Literal["light", "dark"]) -> Page:
    phone: bool = width <= 720
    context: BrowserContext = await browser.new_context(
        viewport={"width": width, "height": 844 if phone else 900},
        color_scheme=scheme,
        reduced_motion="reduce",
        has_touch=phone,
        is_mobile=phone,
    )
    page: Page = await context.new_page()
    await page.goto(ui_url("127.0.0.1", sc.port, sc.token))
    await page.goto(f"{sc.address}/#/runs/{run.id}")
    await expect(page.locator(".dock .composer").last).to_be_visible()
    return page


async def test_the_chats_segment_lists_the_bots_chats_and_a_row_shows_its_chat_in_place(
    login_env: dict[str, str],
) -> None:
    # The scene's chat asks for an approval and stays at it; the second chat of Dot is a run that finishes.
    async with scene(login_env, "ask") as sc, async_playwright() as playwright:
        waits: RunRecord = sc.run
        other: RunRecord = await sc.manager.start(
            OTHER_GOAL, "task", SCRIPTED_MODEL, None, UI_SOURCE, None, None, "standard", None, "ask", False, ()
        )
        await sc.manager.wait(other.id)
        browser: Browser = await playwright.webkit.launch(headless=True)
        try:
            page: Page = await _page(browser, sc, other, 390, "light")
            segment: Locator = page.locator('[data-segment="chats"]')
            # The other chat waits for the owner: the segment says that one chat wants a look.
            await expect(segment).to_have_attribute("aria-label", "Chats, 1 at work or unread")
            box = await segment.bounding_box()
            assert box is not None and box["height"] >= 44, "a finger tall"
            await segment.click()
            sheet: Locator = page.locator(".dock-sheet:not([hidden])")
            await expect(sheet).to_have_count(1)
            await expect(sheet.locator(".dock-sheet-title")).to_have_text("Chats")
            rows: Locator = sheet.locator(".dock-chat")
            await expect(rows).to_have_count(2)
            # The chat that waits for you stands first, with its state; the open chat is marked and says none.
            await expect(rows.nth(0)).to_have_attribute("data-chat", waits.thread_id)
            await expect(rows.nth(0)).to_have_attribute("data-stand", "needs")
            await expect(rows.nth(0)).to_have_attribute("aria-label", re.compile(r", Waits for you$"))
            await expect(rows.nth(1)).to_have_attribute("data-chat", other.thread_id)
            await expect(rows.nth(1)).to_have_attribute("aria-current", "true")
            await expect(rows.nth(0).locator(".avatar")).to_have_count(1)
            await expect(rows.nth(0).locator(".dock-chat-line")).to_contain_text("Waits for you")
            # A tap on the other chat's row shows that chat, in place.
            await rows.nth(0).click()
            await expect(page).to_have_url(re.compile(rf"#/runs/{waits.id}$"))
            await expect(page.locator(".dock-sheet:not([hidden])")).to_have_count(0)
            # There, the chat that was open is the other one, and it is a tap away.
            await page.locator('[data-segment="chats"]').click()
            await expect(page.locator(".dock-chat[aria-current=true]")).to_have_attribute("data-chat", waits.thread_id)
            await expect(page.locator(".dock-chat").nth(1)).to_have_attribute("data-chat", other.thread_id)
            await page.context.close()
            # A computer's window keeps the sidebar of chats and draws no capsule.
            wide: Page = await _page(browser, sc, other, 1100, "light")
            await expect(wide.locator('[data-segment="chats"]')).to_be_hidden()
            await wide.context.close()
        finally:
            await browser.close()
