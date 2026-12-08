"""Every row of the sidebar's list wears its face at one size and stands as tall as the others (the owner's ask of
2026-12-08, item 2873): a bot's row, a chat's row of that bot and a chat's row of Dot's own looked unlike, a bot's with
a 28 px face and two lines, a chat's with a 20 px badge on the first of three. Served by a real server over a bot and
chats in a real store, in Chrome, wide and on a phone's width."""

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
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(headless=True)
        try:
            for width, scheme in ((1280, "light"), (1280, "dark"), (390, "light")):
                page: Page = await _open(browser, address, width, scheme)
                bots: Locator = page.locator("#sidebar .side-bot")
                chats: Locator = page.locator("#sidebar .side-chat > a.side-run")
                await expect(bots).to_have_count(2)
                await expect(chats).to_have_count(2)
                # One face size for the bots' rows and the chats', the same square whoever's they are.
                faces: Locator = page.locator("#sidebar :is(.side-bot-face, .side-badge-face) .avatar")
                await expect(faces).to_have_count(4)
                sizes: list[dict[str, float]] = [await _box(faces.nth(index)) for index in range(4)]
                for size in sizes:
                    assert abs(size["width"] - sizes[0]["width"]) <= _TOLERANCE_PX, sizes
                    assert abs(size["height"] - sizes[0]["height"]) <= _TOLERANCE_PX, sizes
                # One height for every row that holds no more than two lines: the bots' (a name) and the chats' (an
                # agent's name and a title). A chat's row has a third line while the sidebar shows its last words
                # (item 2872 removes it), so that line is left out here: the rule is for the two the rows share.
                await page.evaluate(
                    """() => document.querySelectorAll('#sidebar .side-chat-last')
                        .forEach((node) => { node.style.display = 'none'; })"""
                )
                heights: list[float] = [(await _box(row))["height"] for row in (*await bots.all(), *await chats.all())]
                assert max(heights) - min(heights) <= _TOLERANCE_PX, heights
                await page.close()
        finally:
            await browser.close()
