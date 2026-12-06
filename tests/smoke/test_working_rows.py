"""The sidebar says what works (item 122), as DotNext's rows do (item 1920): a chat at work wears the live mark, three
dots, where the row's time sits at rest, in Dot's All chats (the chats are one step in since item 2701; there is no
Working section); its name for a screen reader says what it waits on, and a chat stands for the run it delegated
instead of a row of its own (item 507); a chat whose run waits for an answer says "Needs you" in place of its age; Dot's
row on the list of bots says Needs you first, else the live mark; and once the runs end every row shows its age again.
Scripted runs wait in a shell command or on a question, served by a real server, wide and on a phone, light and dark."""

import asyncio
import re
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Literal

import pytest
import pytest_asyncio
from playwright.async_api import Browser, Locator, Page, async_playwright, expect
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
from dotagent.tools.context import DelegateOutcome
from dotagent.tools.meta import ASK_USER_TOOL

pytestmark = [pytest.mark.browser, pytest.mark.asyncio(loop_scope="module")]

TOKEN: str = "working-rows-token"
_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider
# Long enough for every look below; the runs are cancelled long before.
_WAIT_COMMAND: str = "sleep 300"
_STEP_WAIT_S: float = 20.0
_RUN_WAIT_S: float = 30.0
# The units of the time worked: seconds under a minute, minutes under an hour, then hours and minutes.
_SHOTS: tuple[tuple[int, Literal["light", "dark"]], ...] = (
    (1280, "light"),
    (1280, "dark"),
    (390, "light"),
    (390, "dark"),
)


def _turn(tool: str, arguments: dict[str, str]) -> ScriptedTurn:
    return ScriptedTurn(text="", calls=(ScriptedCall(tool=tool, arguments=arguments),))


def _script() -> list[ScriptedTurn]:
    """The model's turns in the order the runs ask for them: the chat that works, the run it delegated, the chat that
    asks a question. A cancelled run asks for no more."""
    wait: ScriptedTurn = _turn("shell", {"command": _WAIT_COMMAND})
    return [wait, wait, _turn(ASK_USER_TOOL, {"question": "Which shelf?", "wait": True})]


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def runtime(tmp_path_factory: pytest.TempPathFactory) -> AsyncIterator[Runtime]:
    """A runtime in a throw-away home whose runs wait for the answers to their questions, on the scripted model."""
    home: Path = tmp_path_factory.mktemp("home")
    (home / "config.toml").write_text(
        f'[browser]\nheadless = true\n\n[models]\nmain = "{SCRIPTED_MODEL}"\n\n[agent]'
        '\ngoal_mode = false\nquestions = "wait"',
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


async def _child_of(runtime: Runtime, parent_id: str) -> RunRecord:
    """The run delegated by ``parent_id``, once the manager has stored it."""
    deadline: float = time.monotonic() + _STEP_WAIT_S
    while time.monotonic() < deadline:
        for run in await runtime.store.list_runs(100, None):
            if run.parent_run_id == parent_id:
                return run
        await asyncio.sleep(0.1)
    raise AssertionError(f"run {parent_id} delegated nothing in {_STEP_WAIT_S} s")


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
    await page.goto(ui_url(host, port, TOKEN))
    if width < 860:
        await page.get_by_role("button", name="Show sidebar").click()
    return page


async def test_a_working_chat_and_the_working_runs_say_working_and_how_long_wide_and_on_a_phone(
    runtime: Runtime, served: tuple[RunManager, str], tmp_path: Path
) -> None:
    manager, address = served
    working: RunRecord = await manager.start(
        "Count the files", "task", SCRIPTED_MODEL, None, "test", None, None, "standard", None, "yolo", False, ()
    )
    await _first_tool_call(runtime, working.id)
    delegation: asyncio.Task[DelegateOutcome] = asyncio.create_task(
        manager.delegate(working.id, "Scan the catalogue", "task", None, None)
    )
    delegated: RunRecord = await _child_of(runtime, working.id)
    await _first_tool_call(runtime, delegated.id)
    asking: RunRecord = await manager.start(
        "Pick a shelf", "task", SCRIPTED_MODEL, None, "test", None, None, "standard", None, "ask", False, ()
    )
    await _pending_question(runtime, asking.id)
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
        try:
            for width, scheme in _SHOTS:
                page: Page = await _open_sidebar(browser, address, width, scheme)
                sidebar: Locator = page.locator("#sidebar")
                # The list of bots says it at Dot's row, the only bot with chats here: Needs you while a chat waits
                # for an answer (item 836), which one does here, else the live mark while one works; no sections.
                dot: Locator = sidebar.locator(".side-bots .side-bot[data-bot='dot']")
                await expect(dot).to_have_attribute("data-state", "needs")
                await expect(dot.locator(".side-bot-meta .side-needs")).to_have_text("Needs you")
                await expect(dot.locator(".side-live")).to_have_count(0)
                await expect(sidebar.locator("[data-section=waiting], [data-section=working]")).to_have_count(0)
                await open_all_chats(page)
                # The chat at work (item 202), with the live mark where its time stands, its name saying it waits on the
                # run it delegated (item 2010) rather than giving it a row of its own.
                busy: Locator = sidebar.locator(f".side-chat a.side-run[href='#/runs/{working.id}']")
                await expect(busy.locator(".side-chat-meta .side-live")).to_have_count(1)
                await expect(busy.locator(".side-chat-meta .side-live > span")).to_have_count(3)
                await expect(busy).to_have_attribute("aria-label", re.compile("Waiting for 1 helper…"))
                await expect(sidebar.locator(".side-children")).to_have_count(0)
                # "Working…" is the line of a chat with no helper to wait on, and the two never stand in one row; the
                # chat at work wears the mark in its age's place.
                await expect(busy.locator(".side-chat-working")).to_have_count(0)
                await expect(busy.locator(".side-age")).to_have_count(0)
                # The one that waits says Needs you in place of its age and of the live mark (item 836), among its days.
                waiting: Locator = sidebar.locator(f".side-chat a.side-run[href='#/runs/{asking.id}']")
                await expect(waiting.locator(".side-chat-meta .side-needs")).to_have_text("Needs you")
                await expect(waiting.locator(".side-age")).to_have_count(0)
                await expect(waiting.locator(".side-live")).to_have_count(0)
                # Both stand among the days, so there are chats to choose for deletion: Select is offered.
                await expect(sidebar.get_by_role("button", name="Select", exact=True)).to_be_visible()
                await page.screenshot(path=str(tmp_path / f"working-{width}-{scheme}.png"))
                await page.close()
            # A step kept for the owner while the run goes on (item 482) makes its chat wait and work at once: it stands
            # once, saying what waits (item 836's pre-push review: it stood with what works too); pinned, it says so
            # under Pinned, and once the step is answered its row is what works again.
            assert working.thread_id is not None
            kept: ApprovalRecord = await runtime.store.create_kept_approval(
                working.id,
                "write_file",
                "Write notes.md",
                "handoff",
                {
                    "tool": "write_file",
                    "kind": "write",
                    "risk": "medium",
                    "target": "notes.md",
                    "amount": None,
                    "flags": [],
                },
                "digest-836",
                time.time() + 3600,
                working.thread_id,
                None,
            )
            page = await _open_sidebar(browser, address, 1280, "light")
            sidebar = page.locator("#sidebar")
            await open_all_chats(page)
            rows: Locator = sidebar.locator(f"a.side-run[href='#/runs/{working.id}']")
            await expect(rows).to_have_count(1)
            await expect(rows.locator(".side-chat-meta .side-needs")).to_have_text("Needs you")
            # It wears no live mark, though its run goes on: what waits for the owner comes first.
            await expect(rows.locator(".side-live")).to_have_count(0)
            await page.get_by_role("button", name="More for Count the files").click()
            await page.get_by_role("menuitem", name="Pin").click()
            pinned: Locator = sidebar.locator(".side-runs > .side-group").first.locator(
                f"a.side-run[href='#/runs/{working.id}']"
            )
            await expect(pinned.locator(".side-chat-meta .side-needs")).to_have_text("Needs you")
            await expect(rows).to_have_count(1)
            await page.evaluate(
                "async (id) => { const { api } = await import('/js/api.js');"
                " await api.post(`/approvals/${id}/decision`, { approve: false }); }",
                kept.id,
            )
            await expect(pinned.locator(".side-needs")).to_have_count(0)
            await expect(pinned.locator(".side-live")).to_have_count(1)
            # It works again, and its helper still does: its name is the one of a chat that waits on a helper.
            await expect(pinned).to_have_attribute("aria-label", re.compile("Waiting for 1 helper…"))
            await expect(rows).to_have_count(1)
            await page.close()
            for run in (delegated, working, asking):
                manager.cancel(run.id)
            async with asyncio.timeout(_RUN_WAIT_S):
                for run in (delegated, working, asking):
                    ended: RunRecord = await manager.wait(run.id)
                    assert ended.status == "cancelled", ended
                assert (await delegation).run.status == "cancelled"
            # Once nothing works, every chat shows its age again, and so does Dot's row on the list of bots.
            page = await _open_sidebar(browser, address, 1280, "light")
            dot = page.locator("#sidebar .side-bots .side-bot[data-bot='dot']")
            await expect(dot).to_have_attribute("data-state", "rest")
            await expect(dot.locator(".side-bot-meta .side-age")).to_have_count(1)
            await open_all_chats(page)
            await expect(page.locator("#sidebar .side-runs a.side-run .side-age")).to_have_count(2)
            await expect(page.locator("#sidebar .side-live")).to_have_count(0)
            await expect(page.locator("#sidebar .side-needs")).to_have_count(0)
            await back_to_bots(page)
            await page.close()
        finally:
            await browser.close()
