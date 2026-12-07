"""An agent's words and the chat that handed it a part (item 2677, the owner's shot of 2026-12-05: "Message from
Research Desk" and "2 helpers · 2 done · 3m 54s" stood in the transcript): the conversation draws neither the agent's
row nor a "Message from Scout" row, whatever it shows of the work, wide and on a phone's width; the agent's answer
reaches the run that handed it the part, which answers with it. The agent's run carries its name in its queued event,
which names its row while it asks the reader something. Measured in Chrome on real runs of a scripted model. A helper an
agent's own run delegated to carries the agent's id (item 553) but is no message to it: it is named "Helper 1".

An agent's run that ends failed or stopped has no answer to show, so the chat says it in one line (item 2719): "Scout
failed" or "Scout was stopped", and no line when a work order's report tells the attempt's end. The line stays in the
earlier turn once the owner writes again (item 2738): the earlier turns draw it from the chat's helpers' runs, which the
daemon lists with their bots' names, whether or not the page follows the bots' runs.
"""

import asyncio
import re
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

import pytest
from playwright.async_api import Browser, Page, async_playwright, expect

from dotagent.agent.manager import RunManager
from dotagent.agent.work_report import WORK_REPORT_SOURCE, WorkReport
from dotagent.config import load_config
from dotagent.core.errors import EvalError
from dotagent.core.paths import ensure_layout
from dotagent.evals.runner import SCRIPTED_MODEL
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedCall, ScriptedTurn
from dotagent.llm.router import parse_model_ref
from dotagent.llm.types import ChatRequest, DeltaSink, ModelReply
from dotagent.runtime import Runtime, build_runtime, close_runtime
from dotagent.server.app import create_app
from dotagent.server.context import ServerContext
from dotagent.server.daemon import DotServer, bind_listener, serving_config
from dotagent.server.links import ui_url
from dotagent.store.db import Store
from dotagent.store.models import NO_PICKS, AgentRecord, RunRecord
from dotagent.tools.meta import FINISH_TOOL

pytestmark = [pytest.mark.browser, pytest.mark.asyncio]

TOKEN: str = "agent-said-token"
_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider
_REPLY: str = "Three sources agree: the launch moved to **May**."
_TURNS: tuple[ScriptedTurn, ...] = (
    # Dot hands the part to Scout; Scout's run answers; Dot answers with what it got.
    ScriptedTurn(
        text="", calls=(ScriptedCall(tool="message_agent", arguments={"agent": "Scout", "message": "Check the date"}),)
    ),
    ScriptedTurn(text="", calls=(ScriptedCall(tool=FINISH_TOOL, arguments={"answer": _REPLY, "success": True}),)),
    ScriptedTurn(text="", calls=(ScriptedCall(tool=FINISH_TOOL, arguments={"answer": "It is May.", "success": True}),)),
)


@pytest.fixture
def own_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home: Path = tmp_path / "home"
    monkeypatch.setenv("DOT_HOME", str(home))
    monkeypatch.setenv("DOT_CHROME_DIR", str(tmp_path / "chrome"))
    ensure_layout()
    return home


@asynccontextmanager
async def _served(home: Path, provider: ScriptedProvider) -> AsyncIterator[tuple[RunManager, Runtime, str, int]]:
    """A daemon whose scripted model (``provider``) hands a part to Scout, which answers, and then answers itself: its
    run manager, address and port."""
    (home / "config.toml").write_text(
        f'[browser]\nheadless = true\n\n[models]\nmain = "{SCRIPTED_MODEL}"\n\n[agent]\ngoal_mode = false',
        encoding="utf-8",
    )
    runtime: Runtime = await build_runtime(load_config(home / "config.toml"))
    await runtime.router.register(_PROVIDER, provider)
    await runtime.store.create_agent(
        "Scout", "Finds and checks sources", "Check every date twice.", SCRIPTED_MODEL, None, "yolo", (), None, None
    )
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
            yield manager, runtime, f"http://127.0.0.1:{port}", port
        finally:
            server.should_exit = True
            stopping.set()
            await serving
    finally:
        await manager.shutdown()
        await close_runtime(runtime)


async def test_the_agents_answer_reaches_the_run_and_is_no_row_of_the_conversation(
    own_home: Path, tmp_path: Path
) -> None:
    async with _served(own_home, ScriptedProvider(_PROVIDER, list(_TURNS))) as (manager, runtime, address, port):
        run: RunRecord = await manager.start(
            "When is the launch?", "task", SCRIPTED_MODEL, None, "test", None, None, "standard", None, "yolo", False, ()
        )
        async with asyncio.timeout(30):
            assert (await manager.wait(run.id)).status == "done"
        scout: AgentRecord = next(agent for agent in await runtime.store.list_agents() if agent.name == "Scout")
        children: list[RunRecord] = await runtime.store.list_child_runs(run.id)
        queued = [
            event for child in children for event in await runtime.store.events_of_kind(child.id, "run_queued", 1)
        ]
        assert [(event.data["agent_id"], event.data["agent_name"]) for event in queued] == [(scout.id, "Scout")]
        # What Scout answered reached the run that asked it: only what the conversation draws changed.
        assert [child.result for child in children] == [_REPLY]
        async with async_playwright() as playwright:
            browser: Browser = await playwright.chromium.launch(channel="chrome", headless=True)
            try:
                for width, work in ((1280, "steps"), (390, "status"), (390, "messages")):
                    page: Page = await browser.new_page(
                        viewport={"width": width, "height": 900}, reduced_motion="reduce"
                    )
                    await page.add_init_script("sessionStorage.setItem('dot.opened', '1')")
                    await page.add_init_script(f"localStorage.setItem('dot.work', '{work}')")
                    await page.goto(ui_url("127.0.0.1", port, TOKEN))
                    await page.goto(f"{address}/#/runs/{run.id}")
                    await expect(page.locator(".answer .prose").last).to_have_text("It is May.")
                    # The agent's row is named by its name, before what it was asked (item 669), for the time it asks
                    # the reader something; otherwise the conversation leaves it out.
                    await expect(page.locator(".child-row .child-name")).to_have_text("Scout")
                    await expect(page.locator(".run-thread details.child")).to_be_hidden()
                    await expect(page.locator(".agent-said")).to_have_count(0)
                    await expect(page.locator(".run-thread")).not_to_contain_text("Message from")
                    # Nothing is on its way once the part arrived.
                    await expect(page.locator(".agent-handoff")).to_have_count(0)
                    await page.screenshot(path=str(tmp_path / f"said-{width}-{work}.png"))
                    await page.close()
            finally:
                await browser.close()


# Scout's own run delegates a part; the helper reports; Scout answers.
_SCOUT_DELEGATES: tuple[ScriptedTurn, ...] = (
    ScriptedTurn(text="", calls=(ScriptedCall(tool="delegate", arguments={"goal": "Count the sources"}),)),
    ScriptedTurn(text="", calls=(ScriptedCall(tool=FINISH_TOOL, arguments={"answer": "Seven.", "success": True}),)),
    ScriptedTurn(
        text="", calls=(ScriptedCall(tool=FINISH_TOOL, arguments={"answer": "Seven sources.", "success": True}),)
    ),
)


async def test_a_helper_of_an_agents_own_run_is_a_helper_and_says_nothing_as_the_agent(own_home: Path) -> None:
    async with _served(own_home, ScriptedProvider(_PROVIDER, list(_SCOUT_DELEGATES))) as (
        manager,
        runtime,
        address,
        port,
    ):
        scout: AgentRecord = next(agent for agent in await runtime.store.list_agents() if agent.name == "Scout")
        run: RunRecord = await manager.start_for_agent(
            scout, "How many sources?", "task", None, None, "test", None, "standard", None, "yolo", False, (), NO_PICKS
        )
        async with asyncio.timeout(30):
            assert (await manager.wait(run.id)).status == "done"
        queued = [
            event
            for child in await runtime.store.list_child_runs(run.id)
            for event in await runtime.store.events_of_kind(child.id, "run_queued", 1)
        ]
        assert [(event.data["agent_id"], event.data["agent_name"]) for event in queued] == [(scout.id, None)]
        async with async_playwright() as playwright:
            browser: Browser = await playwright.chromium.launch(channel="chrome", headless=True)
            try:
                page: Page = await browser.new_page(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
                await page.add_init_script("sessionStorage.setItem('dot.opened', '1')")
                await page.goto(ui_url("127.0.0.1", port, TOKEN))
                await page.goto(f"{address}/#/runs/{run.id}")
                await expect(page.locator(".answer .prose").last).to_have_text("Seven sources.")
                await expect(page.locator(".child-row .child-name")).to_have_text("Helper 1")
                await expect(page.locator(".run-thread details.child")).to_be_hidden()
                await expect(page.locator(".agent-said")).to_have_count(0)
                await page.close()
            finally:
                await browser.close()


# A report as an agent writes one (the owner's shot of 2026-12-07 showed its marks raw): bold words and a list.
_REPORT_MARKDOWN: str = "Three sources agree: **May 12**.\n\n- The press page\n- The `launch.md` notes"


class _ReportingProvider(ScriptedProvider):
    """The script of :data:`_TURNS` whose last turn, the lead's answer, first stores the note a work order's attempt
    sends its lead (item 2451), naming Scout's run as the attempt: written while the lead works, as the desk writes it,
    after Scout's run ended."""

    def __init__(self) -> None:
        super().__init__(_PROVIDER, list(_TURNS))
        self.store: Store | None = None
        self.lead_run_id: str | None = None
        self.agent_id: str = ""

    async def complete(self, request: ChatRequest, sink: DeltaSink) -> ModelReply:
        if self._served == len(_TURNS) - 1:
            assert self.store is not None and self.lead_run_id is not None
            (attempt,) = await self.store.list_child_runs(self.lead_run_id)
            report: WorkReport = WorkReport(
                order_id="wo_1",
                order_title="Check the launch date",
                agent="Scout",
                agent_id=self.agent_id,
                ended_as="done",
                report=_REPORT_MARKDOWN,
                attempt_run_id=attempt.id,
            )
            await self.store.add_event(
                self.lead_run_id,
                "steer",
                {
                    "text": "[Note from Dot: work order wo_1 ...]",
                    "files": [],
                    "vouches": False,
                    # The attempt read pages (item 2760): its words are drawn with the chat's Markdown all the same.
                    "tainted": True,
                    "reaction": "note",
                    "of_dot": True,
                    "source": WORK_REPORT_SOURCE,
                    **report.model_dump(),
                },
            )
        return await super().complete(request, sink)


async def test_a_work_orders_attempt_is_told_by_its_report_alone(own_home: Path) -> None:
    """A work order's attempt that came back (item 2588, the owner's shot of 2026-12-04): the report says who did which
    order and how it ended, as Dot's note in the chat, and no "Message from" row of the attempt's run stands beside it
    (item 2677 draws none at all). Scout's run stands for the attempt here, the lead's note naming it."""
    provider: _ReportingProvider = _ReportingProvider()
    async with _served(own_home, provider) as (manager, runtime, address, port):
        provider.store = runtime.store
        scout: AgentRecord = next(agent for agent in await runtime.store.list_agents() if agent.name == "Scout")
        provider.agent_id = scout.id
        run: RunRecord = await manager.start(
            "When is the launch?", "task", SCRIPTED_MODEL, None, "test", None, None, "standard", None, "yolo", False, ()
        )
        provider.lead_run_id = run.id
        async with asyncio.timeout(30):
            assert (await manager.wait(run.id)).status == "done"
        async with async_playwright() as playwright:
            browser: Browser = await playwright.chromium.launch(channel="chrome", headless=True)
            try:
                page: Page = await browser.new_page(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
                await page.add_init_script("sessionStorage.setItem('dot.opened', '1')")
                await page.goto(ui_url("127.0.0.1", port, TOKEN))
                await page.goto(f"{address}/#/runs/{run.id}")
                await expect(page.locator(".answer .prose").last).to_have_text("It is May.")
                card = page.locator(".work-report")
                await expect(card.locator(".report-note-title")).to_have_text(
                    "Scout finished: Check the launch date · waits for review"
                )
                await expect(page.locator(".agent-said")).to_have_count(0)
                # Its line is laid out as the chat's other cards (item 2760): Scout's face, the line on one line, the
                # chevron at its end.
                await expect(card.locator(".report-note-head > .report-note-face .avatar")).to_have_count(1)
                await expect(card.locator(".report-note-title")).to_have_css("white-space", "nowrap")
                # Opened, the agent's words are drawn with the chat's Markdown: bold, code and a list, no marks.
                await card.locator(".report-note-head").click()
                body = card.locator(".report-note-body")
                await expect(body.locator("strong")).to_have_text("May 12")
                await expect(body.locator("li")).to_have_text(["The press page", "The launch.md notes"])
                await expect(body).not_to_contain_text("**")
                await expect(body).not_to_contain_text("- The")
                # Who worked on it, in the side panel's earlier bots: Scout by name, never its provider or model.
                await page.evaluate("localStorage.setItem('dot.inspector', 'on')")
                await page.reload()
                shown = page.locator(".inspector-list")
                await shown.get_by_role("button", name=re.compile("^Previous bots")).click()
                row = shown.locator(".agent-row")
                await expect(row.locator(".agent-title")).to_have_text("Scout")
                await expect(row.locator(".agent-job")).to_have_text("Check the date")
                await expect(row.locator(".provider-mark")).to_have_count(0)
                await expect(row).not_to_contain_text("scripted")
                await page.close()
            finally:
                await browser.close()


class _ScoutEnds(ScriptedProvider):
    """The lead hands the part to Scout and answers once Scout's run ended; Scout's run ends otherwise than done: its
    model breaks (``failed``) or waits until the test stops its run (``stopped``). With ``reports`` the lead's last turn
    first stores the note a work order's attempt sends its lead, naming Scout's run (item 2451)."""

    def __init__(self, how: Literal["failed", "stopped"], reports: bool) -> None:
        super().__init__(_PROVIDER, [_TURNS[0], _TURNS[2]])
        self._how: Literal["failed", "stopped"] = how
        self._reports: bool = reports
        self._asked: int = 0
        self.working: asyncio.Event = asyncio.Event()
        self.store: Store | None = None
        self.lead_run_id: str | None = None

    async def complete(self, request: ChatRequest, sink: DeltaSink) -> ModelReply:
        self._asked += 1
        if self._asked == 2:
            if self._how == "failed":
                raise EvalError("Scout's model broke", {"model": request.model})
            self.working.set()
            await asyncio.Event().wait()
        if self._asked == 3 and self._reports:
            assert self.store is not None and self.lead_run_id is not None
            (attempt,) = await self.store.list_child_runs(self.lead_run_id)
            report: WorkReport = WorkReport(
                order_id="wo_1",
                order_title="Check the launch date",
                agent="Scout",
                agent_id="agent_scout",
                ended_as="failed",
                report="",
                attempt_run_id=attempt.id,
            )
            await self.store.add_event(
                self.lead_run_id,
                "steer",
                {
                    "text": "[Note from Dot: work order wo_1 ...]",
                    "files": [],
                    "vouches": False,
                    "tainted": False,
                    "reaction": "note",
                    "of_dot": True,
                    "source": WORK_REPORT_SOURCE,
                    **report.model_dump(),
                },
            )
        return await super().complete(request, sink)


async def _agent_ended(own_home: Path, provider: _ScoutEnds, lines: list[str], report_titles: int) -> None:
    """Start the lead's run on ``provider``, let Scout's run end as it does, and read the chat in every way of showing
    the work, wide and on a phone's width: ``lines`` are the lines that say an agent's run ended (each its text), and
    ``report_titles`` the work order's notes."""
    async with _served(own_home, provider) as (manager, runtime, address, port):
        provider.store = runtime.store
        run: RunRecord = await manager.start(
            "When is the launch?", "task", SCRIPTED_MODEL, None, "test", None, None, "standard", None, "yolo", False, ()
        )
        provider.lead_run_id = run.id
        if provider._how == "stopped":
            async with asyncio.timeout(30):
                await provider.working.wait()
            (scout_run,) = await runtime.store.list_child_runs(run.id)
            manager.cancel(scout_run.id)
        async with asyncio.timeout(30):
            assert (await manager.wait(run.id)).status == "done"
        (scout_run,) = await runtime.store.list_child_runs(run.id)
        assert scout_run.status == ("failed" if provider._how == "failed" else "cancelled")
        async with async_playwright() as playwright:
            browser: Browser = await playwright.chromium.launch(channel="chrome", headless=True)
            try:
                for width, work in ((1280, "steps"), (390, "status"), (390, "messages")):
                    page: Page = await browser.new_page(
                        viewport={"width": width, "height": 900}, reduced_motion="reduce"
                    )
                    await page.add_init_script("sessionStorage.setItem('dot.opened', '1')")
                    await page.add_init_script(f"localStorage.setItem('dot.work', '{work}')")
                    await page.goto(ui_url("127.0.0.1", port, TOKEN))
                    await page.goto(f"{address}/#/runs/{run.id}")
                    await expect(page.locator(".answer .prose").last).to_have_text("It is May.")
                    # The helper's row stays out of the conversation; the line is all it says of the run.
                    await expect(page.locator(".run-thread details.child")).to_be_hidden()
                    ended = page.locator(".run-thread [data-agent-ended]")
                    await expect(ended).to_have_count(len(lines))
                    for index, line in enumerate(lines):
                        await expect(ended.nth(index)).to_have_text(line)
                        await expect(ended.nth(index)).to_be_visible()
                    await expect(page.locator(".run-thread .report-note-title")).to_have_count(report_titles)
                    await expect(page.locator(".run-thread")).not_to_contain_text("Message from")
                    await page.close()
            finally:
                await browser.close()


async def test_an_agents_run_that_failed_is_one_line_of_the_chat(own_home: Path) -> None:
    await _agent_ended(own_home, _ScoutEnds("failed", reports=False), ["Scout failed"], 0)


async def test_an_agents_run_that_was_stopped_is_one_line_of_the_chat(own_home: Path) -> None:
    await _agent_ended(own_home, _ScoutEnds("stopped", reports=False), ["Scout was stopped"], 0)


async def test_a_failed_work_order_attempt_is_told_by_its_report_alone(own_home: Path) -> None:
    await _agent_ended(own_home, _ScoutEnds("failed", reports=True), [], 1)


class _ScoutFailsThenTheOwnerWrites(ScriptedProvider):
    """The script of the failed Scout run :class:`_ScoutEnds` plays, and answers for every call after it: the lead's
    answer, the message the owner writes into the chat after it, and whatever the learning loop asks (item 2738): the
    turn before the last keeps its line."""

    def __init__(self) -> None:
        super().__init__(_PROVIDER, [_TURNS[0], *(_TURNS[2],) * 12])
        self._asked: int = 0

    async def complete(self, request: ChatRequest, sink: DeltaSink) -> ModelReply:
        self._asked += 1
        if self._asked == 2:
            raise EvalError("Scout's model broke", {"model": request.model})
        return await super().complete(request, sink)


async def test_a_failed_agents_line_stays_in_the_earlier_turn(own_home: Path) -> None:
    """The line stays in the earlier turn after a new message (item 2738): the lead's run handed Scout a part and Scout
    failed; the owner writes again, and the turn before the one opened at says so from the chat's helpers, with the
    helpers' own events not read at all."""
    async with _served(own_home, _ScoutFailsThenTheOwnerWrites()) as (manager, runtime, address, port):
        run: RunRecord = await manager.start(
            "When is the launch?", "task", SCRIPTED_MODEL, None, "test", None, None, "standard", None, "yolo", False, ()
        )
        async with asyncio.timeout(30):
            assert (await manager.wait(run.id)).status == "done"
        (scout_run,) = await runtime.store.list_child_runs(run.id)
        assert scout_run.status == "failed"
        follow: RunRecord = await manager.start(
            "And the time?",
            "task",
            SCRIPTED_MODEL,
            run.thread_id,
            "test",
            None,
            None,
            "standard",
            None,
            "yolo",
            False,
            (),
        )
        async with asyncio.timeout(30):
            assert (await manager.wait(follow.id)).status == "done"
        async with async_playwright() as playwright:
            browser: Browser = await playwright.chromium.launch(channel="chrome", headless=True)
            try:
                page: Page = await browser.new_page(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
                await page.add_init_script("sessionStorage.setItem('dot.opened', '1')")
                await page.goto(ui_url("127.0.0.1", port, TOKEN))
                await page.goto(f"{address}/#/runs/{follow.id}")
                await expect(page.locator(".answer .prose").last).to_have_text("It is May.")
                # The earlier turn says it, and the turn the page is opened at, which delegated nothing, says it not.
                ended = page.locator(".run-thread [data-agent-ended]")
                await expect(ended).to_have_count(1)
                await expect(ended).to_have_text("Scout failed")
                await expect(page.locator(".history .turn [data-agent-ended]")).to_have_text("Scout failed")
                await expect(page.locator(".run-thread .timeline [data-agent-ended]")).to_have_count(0)
                await page.close()
            finally:
                await browser.close()
