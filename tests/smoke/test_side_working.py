"""The side menu shows each chat once (item 202), and since item 2701 says what works and what waits at two places: the
bots' list, where Dot's row shows Needs you while a chat of it waits for an answer (item 836), else the live mark while
one works, else its age; and Dot's All chats, where a chat at work stands among its days with the live mark at its right
(a pinned one stays among the pinned ones), and a chat that waits stands among them saying Needs you there. Its name for
a screen reader says what it waits on (items 507, 836 and 2010). There are no sections of what works and what waits;
the search lists the chats it finds, flat; once the runs end, the marks go and the rows show their age. Scripted runs,
served by a real server, wide and on a phone, light and dark."""

import asyncio
import re
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Literal

import pytest
import pytest_asyncio
from playwright.async_api import Browser, Locator, Page, Route, async_playwright, expect
from sidebar_nav import back_to_bots, open_all_chats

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
from dotagent.store.models import ApprovalRecord, EventRecord, RunRecord
from dotagent.tools.meta import ASK_USER_TOOL

pytestmark = [pytest.mark.browser, pytest.mark.asyncio(loop_scope="module")]

TOKEN: str = "side-working-token"
_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider
_SHELVES: tuple[str, ...] = ("Read the first shelf", "Read the second shelf", "Read the third shelf")
# Long enough for every look below; the runs are stopped long before.
_WAIT_COMMAND: str = "sleep 300"
_STEP_WAIT_S: float = 20.0
_RUN_WAIT_S: float = 30.0
# How long the page waits for what the chats wait on (``GET /threads/view``): longer than the list of the chats takes,
# so that the list is drawn first and the rows learn their helpers after, as a busy Mac answered on main's runner.
_WAITS_HOLD_S: float = 1.5
_SHOTS: tuple[tuple[int, Literal["light", "dark"]], ...] = (
    (1280, "light"),
    (1280, "dark"),
    (390, "light"),
    (390, "dark"),
)


def _turn(*calls: ScriptedCall) -> ScriptedTurn:
    return ScriptedTurn(text="", calls=calls)


def _script() -> list[ScriptedTurn]:
    """The model's turns in the order the runs ask for them: the chat that ends at once; the chat that delegates the
    three shelves, two of which end at once while the third waits in a shell command; the chat that delegates one run,
    which waits; the chat that asks a question."""
    done: ScriptedTurn = _turn(ScriptedCall(tool="finish", arguments={"answer": "Done.", "success": True}))
    wait: ScriptedTurn = _turn(ScriptedCall(tool="shell", arguments={"command": _WAIT_COMMAND}))
    return [
        done,
        _turn(*(ScriptedCall(tool="delegate", arguments={"goal": shelf}) for shelf in _SHELVES)),
        done,
        done,
        wait,
        _turn(ScriptedCall(tool="delegate", arguments={"goal": "Count the first box"})),
        wait,
        _turn(ScriptedCall(tool=ASK_USER_TOOL, arguments={"question": "Which shelf?", "wait": True})),
    ]


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def runtime(tmp_path_factory: pytest.TempPathFactory) -> AsyncIterator[Runtime]:
    """A runtime in a throw-away home on the scripted model."""
    home: Path = tmp_path_factory.mktemp("home")
    (home / "config.toml").write_text(
        f'[browser]\nheadless = true\n\n[models]\nmain = "{SCRIPTED_MODEL}"\n\n[agent]\ngoal_mode = false',
        encoding="utf-8",
    )
    patch: pytest.MonkeyPatch = pytest.MonkeyPatch()
    patch.setenv("DOT_HOME", str(home))
    patch.setenv("DOT_CHROME_DIR", str(tmp_path_factory.mktemp("chrome")))
    built: Runtime = await build_runtime(load_config(home / "config.toml"))
    await built.router.register(_PROVIDER, ScriptedProvider(_PROVIDER, _script()))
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


async def _first_tool_call(runtime: Runtime, run_id: str) -> None:
    """Wait until the run has made its first tool call: its turn of the script is spent."""
    deadline: float = time.monotonic() + _STEP_WAIT_S
    while time.monotonic() < deadline:
        calls: list[EventRecord] = await runtime.store.events_of_kind(run_id, "tool_call", 1)
        if calls:
            return
        await asyncio.sleep(0.1)
    raise AssertionError(f"run {run_id} made no tool call in {_STEP_WAIT_S} s")


async def _delegated(runtime: Runtime, parent_id: str, count: int) -> list[RunRecord]:
    """The ``count`` runs ``parent_id`` delegated, once all but one have ended done and that one has made its first
    tool call."""
    deadline: float = time.monotonic() + _STEP_WAIT_S
    while time.monotonic() < deadline:
        children: list[RunRecord] = [
            run for run in await runtime.store.list_runs(100, None) if run.parent_run_id == parent_id
        ]
        working: list[RunRecord] = [run for run in children if run.status == "running"]
        if (
            len(children) == count
            and [run.status for run in children].count("done") == count - 1
            and len(working) == 1
            and await runtime.store.events_of_kind(working[0].id, "tool_call", 1)
        ):
            return children
        await asyncio.sleep(0.1)
    raise AssertionError(f"run {parent_id} did not get {count} delegated runs, one at work, in {_STEP_WAIT_S} s")


async def _pending_question(runtime: Runtime, run_id: str) -> ApprovalRecord:
    deadline: float = time.monotonic() + _STEP_WAIT_S
    while time.monotonic() < deadline:
        for record in await runtime.store.list_approvals("pending", 10):
            if record.run_id == run_id:
                return record
        await asyncio.sleep(0.1)
    raise AssertionError(f"run {run_id} asked nothing in {_STEP_WAIT_S} s")


async def _open_sidebar(browser: Browser, address: str, width: int, scheme: Literal["light", "dark"]) -> Page:
    page: Page = await browser.new_page(
        viewport={"width": width, "height": 900}, color_scheme=scheme, reduced_motion="reduce"
    )
    host, port = "127.0.0.1", int(address.rpartition(":")[2])

    async def held(route: Route) -> None:
        await asyncio.sleep(_WAITS_HOLD_S)
        await route.continue_()

    await page.route("**/api/threads/view?*", held)
    await page.goto(ui_url(host, port, TOKEN))
    if width < 860:
        await page.get_by_role("button", name="Show sidebar").click()
    return page


def _titles(place: Locator) -> Locator:
    """The titles of the chats in ``place``."""
    return place.locator(".side-chat > a.side-run .side-run-goal")


async def test_what_works_and_what_waits_is_said_on_the_bots_row_and_each_chat_stands_once_among_its_days(
    runtime: Runtime, served: tuple[RunManager, str], tmp_path: Path
) -> None:
    manager, address = served
    garden: RunRecord = await manager.start(
        "Plan the garden", "task", SCRIPTED_MODEL, None, "test", None, None, "standard", None, "yolo", False, ()
    )
    async with asyncio.timeout(_RUN_WAIT_S):
        assert (await manager.wait(garden.id)).status == "done"
    shelves: RunRecord = await manager.start(
        "Read the shelves", "task", SCRIPTED_MODEL, None, "test", None, None, "standard", None, "yolo", False, ()
    )
    reading: list[RunRecord] = await _delegated(runtime, shelves.id, len(_SHELVES))
    boxes: RunRecord = await manager.start(
        "Count the boxes", "task", SCRIPTED_MODEL, None, "test", None, None, "standard", None, "yolo", False, ()
    )
    counting: list[RunRecord] = await _delegated(runtime, boxes.id, 1)
    assert boxes.thread_id is not None
    await runtime.store.pin_thread(boxes.thread_id, True)
    asking: RunRecord = await manager.start(
        "Pick a shelf", "task", SCRIPTED_MODEL, None, "test", None, None, "standard", None, "ask", False, ()
    )
    await _pending_question(runtime, asking.id)
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
        try:
            for index, (width, scheme) in enumerate(_SHOTS):
                page: Page = await _open_sidebar(browser, address, width, scheme)
                sidebar: Locator = page.locator("#sidebar")
                # The list of bots says where the chats stand at Dot's row, the only bot with chats here: what waits
                # for the owner first, in words (Needs you, item 836), in place of the live mark of what works.
                dot: Locator = sidebar.locator(".side-bots .side-bot[data-bot='dot']")
                await expect(dot).to_have_attribute("data-state", "needs")
                await expect(dot.locator(".side-bot-meta .side-needs")).to_have_text("Needs you")
                await expect(dot.locator(".side-live")).to_have_count(0)
                await expect(dot).to_have_attribute("title", "Needs you")
                # No sections of what waits and what works since item 2701: a chat stands once, among its days.
                await expect(sidebar.locator("[data-section=waiting], [data-section=working]")).to_have_count(0)
                await expect(sidebar.locator(".side-activity-nav")).to_have_count(0)
                await page.screenshot(path=str(tmp_path / f"side-bots-{width}-{scheme}.png"))
                await open_all_chats(page)
                # The chats among the days and the pinned ones: the list's own groups.
                chats: Locator = sidebar.locator(".side-runs > .side-group")
                # As it stands, before a word is checked: on the code of before, this is how it looked.
                await expect(chats.first).to_be_visible()
                await page.screenshot(path=str(tmp_path / f"side-{width}-{scheme}.png"))
                # The pinned chat at work stays among the pinned ones, with the live mark where its time stands
                # (DotNext's rows); its name for a screen reader says it waits on the one helper still at work, in place
                # of the count of the runs it delegated (item 2010).
                await expect(chats.locator(":scope > .side-label")).to_have_text(["Pinned", "Today"])
                pinned: Locator = chats.first
                await expect(_titles(pinned)).to_have_text(["Count the boxes"])
                await expect(pinned.locator(".side-chat-meta .side-live")).to_have_count(1)
                await expect(pinned.locator(".side-helpers")).to_have_count(0)
                await expect(pinned.locator("a.side-run")).to_have_attribute(
                    "aria-label", re.compile("Waiting for 1 helper…")
                )
                # The others stand among the days, each once: the chat at work with the live mark, its name saying the
                # same, and nothing hangs under it; the chat that waits with Needs you where its age would stand.
                today: Locator = chats.nth(1)
                await expect(_titles(today)).to_have_count(3)
                assert sorted(await _titles(today).all_inner_texts()) == [
                    "Pick a shelf",
                    "Plan the garden",
                    "Read the shelves",
                ]
                row: Locator = today.locator(".side-chat").filter(
                    has=page.locator(f"a.side-run[href='#/runs/{shelves.id}']")
                )
                await expect(row).to_have_count(1)
                await expect(row.locator(".side-chat-meta .side-live")).to_have_count(1)
                await expect(row.locator(".side-chat-meta .side-needs")).to_have_count(0)
                await expect(row.get_by_role("button", name="More for Read the shelves")).to_have_count(1)
                await expect(row.locator("a.side-run")).to_have_attribute(
                    "aria-label", re.compile("Waiting for 1 helper…")
                )
                await expect(row.locator(".side-helpers")).to_have_count(0)
                await expect(sidebar.locator(".side-children")).to_have_count(0)
                # What waits for an answer (item 836): its chat, once, saying "Needs you" at its right in place of its
                # age and of the live mark; its name for a screen reader says what waits and how.
                asked: Locator = today.locator(f".side-chat > a.side-run[href='#/runs/{asking.id}']")
                await expect(asked).to_have_count(1)
                await expect(asked.locator(".side-run-goal")).to_have_text("Pick a shelf")
                await expect(asked.locator(".side-chat-meta .side-needs")).to_have_text("Needs you")
                await expect(asked.locator(".side-age")).to_have_count(0)
                await expect(asked.locator(".side-live")).to_have_count(0)
                await expect(asked).to_have_attribute(
                    "aria-label", re.compile("needs you: Which shelf\\?, waits for your answer")
                )
                if index == 0:
                    # A search lists the chats it finds, flat, over every bot, and Enter opens the first row it found.
                    await row.locator("a.side-run").click()
                    await expect(page).to_have_url(re.compile(f"#/runs/{shelves.id}$"))
                    found: Locator = sidebar.locator(".side-chat > a.side-run")
                    search: Locator = page.get_by_role("searchbox", name="Search chats")
                    await search.fill("garden")
                    await expect(found.locator(".side-run-goal")).to_have_text(["Plan the garden"])
                    await search.press("Enter")
                    await expect(page).to_have_url(re.compile(f"#/runs/{garden.id}$"))
                    await search.fill("shel")
                    await expect(found).to_have_count(2)
                    assert sorted(await found.locator(".side-run-goal").all_inner_texts()) == [
                        "Pick a shelf",
                        "Read the shelves",
                    ]
                    await page.screenshot(path=str(tmp_path / f"side-search-{width}-{scheme}.png"))
                    first: str = await found.first.get_attribute("href") or ""
                    await search.press("Enter")
                    await expect(page).to_have_url(re.compile(f"{re.escape(first)}$"))
                    await search.fill("")
                    # Pinned, the chat that waits stays among the pinned ones, saying there what waits; unpinned, it
                    # stands among its days again. It is in the list, so its menu offers Select.
                    await today.get_by_role("button", name="More for Pick a shelf").click()
                    await expect(page.get_by_role("menuitem", name="Pin")).to_be_visible()
                    await expect(page.get_by_role("menuitem", name="Select")).to_be_visible()
                    await page.get_by_role("menuitem", name="Pin").click()
                    held: Locator = pinned.locator(f".side-chat > a.side-run[href='#/runs/{asking.id}']")
                    await expect(held.locator(".side-chat-meta .side-needs")).to_have_text("Needs you")
                    await expect(asked).to_have_count(0)
                    await pinned.get_by_role("button", name="More for Pick a shelf").click()
                    await page.get_by_role("menuitem", name="Unpin").click()
                    await expect(asked).to_have_count(1)
                    await expect(held).to_have_count(0)
                await page.close()
            # Once nothing works, every chat is in its place, with its age, on the page as it is.
            page = await _open_sidebar(browser, address, 1280, "light")
            await open_all_chats(page)
            chats = page.locator("#sidebar .side-runs > .side-group")
            await expect(page.locator(f"#sidebar a.side-run[href='#/runs/{shelves.id}'] .side-live")).to_have_count(1)
            # The focus on a chat's "…" stays there while the side menu is painted again around it.
            await page.get_by_role("button", name="More for Plan the garden").focus()
            for run in (shelves, boxes, asking):
                manager.cancel(run.id)
            async with asyncio.timeout(_RUN_WAIT_S):
                for run in (shelves, *reading, boxes, *counting, asking):
                    ended: RunRecord = await manager.wait(run.id)
                    assert ended.status in {"done", "cancelled"}, ended
            await expect(chats.locator(":scope > .side-label")).to_have_text(["Pinned", "Today"])
            await expect(chats.locator(f".side-chat a.side-run[href='#/runs/{shelves.id}'] .side-age")).to_have_count(1)
            await expect(_titles(chats)).to_have_count(4)
            await expect(page.locator("#sidebar .side-live")).to_have_count(0)
            await expect(page.locator("#sidebar .side-needs")).to_have_count(0)
            await expect(page.get_by_role("button", name="More for Plan the garden")).to_be_focused()
            # The bots' list at rest shows Dot's age, no mark.
            await back_to_bots(page)
            dot = page.locator("#sidebar .side-bots .side-bot[data-bot='dot']")
            await expect(dot).to_have_attribute("data-state", "rest")
            await expect(dot.locator(".side-bot-meta .side-age")).to_have_count(1)
            await page.close()
        finally:
            await browser.close()
