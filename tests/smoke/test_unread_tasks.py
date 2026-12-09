"""Item 2756 (the owner's report of 2026-12-07): a task of a chat (a lane, item 2013) whose run ended unseen marks its
chat's row in the sidebar and counts in the unread chip, as no list holds a lane; the chat's Tasks mark the task; the
chip with one unread chat opens that chat instead of a list of one; opening the task marks it seen, and the chat's row
and the count clear."""

import asyncio
import re
import time
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import pytest_asyncio
from playwright.async_api import Browser, Locator, Page, async_playwright, expect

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
from dotagent.store.models import RunRecord, ThreadRecord, ThreadSummary
from dotagent.tools.meta import FINISH_TOOL

pytestmark = [pytest.mark.browser, pytest.mark.asyncio(loop_scope="module")]

TOKEN: str = "unread-tasks-token"
GARDEN: str = "Plan the garden."
SHELF: str = "Measure the shelf."
_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider
_RUNS: int = 2
_RUN_WAIT_S: float = 30.0
_MARK_WAIT_S: float = 10.0


def _finish() -> ScriptedTurn:
    return ScriptedTurn(
        text="", calls=(ScriptedCall(tool=FINISH_TOOL, arguments={"answer": "Done.", "success": True}),)
    )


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
    await built.router.register(_PROVIDER, ScriptedProvider(_PROVIDER, [_finish() for _ in range(_RUNS)]))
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


async def _ended(manager: RunManager, goal: str, thread_id: str | None) -> RunRecord:
    """``goal`` as a task on ``thread_id`` (a new chat for ``None``) that the scripted model finishes, once it is
    over."""
    run: RunRecord = await manager.start(
        goal, "task", SCRIPTED_MODEL, thread_id, "test", None, None, "standard", None, "ask", False, ()
    )
    async with asyncio.timeout(_RUN_WAIT_S):
        ended: RunRecord = await manager.wait(run.id)
    assert ended.status == "done", ended
    return ended


async def _until(runtime: Runtime, chat_id: str, unread: bool, tasks: list[str]) -> None:
    """Wait until the daemon lists the chat ``chat_id`` as ``unread`` with ``tasks`` unread: the page marks a chat
    without waiting for the answer."""
    deadline: float = time.monotonic() + _MARK_WAIT_S
    seen: list[ThreadSummary] = []
    while time.monotonic() < deadline:
        seen = [chat for chat in await runtime.store.list_thread_summaries(50) if chat.id == chat_id]
        if seen and seen[0].unread == unread and seen[0].unread_tasks == tasks:
            return
        await asyncio.sleep(0.1)
    raise AssertionError(f"the chat {chat_id} is not unread={unread} with tasks {tasks}: {seen}")


def _row(page: Page, title: str) -> Locator:
    return page.locator(".side-runs .side-chat").filter(has_text=title)


async def test_an_unread_task_marks_its_chat_until_it_is_opened(
    runtime: Runtime, served: tuple[RunManager, str], tmp_path: Path
) -> None:
    manager, address = served
    host, port = "127.0.0.1", int(address.rpartition(":")[2])
    garden: RunRecord = await _ended(manager, GARDEN, None)
    assert garden.thread_id is not None
    await runtime.store.see_thread(garden.thread_id, True)
    lane: ThreadRecord | None = await runtime.store.create_lane(garden.thread_id, SHELF, 3)
    assert lane is not None
    shelf: RunRecord = await _ended(manager, SHELF, lane.id)
    # No list holds the lane: its chat carries its unread end.
    await _until(runtime, garden.thread_id, False, [lane.id])
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
        try:
            page: Page = await browser.new_page(viewport={"width": 1280, "height": 800}, reduced_motion="reduce")
            errors: list[str] = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            await page.add_init_script("sessionStorage.setItem('dot.opened', '1')")
            await page.goto(ui_url(host, port, TOKEN))

            # The chat was read, its task was not: the chat's row wears the dot, and the chip counts it.
            row: Locator = _row(page, GARDEN)
            await expect(row.locator(".side-unread")).to_have_count(1)
            chip: Locator = page.locator(".side-unread-chip")
            await expect(chip).to_have_text("1 unread")
            filters: Locator = page.get_by_role("group", name="Chat filters")
            working = filters.get_by_role("button", name="Working", exact=True)
            await working.click()
            await expect(working).to_have_attribute("aria-pressed", "true")
            await expect(row).to_have_count(0)
            await expect(page.get_by_text("No chats are working.", exact=True)).to_be_visible()
            waiting = filters.get_by_role("button", name="Needs you", exact=True)
            await waiting.click()
            await expect(waiting).to_have_attribute("aria-pressed", "true")
            await expect(page.get_by_text("No chats need you.", exact=True)).to_be_visible()
            all_chats = filters.get_by_role("button", name="All", exact=True)
            await all_chats.click()
            await expect(all_chats).to_have_attribute("aria-pressed", "true")
            await expect(row).to_have_count(1)
            await page.screenshot(path=str(tmp_path / "unread-task-row.png"), animations="disabled")

            # With exactly one unread chat, the chip still filters. Only activating that row opens the chat.
            opening_url = page.url
            await chip.click()
            link: Locator = row.locator("a.side-run")
            await expect(chip).to_have_attribute("aria-pressed", "true")
            await expect(link).to_have_attribute("href", f"#/runs/{garden.id}")
            await expect(page).to_have_url(opening_url)
            await link.click()
            await expect(page).to_have_url(re.compile(f"#/runs/{garden.id}$"))
            await expect(link).to_have_attribute("aria-current", "page")
            await all_chats.click()
            await expect(chip).to_have_attribute("aria-pressed", "false")
            # Its Tasks mark the task that ended unseen.
            task: Locator = page.locator(f".chat-tasks .task-row[data-thread='{lane.id}']")
            await expect(task).to_have_attribute("data-unread", "true")
            await expect(task.locator(".task-unread")).to_have_count(1)
            await page.screenshot(path=str(tmp_path / "unread-task-tasks.png"), animations="disabled")

            # Opened, the task is seen: the chat's row and the count clear.
            await task.get_by_role("button", name=f"Open {SHELF}").click()
            await expect(page).to_have_url(re.compile(f"#/runs/{shelf.id}$"))
            await _until(runtime, garden.thread_id, False, [])
            await expect(row.locator(".side-unread")).to_have_count(0)
            await expect(chip).to_have_text("Unread")
            await expect(chip).to_have_attribute("aria-pressed", "false")
            assert errors == []
        finally:
            await browser.close()
