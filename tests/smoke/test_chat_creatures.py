"""Every chat's row says whose it is and how it stands (items 277, 1327 and 2701): in the sidebar, wide and on a phone,
light and dark. A bot's row on the list of bots says it with its face (living while a chat of it works), its one quiet
thing at the right (the live mark or the age of its newest chat) and its unread dot. A chat is one line in the bot's All
chats, which holds the chats of that bot alone (Dot's: those of no agent): its title, at its right the live mark or its
age, then the accent dot of a chat that is unread; a failed chat says so in its name for a screen reader. The agent's
badge and name, the last words and the marks stay in the row but are not drawn there.

The chats are written to the store, but for the one at work: its run sleeps in a shell command while the page looks.
"""

import asyncio
import re
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Literal

import pytest
import pytest_asyncio
from playwright.async_api import Browser, FloatRect, Locator, Page, async_playwright, expect
from sidebar_nav import open_all_chats

from dotagent.agent.manager import RunManager
from dotagent.config import load_config
from dotagent.evals.runner import SCRIPTED_MODEL
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedCall, ScriptedTurn
from dotagent.llm.router import parse_model_ref
from dotagent.runtime import Runtime, build_runtime, close_runtime
from dotagent.server.app import create_app
from dotagent.server.context import ServerContext
from dotagent.server.daemon import DotServer, bind_listener, serving_config
from dotagent.server.links import ui_url
from dotagent.store.endings import UNVERIFIED_MARK
from dotagent.store.models import AgentLook, AgentRecord, RunRecord, RunStatus, ThreadRecord

pytestmark = [pytest.mark.browser, pytest.mark.asyncio(loop_scope="module")]

TOKEN: str = "chat-creatures-token"
# The days' sections opened past their first three rows (item 2281).
_OPEN_DAYS: str = (
    "localStorage.setItem('dot.sideOpened', JSON.stringify({ pinned: true, today: true, yesterday: true, week: true }))"
)
_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider
_START_WAIT_S: float = 30.0
# The run at work sleeps in a shell command while the page looks at its chat; the manager stops it at the end.
_AT_WORK: ScriptedTurn = ScriptedTurn(text="", calls=(ScriptedCall(tool="shell", arguments={"command": "sleep 120"}),))
_SCOUT_LOOK: AgentLook = AgentLook(shape="cloud", expression="neutral", colour="blue")
_SHOTS: tuple[tuple[int, Literal["light", "dark"]], ...] = ((1280, "light"), (390, "dark"))
_PHONE_PX: int = 860
TRIP: str = "Trip to Izmir"
INVOICE: str = "Invoice in the inbox"
FORM: str = "Contact form"
FLIGHTS: str = "Flights to Berlin"
TIDY: str = "Tidy the Downloads folder"


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def runtime(tmp_path_factory: pytest.TempPathFactory) -> AsyncIterator[Runtime]:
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
    await built.router.register(_PROVIDER, ScriptedProvider(_PROVIDER, [_AT_WORK]))
    try:
        yield built
    finally:
        await close_runtime(built)
        patch.undo()


@pytest_asyncio.fixture(loop_scope="module")
async def served(runtime: Runtime) -> AsyncIterator[tuple[RunManager, str]]:
    """The run manager and the address of a real server over it."""
    manager: RunManager = RunManager(runtime)
    try:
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
            yield manager, f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            stopping.set()
            await serving
    finally:
        await manager.shutdown()


async def _ended_chat(
    runtime: Runtime, title: str, goal: str, answer: str, status: RunStatus, agent_id: str | None, seen: bool
) -> ThreadRecord:
    """A chat a person started, whose one run ended with ``status`` and ``answer``; seen by the owner or not."""
    thread: ThreadRecord = await runtime.store.create_thread(title, "test")
    run: RunRecord = await runtime.store.create_run(
        thread.id,
        goal,
        "task",
        SCRIPTED_MODEL,
        None,
        "test",
        "medium",
        "standard",
        None,
        "ask",
        False,
        agent_id,
        None,
    )
    await runtime.store.finish_run(run.id, status, answer)
    if seen:
        await runtime.store.see_thread(thread.id, True)
    return thread


async def _until_running(runtime: Runtime, run_id: str) -> None:
    """Wait until the run works: its shell command keeps it at work while the page looks."""
    deadline: float = time.monotonic() + _START_WAIT_S
    while time.monotonic() < deadline:
        if (await runtime.store.get_run(run_id)).status == "running":
            return
        await asyncio.sleep(0.1)
    raise AssertionError(f"the run {run_id} did not start within {_START_WAIT_S} s")


def _row(page: Page, title: str) -> Locator:
    """The row of the chat called ``title`` in the open All chats."""
    return page.locator("#sidebar .side-chat").filter(has_text=title)


def _bot(page: Page, name: str) -> Locator:
    """The row of the bot called ``name`` on the list of bots."""
    return page.locator("#sidebar .side-bot-row").filter(
        has=page.locator(".side-bot-name", has_text=re.compile(f"^{re.escape(name)}$"))
    )


def _on_the_line_of(box: FloatRect, line: FloatRect) -> bool:
    """Whether the middle of ``box`` is within the height of ``line``: the two stand on one line."""
    return line["y"] <= box["y"] + box["height"] / 2 <= line["y"] + line["height"]


async def _box(locator: Locator) -> FloatRect:
    box: FloatRect | None = await locator.bounding_box()
    assert box is not None, locator
    return box


async def test_every_chat_wears_its_agents_badge_over_its_last_line_and_its_unread_dot(
    runtime: Runtime, served: tuple[RunManager, str], tmp_path: Path
) -> None:
    manager, address = served
    port: int = int(address.rpartition(":")[2])
    await _ended_chat(
        runtime,
        TRIP,
        "Plan the trip to Izmir",
        "## Plan\n\nI booked **two nights** at [the hotel](https://example.test/hotel) by the sea.",
        "done",
        None,
        True,
    )
    await _ended_chat(
        runtime, INVOICE, "Check the inbox for the invoice", "Found the March invoice.", "done", None, False
    )
    await _ended_chat(runtime, FORM, "Fix the contact form", "The host refused the deploy key.", "failed", None, True)
    scout: AgentRecord = await runtime.store.create_agent(
        "Scout", "Finds flights", "Find cheap flights.", SCRIPTED_MODEL, None, None, (), None, _SCOUT_LOOK
    )
    await _ended_chat(
        runtime, FLIGHTS, "Find a flight to Berlin", "Pegasus on Friday, 96 euros.", "done", scout.id, True
    )
    tidy: RunRecord = await manager.start(
        TIDY, "task", SCRIPTED_MODEL, None, "test", None, None, "standard", None, "yolo", False, ()
    )
    await _until_running(runtime, tidy.id)
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
        try:
            for width, scheme in _SHOTS:
                page: Page = await browser.new_page(viewport={"width": width, "height": 900}, color_scheme=scheme)
                await page.add_init_script("sessionStorage.setItem('dot.opened', '1')")
                # Every chat of the days in sight, past the first three of a section (item 2281).
                await page.add_init_script(_OPEN_DAYS)
                await page.goto(ui_url("127.0.0.1", port, TOKEN))
                if width < _PHONE_PX:
                    await page.get_by_role("button", name="Show sidebar").first.click()
                    # The boxes are read once the drawer has slid in, not on its way.
                    await expect(page.locator("#sidebar")).to_have_css("transform", "none")
                # The list of bots: Dot's row wears its living face and the live mark while the chat at work is its, and
                # says so in its name; it has an unread chat, so its dot shows. Scout's row rests: its still face and
                # the age of its newest chat, its chat seen, no dot.
                dots: Locator = _bot(page, "Dot")
                await expect(dots.locator(".side-bot-face .avatar[data-living]")).to_have_count(1)
                await expect(dots.locator(".side-live")).to_have_count(1)
                await expect(dots.locator(".side-age")).to_have_count(0)
                await expect(dots.locator(".side-bot-unread")).to_have_count(1)
                await expect(dots.locator("button.side-bot")).to_have_attribute(
                    "aria-label", re.compile(r"^Dot, Working…")
                )
                scouts: Locator = _bot(page, "Scout")
                await expect(scouts.locator(".side-bot-face .avatar:not([data-living])")).to_have_count(1)
                await expect(scouts.locator(".side-age")).to_have_count(1)
                await expect(scouts.locator(".side-live")).to_have_count(0)
                await expect(scouts.locator(".side-bot-unread")).to_have_count(0)
                # One row for each of Dot's chats in its All chats, the one at work among them, and none of Scout's.
                await open_all_chats(page)
                await expect(page.locator("#sidebar .side-chat")).to_have_count(4)
                await expect(_row(page, FLIGHTS)).to_have_count(0)
                # The chat at work wears the live mark at its right, in place of its age; a failed chat says so in its
                # name.
                await expect(_row(page, TIDY).locator(".side-live")).to_have_count(1)
                await expect(_row(page, TIDY).locator(".side-age")).to_have_count(0)
                await expect(_row(page, TRIP).locator(".side-age")).to_have_count(1)
                await expect(_row(page, FORM).locator("a.side-run")).to_have_attribute(
                    "aria-label", re.compile(r"\bfailed\b")
                )
                await expect(_row(page, TRIP).locator("a.side-run")).not_to_have_attribute(
                    "aria-label", re.compile(r"\bfailed\b")
                )
                # The row is one line: the title, then the age at its right on the same line, then the unread dot.
                await expect(_row(page, TRIP).locator(".side-run-goal")).to_have_text(TRIP)
                title_box: FloatRect = await _box(_row(page, TRIP).locator(".side-run-goal"))
                trip_age: FloatRect = await _box(_row(page, TRIP).locator(".side-age"))
                assert trip_age["x"] >= title_box["x"] + title_box["width"] - 1, (title_box, trip_age)
                assert _on_the_line_of(trip_age, title_box), (title_box, trip_age)
                # The unread chat's accent dot ends its line, after its age; a chat that was seen has none.
                dot: Locator = _row(page, INVOICE).locator(".side-unread")
                await expect(dot).to_have_count(1)
                await expect(dot).not_to_have_css("background-color", "rgba(0, 0, 0, 0)")
                await expect(_row(page, TRIP).locator(".side-unread")).to_have_count(0)
                dot_box: FloatRect = await _box(dot)
                age_box: FloatRect = await _box(_row(page, INVOICE).locator(".side-age"))
                assert dot_box["x"] >= age_box["x"] + age_box["width"] - 1, (age_box, dot_box)
                assert _on_the_line_of(dot_box, age_box), (age_box, dot_box)
                # Scout's All chats holds its own chat alone.
                await open_all_chats(page, "Scout")
                await expect(page.locator("#sidebar .side-chat")).to_have_count(1)
                await expect(_row(page, FLIGHTS).locator(".side-run-goal")).to_have_text(FLIGHTS)
                await expect(_row(page, FLIGHTS).locator(".side-unread")).to_have_count(0)
                await open_all_chats(page)
                await page.locator("#sidebar").screenshot(path=str(tmp_path / f"creatures-{width}-{scheme}.png"))
                await page.close()
        finally:
            await browser.close()


async def test_a_chat_that_ended_not_verified_keeps_its_last_words_and_wears_a_mark_while_unread(
    runtime: Runtime, served: tuple[RunManager, str]
) -> None:
    """Item 2264: the word "Not verified" stood in place of the last words of one chat in four, done work among them,
    and for good. The row keeps its last words as the phone's does; while unread a small amber question mark says it,
    and its name says it in words. In All chats (item 2701) a row is one line, whose last words and mark are not drawn:
    its name says it in words and its dot says it is unread."""
    _, address = served
    port: int = int(address.rpartition(":")[2])
    answer: str = f"Both headlines are updated.{UNVERIFIED_MARK}the profile page was not read again after the edit."
    await _ended_chat(runtime, "Update the headlines", "Update both headlines", answer, "failed", None, False)
    await _ended_chat(runtime, "Fix the about text", "Fix the about text", answer, "failed", None, True)
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
        try:
            page: Page = await browser.new_page(viewport={"width": 1280, "height": 900})
            await page.add_init_script("sessionStorage.setItem('dot.opened', '1')")
            await page.goto(ui_url("127.0.0.1", port, TOKEN))
            await open_all_chats(page)
            unread: Locator = _row(page, "Update the headlines")
            seen: Locator = _row(page, "Fix the about text")
            for row in (unread, seen):
                await expect(row.locator("a.side-run")).to_have_attribute("aria-label", re.compile(r"not verified"))
            await expect(unread.locator(".side-unread")).to_have_count(1)
            await expect(seen.locator(".side-unread")).to_have_count(0)
            await page.close()
        finally:
            await browser.close()
