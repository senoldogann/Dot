"""The sections of a bot's All chats show three rows each (item 2281, the owner's ask of 2026-12-01; the chats are one
step in since item 2701): the rest stand behind a Show more that says how many, opens them, says Show less once open
and keeps that over a reload; the chat open on the page stands in its section wherever it is; a search lists everything
it finds. The list of bots has no cap: every bot stands in sight. And Dot's messages stand in a bubble or plain as
Settings › Appearance chooses (item 2283). Scripted runs, served by a real server, wide and on a phone."""

import asyncio
import re
import time
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import pytest_asyncio
from channel_stand_ins import PROVIDER, Replies, finish
from playwright.async_api import Browser, Locator, Page, async_playwright, expect
from sidebar_nav import back_to_bots, open_all_chats

from dotagent.agent.manager import RunManager
from dotagent.config import load_config
from dotagent.evals.runner import SCRIPTED_MODEL
from dotagent.runtime import Runtime, build_runtime, close_runtime
from dotagent.server.app import create_app
from dotagent.server.context import ServerContext
from dotagent.server.daemon import DotServer, bind_listener, serving_config
from dotagent.server.links import ui_url
from dotagent.store.models import AgentRecord, RunRecord

pytestmark = [pytest.mark.browser, pytest.mark.asyncio(loop_scope="module")]

TOKEN: str = "side-cap-token"
_RUN_WAIT_S: float = 30.0
_GOALS: tuple[str, ...] = (
    "Plan the garden",
    "Book the dentist",
    "Fix the bike",
    "Read the lease",
    "Pay the rent",
    "Call mum",
)


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def replies() -> Replies:
    return Replies()


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def runtime(tmp_path_factory: pytest.TempPathFactory, replies: Replies) -> AsyncIterator[Runtime]:
    """A runtime in a throw-away home on the scripted model, so that the chats are only the ones made here."""
    home: Path = tmp_path_factory.mktemp("home")
    (home / "config.toml").write_text(
        f'[browser]\nheadless = true\n\n[models]\nmain = "{SCRIPTED_MODEL}"\n\n[agent]\ngoal_mode = false',
        encoding="utf-8",
    )
    patch: pytest.MonkeyPatch = pytest.MonkeyPatch()
    patch.setenv("DOT_HOME", str(home))
    patch.setenv("DOT_CHROME_DIR", str(tmp_path_factory.mktemp("chrome")))
    built: Runtime = await build_runtime(load_config(home / "config.toml"))
    await built.router.register(PROVIDER, replies)
    try:
        yield built
    finally:
        await close_runtime(built)
        patch.undo()


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def manager(runtime: Runtime) -> AsyncIterator[RunManager]:
    built: RunManager = RunManager(runtime)
    try:
        yield built
    finally:
        await built.shutdown()


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def address(runtime: Runtime, manager: RunManager) -> AsyncIterator[str]:
    stopping: asyncio.Event = asyncio.Event()
    listener = bind_listener("127.0.0.1", 0)
    port: int = listener.getsockname()[1]
    context: ServerContext = ServerContext(
        runtime=runtime,
        manager=manager,
        scheduler=None,
        token=TOKEN,
        host="127.0.0.1",
        port=port,
        started_at=time.time(),
        stopping=stopping,
    )
    server: DotServer = DotServer(serving_config(create_app(context)), stopping)
    serving: asyncio.Task[None] = asyncio.create_task(server.serve(sockets=[listener]))
    while not server.started:
        assert not serving.done(), "the server stopped while starting"
        await asyncio.sleep(0.05)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        stopping.set()
        await serving


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def browser(runtime: Runtime) -> AsyncIterator[Browser]:
    async with async_playwright() as playwright:
        launched: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
        try:
            yield launched
        finally:
            await launched.close()


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def chats(manager: RunManager, replies: Replies) -> list[RunRecord]:
    """Six chats of today, each a run that answered; the last made is the newest, listed first."""
    made: list[RunRecord] = []
    for goal in _GOALS:
        replies.push(finish(f"Done: {goal.lower()}."))
        run: RunRecord = await manager.start(
            goal, "task", SCRIPTED_MODEL, None, "test", None, None, "standard", None, "yolo", False, ()
        )
        async with asyncio.timeout(_RUN_WAIT_S):
            assert (await manager.wait(run.id)).status == "done"
        made.append(run)
    return made


async def _page(browser: Browser, address: str, width: int) -> Page:
    page: Page = await browser.new_page(viewport={"width": width, "height": 900})
    await page.add_init_script("sessionStorage.setItem('dot.opened', '1')")
    await page.goto(ui_url("127.0.0.1", int(address.rpartition(":")[2]), TOKEN))
    if width < 720:
        await page.get_by_role("button", name="Show sidebar").first.click()
    return page


def _today(page: Page) -> Locator:
    return page.locator("section.side-group").filter(has=page.locator("h3.side-label", has_text="Today"))


@pytest.mark.parametrize("width", [1280, 390])
async def test_a_section_shows_three_chats_and_the_rest_behind_show_more(
    browser: Browser, address: str, chats: list[RunRecord], width: int
) -> None:
    page: Page = await _page(browser, address, width)
    try:
        # The sections are Dot's All chats'; the list of bots has none.
        await open_all_chats(page)
        today: Locator = _today(page)
        rows: Locator = today.locator("a.side-run")
        await expect(rows).to_have_count(3)
        await expect(rows.first).to_contain_text("Call mum")
        more: Locator = today.get_by_role("button", name="Show 3 more")
        await expect(more).to_have_attribute("aria-expanded", "false")
        # The chats behind it are unread: the button wears the accent's dot, as a folded section's label does.
        await expect(more.locator(".side-label-dot")).to_be_visible()
        await more.click()
        await expect(rows).to_have_count(6)
        less: Locator = today.get_by_role("button", name="Show less")
        await expect(less).to_be_focused()
        await expect(less).to_have_attribute("aria-expanded", "true")
        # Opened, it stays opened over a reload.
        await page.reload()
        if width < 720:
            await page.get_by_role("button", name="Show sidebar").first.click()
        # The open All chats is the page's own: a reload brings the list of bots back.
        await open_all_chats(page)
        await expect(_today(page).locator("a.side-run")).to_have_count(6)
        await _today(page).get_by_role("button", name="Show less").click()
        await expect(_today(page).locator("a.side-run")).to_have_count(3)
        # A search lists every chat it finds, past the three.
        await page.get_by_role("searchbox", name="Search chats").fill("the")
        await expect(page.locator("a.side-run", has_text="Plan the garden")).to_be_visible()
        await expect(page.get_by_role("button", name="Show 3 more")).to_have_count(0)
    finally:
        await page.evaluate("localStorage.removeItem('dot.sideOpened')")
        await page.close()


async def test_the_list_of_bots_has_no_cap_and_the_sections_are_one_step_in(
    runtime: Runtime, browser: Browser, address: str, chats: list[RunRecord]
) -> None:
    """Item 2701: the bots' list shows every bot, five of them and Dot, with no Show more and none of the chats'
    sections (the chats' three rows are those of All chats); Back leaves All chats for the list."""
    made: list[AgentRecord] = [
        await runtime.store.create_agent(
            f"Helper {number}", f"Does errand {number}", "", SCRIPTED_MODEL, None, None, (), None, None
        )
        for number in range(1, 6)
    ]
    page: Page = await _page(browser, address, 1280)
    try:
        sidebar: Locator = page.locator("#sidebar")
        await expect(sidebar.locator(".side-bots .side-bot")).to_have_count(6)
        await expect(sidebar.get_by_role("button", name=re.compile(r"^Show \d+ more"))).to_have_count(0)
        await expect(sidebar.locator("section.side-group")).to_have_count(0)
        await open_all_chats(page)
        await expect(_today(page).locator("a.side-run")).to_have_count(3)
        await expect(sidebar.locator(".side-bots")).to_be_hidden()
        await back_to_bots(page)
        await expect(sidebar.locator(".side-bots .side-bot")).to_have_count(6)
        await expect(sidebar.locator("section.side-group")).to_have_count(0)
    finally:
        for agent in made:
            await runtime.store.delete_agent(agent.id)
        await page.close()


async def test_the_chat_open_on_the_page_stands_in_its_section_wherever_it_is(
    browser: Browser, address: str, chats: list[RunRecord]
) -> None:
    page: Page = await _page(browser, address, 1280)
    try:
        oldest: RunRecord = chats[0]
        await page.goto(f"{address}/#/runs/{oldest.id}")
        await open_all_chats(page)
        rows: Locator = _today(page).locator("a.side-run")
        await expect(rows).to_have_count(4)
        await expect(rows.last).to_contain_text("Plan the garden")
        await expect(rows.last).to_have_attribute("aria-current", "page")
        await expect(_today(page).get_by_role("button", name="Show 2 more")).to_be_visible()
    finally:
        await page.close()


async def test_dots_messages_stand_in_a_bubble_or_plain_as_the_settings_choose(
    browser: Browser, address: str, chats: list[RunRecord]
) -> None:
    page: Page = await _page(browser, address, 1280)
    words: Locator = page.locator(".answer > .prose").first
    fill: str = "(node) => getComputedStyle(node).backgroundColor"
    try:
        await page.goto(f"{address}/#/runs/{chats[-1].id}")
        await expect(words).to_contain_text("Done: call mum.")
        assert await words.evaluate(fill) != "rgba(0, 0, 0, 0)", "Dot's words stand in a bubble by default"
        await page.goto(f"{address}/#/settings/appearance")
        choice: Locator = page.get_by_role("group", name="Dot's messages")
        await expect(choice.get_by_role("button", name="In a bubble")).to_have_attribute("aria-pressed", "true")
        await choice.get_by_role("button", name="Plain").click()
        await page.goto(f"{address}/#/runs/{chats[-1].id}")
        await expect(words).to_contain_text("Done: call mum.")
        assert await words.evaluate(fill) == "rgba(0, 0, 0, 0)", "plain words stand on no fill"
        assert await words.evaluate("(node) => getComputedStyle(node).paddingLeft") == "0px"
        # The owner's own bubble keeps its fill.
        mine: Locator = page.locator(".bubble.user").first
        assert await mine.evaluate(fill) != "rgba(0, 0, 0, 0)"
        # The choice is kept, and painted before the first paint after a reload.
        await page.reload()
        assert await page.evaluate("document.documentElement.dataset.dotMessages") == "plain"
    finally:
        await page.evaluate("localStorage.removeItem('dot.messageStyle')")
        await page.close()
