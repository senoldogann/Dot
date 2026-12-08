"""Every row of the sidebar's list wears its face at one size and stands as tall as the others (the owner's ask of
2026-12-08, item 2878): a bot's row, a chat's row of that bot and a chat's row of Dot's own looked unlike, a bot's one
line of a name shorter than a chat's two. The rows are settled cards (the owner's second ask of that day, item 2905):
a 24 px face, 12 px above and below the words and 14 px at the sides, the chat's title 16 px and in the regular
weight, the time at the right, and a chat titled with its bot's name shows the name once. Served by a real server
over a bot and chats in a real store, in Chrome, wide and on a phone's width."""

from collections.abc import AsyncIterator
from typing import Literal

import pytest
import pytest_asyncio
from panel_seed import TOKEN, runtime_in, serve
from playwright.async_api import Browser, Locator, Page, async_playwright, expect

from dotagent.evals.runner import SCRIPTED_MODEL
from dotagent.runtime import Runtime
from dotagent.server.links import ui_url
from dotagent.store.models import AgentRecord, RunRecord, ThreadRecord

pytestmark = [pytest.mark.browser, pytest.mark.asyncio(loop_scope="module")]

# What a box may differ by between two rows: the browser rounds each to a fraction of a pixel.
_TOLERANCE_PX: float = 1.0
# The face of every row, and the room a card leaves round its words: 12 px above and below, 14 px at the sides (a touch
# screen's chat row keeps its right side wider, for the button of its menu, so there it is held to at least 14).
_FACE_PX: float = 24.0
_ROOM: tuple[str, str, str] = ("12px", "12px", "14px")
_WIDE_PX: int = 860
_CARD: str = """(row) => {
    const look = getComputedStyle(row);
    return {
        top: look.paddingTop, right: look.paddingRight, bottom: look.paddingBottom, left: look.paddingLeft,
        border: look.borderTopWidth, radius: look.borderTopLeftRadius,
    };
}"""
_TITLE: str = "(title) => { const look = getComputedStyle(title); return [look.fontSize, look.fontWeight]; }"


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def runtime(tmp_path_factory: pytest.TempPathFactory) -> AsyncIterator[Runtime]:
    async for built in runtime_in(tmp_path_factory):
        yield built


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def address(runtime: Runtime) -> AsyncIterator[str]:
    async for served in serve(runtime):
        yield served


async def _seen_chat(runtime: Runtime, title: str, agent_id: str | None) -> None:
    """A chat whose one run ended with no words and that the owner has seen: its row has no last line and no dot."""
    thread: ThreadRecord = await runtime.store.create_thread(title, "test")
    run: RunRecord = await runtime.store.create_run(
        thread.id, title, "task", SCRIPTED_MODEL, None, "test", "medium", "standard", None, "ask", False, agent_id, None
    )
    await runtime.store.finish_run(run.id, "done", "")
    await runtime.store.see_thread(thread.id, True)


async def _box(node: Locator) -> dict[str, float]:
    box = await node.bounding_box()
    assert box is not None
    return box


async def _open(browser: Browser, address: str, width: int, scheme: Literal["light", "dark"]) -> Page:
    phone: bool = width < 860
    page: Page = await browser.new_page(
        viewport={"width": width, "height": 844 if phone else 900},
        color_scheme=scheme,
        reduced_motion="reduce",
        has_touch=phone,
        is_mobile=phone,
    )
    await page.add_init_script("sessionStorage.setItem('dot.opened', '1')")
    await page.add_init_script("localStorage.setItem('dot.sideOpened', JSON.stringify({ chats: true }))")
    await page.goto(ui_url("127.0.0.1", int(address.rpartition(":")[2]), TOKEN))
    if phone:
        await page.get_by_role("button", name="Show sidebar").click()
    return page


async def test_every_row_has_one_face_size_and_one_height(runtime: Runtime, address: str) -> None:
    scribe: AgentRecord = await runtime.store.create_agent(
        "Scribe", "Writes the weekly note", "", None, None, (), None, None
    )
    await _seen_chat(runtime, "Trip notes", None)
    await _seen_chat(runtime, "Weekly note", scribe.id)
    await _seen_chat(runtime, "Scribe", scribe.id)
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(headless=True)
        try:
            for width, scheme in ((1280, "light"), (1280, "dark"), (390, "light")):
                page: Page = await _open(browser, address, width, scheme)
                bots: Locator = page.locator("#sidebar .side-bot")
                chats: Locator = page.locator("#sidebar .side-chat > a.side-run")
                await expect(bots).to_have_count(2)
                await expect(chats).to_have_count(3)
                # One face size for the bots' rows and the chats', the same square whoever's: 24 px, not a tiny one.
                faces: Locator = page.locator("#sidebar :is(.side-bot-face, .side-badge-face) .avatar")
                await expect(faces).to_have_count(5)
                sizes: list[dict[str, float]] = [await _box(faces.nth(index)) for index in range(5)]
                for size in sizes:
                    assert abs(size["width"] - _FACE_PX) <= _TOLERANCE_PX, sizes
                    assert abs(size["height"] - _FACE_PX) <= _TOLERANCE_PX, sizes
                # A card: its room above and below the words and at the sides, a rounded corner and no border.
                for row in (*await bots.all(), *await chats.all()):
                    look: dict[str, str] = await row.evaluate(_CARD)
                    assert (look["top"], look["bottom"], look["left"]) == _ROOM, look
                    assert float(look["right"].removesuffix("px")) >= 14.0, look
                    assert look["border"] == "0px", look
                    assert look["radius"] != "0px", look
                # The title is larger than the line over it and in the regular weight; a chat's row shows the time.
                titles: Locator = page.locator("#sidebar .side-chat .side-run-goal")
                await expect(titles).to_have_count(2)
                if width >= _WIDE_PX:
                    for title in await titles.all():
                        assert await title.evaluate(_TITLE) == ["16px", "400"]
                await expect(page.locator("#sidebar .side-chat > a.side-run .side-age")).to_have_count(3)
                # A chat that is its bot's own shows the bot's name once, on the title line, in the title's size.
                single: Locator = page.locator("#sidebar .side-chat-text[data-single] .side-agent")
                await expect(single).to_have_text(["Scribe"])
                if width >= _WIDE_PX:
                    assert await single.evaluate("(name) => getComputedStyle(name).fontSize") == "16px"
                # One height for every row: the bots' (a name) and the chats' (an agent's name and a title).
                heights: list[float] = [(await _box(row))["height"] for row in (*await bots.all(), *await chats.all())]
                assert max(heights) - min(heights) <= _TOLERANCE_PX, heights
                await page.close()
        finally:
            await browser.close()
