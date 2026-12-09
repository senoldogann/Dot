"""The sidebar's sections show three rows each (item 2281, the owner's ask of 2026-12-01): the rest stand behind a Show
more that says how many, opens them, says Show less once open and keeps that over a reload; the chat open on the page
stands in its section wherever it is; a search lists everything it finds. And Dot's messages stand in a bubble or plain
as Settings › Appearance chooses (item 2283; in a bubble by default since item 2997). Scripted runs, served by a real
server, wide and on a phone."""

import asyncio
import re
import time
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import pytest_asyncio
from channel_stand_ins import PROVIDER, Replies, finish
from playwright.async_api import Browser, Locator, Page, Route, async_playwright, expect

from dotagent.agent.manager import RunManager
from dotagent.config import load_config
from dotagent.evals.runner import SCRIPTED_MODEL
from dotagent.runtime import Runtime, build_runtime, close_runtime
from dotagent.server.app import create_app
from dotagent.server.context import ServerContext
from dotagent.server.daemon import DotServer, bind_listener, serving_config
from dotagent.server.links import ui_url
from dotagent.store.models import RunRecord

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


def _list(page: Page) -> Locator:
    """The one list of the chats, under no heading (item 2763); none of these chats is pinned."""
    return page.locator("#sidebar .side-runs > section.side-group")


def _rows(page: Page) -> Locator:
    """The list's rows: the chats and Dot's row, which stands in it by the time of its newest chat (item 2780), after
    the chat of that time; the six chats and Dot's are seven rows."""
    return _list(page).locator("a.side-run, .side-bot")


@pytest.mark.parametrize("width", [1280, 390])
async def test_a_section_shows_three_chats_and_the_rest_behind_show_more(
    browser: Browser, address: str, chats: list[RunRecord], width: int
) -> None:
    page: Page = await _page(browser, address, width)
    try:
        chat_list: Locator = _list(page)
        rows: Locator = _rows(page)
        await expect(rows).to_have_count(3)
        await expect(rows.first).to_contain_text("Call mum")
        await expect(rows.nth(1)).to_have_attribute("data-bot", "dot")
        more: Locator = chat_list.get_by_role("button", name="Show 4 more")
        await expect(more).to_have_attribute("aria-expanded", "false")
        # The chats behind it are unread: the button wears the accent's dot, as a folded section's label does.
        await expect(more.locator(".side-label-dot")).to_be_visible()
        await more.click()
        await expect(rows).to_have_count(7)
        less: Locator = chat_list.get_by_role("button", name="Show less")
        await expect(less).to_be_focused()
        await expect(less).to_have_attribute("aria-expanded", "true")
        # Opened, it stays opened over a reload.
        await page.reload()
        if width < 720:
            await page.get_by_role("button", name="Show sidebar").first.click()
        await expect(_rows(page)).to_have_count(7)
        await _list(page).get_by_role("button", name="Show less").click()
        await expect(_rows(page)).to_have_count(3)
        # A search lists every chat it finds, past the three.
        await page.get_by_role("searchbox", name="Search chats").fill("the")
        await expect(page.locator("a.side-run", has_text="Plan the garden")).to_be_visible()
        await expect(page.get_by_role("button", name=re.compile(r"^Show \d+ more"))).to_have_count(0)
    finally:
        await page.evaluate("localStorage.removeItem('dot.sideOpened')")
        await page.close()


async def test_the_chat_open_on_the_page_stands_in_its_section_wherever_it_is(
    browser: Browser, address: str, chats: list[RunRecord]
) -> None:
    page: Page = await _page(browser, address, 1280)
    try:
        oldest: RunRecord = chats[0]
        await page.goto(f"{address}/#/runs/{oldest.id}")
        rows: Locator = _rows(page)
        await expect(rows).to_have_count(4)
        await expect(rows.last).to_contain_text("Plan the garden")
        await expect(rows.last).to_have_attribute("aria-current", "page")
        await expect(_list(page).get_by_role("button", name="Show 3 more")).to_be_visible()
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
        assert await words.evaluate(fill) != "rgba(0, 0, 0, 0)", "Dot's words stand in a bubble by default (item 2997)"
        # The owner's own bubble is solid ink with the page's colour for words, the chat look of the default theme.
        mine: Locator = page.locator(".bubble.user").first
        assert await mine.evaluate(fill) != await words.evaluate(fill)
        await page.goto(f"{address}/#/settings/appearance")
        choice: Locator = page.get_by_role("group", name="Dot's messages")
        await expect(choice.get_by_role("button", name="In a bubble")).to_have_attribute("aria-pressed", "true")
        await choice.get_by_role("button", name="Plain").click()
        await page.goto(f"{address}/#/runs/{chats[-1].id}")
        await expect(words).to_contain_text("Done: call mum.")
        assert await words.evaluate(fill) == "rgba(0, 0, 0, 0)", "the words chosen plain stand on no fill"
        assert await words.evaluate("(node) => getComputedStyle(node).paddingLeft") == "0px"
        assert await mine.evaluate(fill) != "rgba(0, 0, 0, 0)"
        # The choice is kept, and painted before the first paint after a reload.
        await page.reload()
        assert await page.evaluate("document.documentElement.dataset.dotMessages") == "plain"
    finally:
        await page.evaluate("localStorage.removeItem('dot.messageStyle')")
        await page.close()


async def test_only_a_direct_top_level_chat_starts_without_the_desktop_sidebar(
    browser: Browser, address: str, chats: list[RunRecord], runtime: Runtime
) -> None:
    chat = chats[0]
    helper = await runtime.store.create_run(
        chat.thread_id,
        "A helper's work",
        "task",
        SCRIPTED_MODEL,
        chat.id,
        "test",
        "off",
        "standard",
        None,
        "yolo",
        False,
        None,
        None,
    )
    await runtime.store.finish_run(helper.id, "done", "Helper finished.")
    page = await _page(browser, address, 1280)
    shell = page.locator("#app > .shell")
    try:
        # A query change makes this a fresh document, not a click between routes in the already-open shell.
        await page.goto(f"{address}/?open=chat#/runs/{chat.id}")
        await expect(page.locator(".answer").last).to_contain_text("Done: plan the garden.")
        await expect(page.locator(".waiting")).to_have_count(0)
        await expect(shell).to_have_attribute("data-sidebar", "closed")
        assert await page.evaluate("localStorage.getItem('dot.sidebar')") is None
        # The startup-only snap cannot disable later transitions.
        await expect(page.locator("#app > .shell[data-sidebar-at-opening]")).to_have_count(0)
        opener = page.get_by_role("button", name="Show sidebar", exact=True)
        await opener.press("Enter")
        await expect(shell).to_have_attribute("data-sidebar", "open")
        hide = page.locator("#sidebar").get_by_role("button", name="Hide sidebar", exact=True)
        await expect(hide).to_be_focused()
        await page.reload()
        await expect(page.locator(".waiting")).to_have_count(0)
        await expect(shell).to_have_attribute("data-sidebar", "open")
        await hide.press("Enter")
        await expect(opener).to_be_focused()
        await page.reload()
        await expect(page.locator(".waiting")).to_have_count(0)
        await expect(shell).to_have_attribute("data-sidebar", "closed")

        await page.evaluate("localStorage.removeItem('dot.sidebar')")
        await page.goto(f"{address}/?open=helper#/runs/{helper.id}")
        await expect(page.locator("a.stage-crumb")).to_have_attribute("href", f"#/runs/{chat.id}")
        await expect(page.locator(".waiting")).to_have_count(0)
        await expect(shell).to_have_attribute("data-sidebar", "open")

        await page.evaluate("(path) => localStorage.setItem('dot.lastChat', path)", f"/runs/{chat.id}")
        await page.goto(f"{address}/?open=remembered")
        await expect(page.locator(".answer").last).to_contain_text("Done: plan the garden.")
        await expect(page.locator(".waiting")).to_have_count(0)
        await expect(shell).to_have_attribute("data-sidebar", "open")

        await page.goto(f"{address}/?open=home#/runs")
        await expect(page.locator(".waiting")).to_have_count(0)
        await expect(shell).to_have_attribute("data-sidebar", "open")
        await page.goto(f"{address}/?open=settings#/settings/appearance")
        await expect(page.locator(".waiting")).to_have_count(0)
        await expect(shell).to_have_attribute("data-sidebar", "open")

        await page.set_viewport_size({"width": 390, "height": 844})
        await page.goto(f"{address}/?open=phone#/runs/{chat.id}")
        await expect(page.locator(".answer").last).to_contain_text("Done: plan the garden.")
        await expect(page.locator(".waiting")).to_have_count(0)
        await expect(shell).to_have_attribute("data-nav", "drawer")
        await expect(shell).to_have_attribute("data-sidebar", "closed")
        await opener.click()
        await expect(shell).to_have_attribute("data-sidebar", "open")
        await page.keyboard.press("Escape")
        await expect(shell).to_have_attribute("data-sidebar", "closed")
    finally:
        await page.close()


async def test_a_late_chat_does_not_move_the_desktop_sidebar_after_opening(
    browser: Browser, address: str, chats: list[RunRecord]
) -> None:
    chat = chats[0]
    page = await browser.new_page(viewport={"width": 1280, "height": 900}, service_workers="block")
    read_started, allow_read = asyncio.Event(), asyncio.Event()

    async def hold_detail(route: Route) -> None:
        read_started.set()
        await allow_read.wait()
        await route.continue_()

    try:
        await page.goto(ui_url("127.0.0.1", int(address.rpartition(":")[2]), TOKEN))
        await expect(page.locator(".waiting")).to_have_count(0)
        await page.route(re.compile(rf"/api/runs/{chat.id}$"), hold_detail)
        await page.goto(f"{address}/?open=slow#/runs/{chat.id}")
        async with asyncio.timeout(_RUN_WAIT_S):
            await read_started.wait()
        # The existing startup curtain times out while the read is held; its late result cannot move the visible UI.
        await expect(page.locator(".waiting")).to_have_count(0)
        shell = page.locator("#app > .shell")
        await expect(shell).to_have_attribute("data-sidebar", "open")
        allow_read.set()
        await expect(page.locator(".answer").last).to_contain_text("Done: plan the garden.")
        await expect(shell).to_have_attribute("data-sidebar", "open")
    finally:
        allow_read.set()
        await page.close()
