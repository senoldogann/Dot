"""The web work log groups completed steps like Dot Next, live and on replay."""

# Test-change: Successful adjacent calls collapse together; running, failed and thought rows stand alone.

import asyncio
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pytest
from playwright.async_api import Locator, Page, async_playwright, expect

from dotagent.agent.manager import RunManager
from dotagent.config import load_default_config
from dotagent.evals.runner import SCRIPTED_MODEL, eval_config, eval_environment, scratch_home
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedCall, ScriptedTurn
from dotagent.llm.router import parse_model_ref
from dotagent.llm.types import ChatRequest, DeltaSink, ModelReply
from dotagent.runtime import Runtime, close_runtime, open_runtime
from dotagent.server import UI_SOURCE
from dotagent.server.app import create_app
from dotagent.server.context import ServerContext
from dotagent.server.daemon import DotServer, bind_listener, serving_config
from dotagent.server.links import ui_url
from dotagent.store.models import RunRecord
from dotagent.tools.shell import read_login_env

pytestmark = [pytest.mark.browser, pytest.mark.asyncio(loop_scope="module")]

TOKEN: str = "flow-fold-token"
_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider
WAIT_S: float = 30.0
_GOAL: str = "Fold the steps while it works."
_FIRST: str = "sleep 3; echo one"
_SECOND: str = "echo two"
_ANSWER: str = "The fold is still mine."
_SCRIPT: tuple[ScriptedTurn, ...] = (
    ScriptedTurn(text="", calls=(ScriptedCall(tool="shell", arguments={"command": _FIRST}),)),
    ScriptedTurn(text="", calls=(ScriptedCall(tool="shell", arguments={"command": _SECOND}),)),
    ScriptedTurn(text="", calls=(ScriptedCall(tool="finish", arguments={"answer": _ANSWER, "success": True}),)),
)


# A note written, then read: two calls whose mark (a file's) is the same and whose words (the path) are too.
_NOTE: str = "notes.txt"
_FILE_SCRIPT: tuple[ScriptedTurn, ...] = (
    ScriptedTurn(text="", calls=(ScriptedCall(tool="write_file", arguments={"path": _NOTE, "content": "one"}),)),
    ScriptedTurn(text="", calls=(ScriptedCall(tool="read_file", arguments={"path": _NOTE}),)),
    ScriptedTurn(text="", calls=(ScriptedCall(tool="finish", arguments={"answer": "Done.", "success": True}),)),
)


class _SecondReplyHeld(ScriptedProvider):
    """The script replays at once, but its second reply waits for the test: the run works, its first call reported,
    while the page is read and the group is clicked."""

    def __init__(self) -> None:
        super().__init__(_PROVIDER, _SCRIPT)
        self.calls: int = 0
        self.asked: asyncio.Queue[asyncio.Event] = asyncio.Queue()

    async def complete(self, request: ChatRequest, sink: DeltaSink) -> ModelReply:
        self.calls += 1
        if self.calls == 2:
            go: asyncio.Event = asyncio.Event()
            self.asked.put_nowait(go)
            await go.wait()
        return await super().complete(request, sink)

    async def release(self) -> None:
        """Let the reply the run waits for go."""
        async with asyncio.timeout(WAIT_S):
            (await self.asked.get()).set()


@asynccontextmanager
async def _served(model: ScriptedProvider) -> AsyncIterator[tuple[Runtime, RunManager, str]]:
    """A runtime in a throw-away home whose model is ``model``, its runs, and the address a real server serves it at."""
    with scratch_home() as home, eval_environment(home, {}):
        runtime: Runtime = await open_runtime(
            eval_config(load_default_config()),
            await read_login_env(load_default_config().shell.login_env_timeout_s, ()),
        )
        try:
            await runtime.router.register(_PROVIDER, model)
            manager: RunManager = RunManager(runtime)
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
                yield runtime, manager, f"http://127.0.0.1:{port}"
            finally:
                server.should_exit = True
                stopping.set()
                await serving
                await manager.shutdown()
        finally:
            await close_runtime(runtime)


async def _ended(manager: RunManager, run_id: str) -> RunRecord:
    """The run, once it is over."""
    async with asyncio.timeout(WAIT_S):
        return await manager.wait(run_id)


async def test_two_successful_steps_form_a_fold_when_both_finish(tmp_path) -> None:
    model = _SecondReplyHeld()
    async with _served(model) as (runtime, manager, address):
        run = await manager.start(
            _GOAL, "task", SCRIPTED_MODEL, None, UI_SOURCE, None, None, "standard", None, "yolo", False, ()
        )
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
            try:
                page = await browser.new_page(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
                await page.add_init_script(
                    "sessionStorage.setItem('dot.opened', '1'); localStorage.setItem('dot.work', 'steps')"
                )
                await page.goto(ui_url("127.0.0.1", int(address.rpartition(":")[2]), TOKEN))
                await page.goto(f"{address}/#/runs/{run.id}")
                group = page.locator(".timeline details.steps")
                await expect(group).to_have_count(0)
                first = page.locator(".timeline .tool").first
                await expect(first).to_be_visible()
                await first.locator("summary").click()
                await expect(first).to_have_js_property("open", True)
                await model.release()
                assert (await _ended(manager, run.id)).status == "done"
                await expect(page.locator(".timeline .answer")).to_contain_text(_ANSWER)
                await expect(group.locator(".steps-title")).to_have_text("Ran 2 commands")
                # The individual call the reader opened keeps its detail available when it joins a group.
                await expect(first).to_have_js_property("open", True)
                await expect(group).to_have_js_property("open", True)
                summary = group.locator(".steps-head")
                await summary.click()
                await expect(group).to_have_js_property("open", False)
                await expect(group.locator(".tool").first).to_be_hidden()
                await summary.press("Enter")
                await expect(group).to_have_js_property("open", True)
                await expect(group.locator(".tool-sum")).to_have_text([f"Ran {_FIRST}", f"Ran {_SECOND}"])
                await expect(group.locator(".steps-state [data-icon='terminal']")).to_have_count(1)
                await expect(group.locator(".tool-state [data-icon='terminal']")).to_have_count(2)
                await first.locator("summary").click()
                await page.screenshot(path=str(tmp_path / "steps-after-the-run-1280.png"))
                await page.reload()
                await expect(group).to_have_js_property("open", False)
                narrow = await browser.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
                await narrow.add_init_script(
                    "sessionStorage.setItem('dot.opened', '1'); localStorage.setItem('dot.work', 'steps')"
                )
                await narrow.goto(ui_url("127.0.0.1", int(address.rpartition(":")[2]), TOKEN))
                await narrow.goto(f"{address}/#/runs/{run.id}")
                await narrow.locator(".timeline .steps-head").click()
                await expect(narrow.locator(".timeline .tool").first).to_be_visible()
                await narrow.screenshot(path=str(tmp_path / "steps-after-the-run-390.png"))
            finally:
                await browser.close()


async def test_mixed_steps_are_said_in_call_order() -> None:
    model = ScriptedProvider(_PROVIDER, list(_FILE_SCRIPT))
    async with _served(model) as (runtime, manager, address):
        run = await manager.start(
            "Write the note, then read it.", "task", SCRIPTED_MODEL, None, UI_SOURCE, None, None, "standard", None,
            "yolo", False, (),
        )  # fmt: skip
        assert (await _ended(manager, run.id)).status == "done"
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
            try:
                page: Page = await browser.new_page(viewport={"width": 1280, "height": 900})
                await page.add_init_script(
                    "sessionStorage.setItem('dot.opened', '1'); localStorage.setItem('dot.work', 'steps')"
                )
                await page.goto(ui_url("127.0.0.1", int(address.rpartition(":")[2]), TOKEN))
                await page.goto(f"{address}/#/runs/{run.id}")
                group: Locator = page.locator(".timeline details.steps")
                await expect(group.locator(".steps-title")).to_have_text("Edited 1 file and read 1 file")
                await expect(group.locator(".steps-state [data-icon='hammer']")).to_have_count(1)
                await group.locator("summary.steps-head").click()
                await expect(group.locator(".tool-sum")).to_have_text([f"Edited {_NOTE}", f"Read {_NOTE}"])
                await expect(group.locator(".tool-state [data-icon='pencil']")).to_have_count(1)
                await expect(group.locator(".tool-state [data-icon='eye']")).to_have_count(1)
                # Complete the synthetic Mac calls in reverse order. A running row, a failure and a thought
                # each block a merge; a later successful result can join two groups at its original position.
                result = await page.evaluate(
                    """async () => {
                      const { stepGroups, thoughtRow, toolRow } = await import('/js/tools.js');
                      const log = document.createElement('div');
                      const groups = stepGroups(false);
                      const tools = ['desktop_act', 'desktop_snapshot', 'desktop_act', 'desktop_act', 'desktop_read'];
                      const rows = tools.map(tool => toolRow({ tool, args: {} }).node);
                      const failed = toolRow({ tool: 'desktop_act', args: {} });
                      failed.finish({ ok: false, text: 'Unavailable', images: [] });
                      const refused = toolRow({ tool: 'desktop_act', args: {} });
                      refused.finish({ ok: false, refused: true, text: 'Not allowed', images: [] });
                      const thought = thoughtRow('Thought').node;
                      log.append(...rows, failed.node, refused.node, thought);
                      [4, 3, 1, 0].forEach(index => groups.finish(rows[index], tools[index]));
                      const before = [...log.querySelectorAll('.steps-title')].map(node => node.textContent);
                      groups.finish(rows[2], tools[2]);
                      const body = log.querySelector('.steps-body');
                      return {
                        before,
                        after: log.querySelector('.steps-title').textContent,
                        order: [...body.children].map(node => rows.indexOf(node)),
                        failed: body.nextElementSibling === null && log.children[1] === failed.node,
                        refused: refused.node.querySelector('[data-icon="shield"]') !== null &&
                          refused.node.querySelector('.tool-problem') === null,
                        thought: log.lastElementChild === thought,
                        title: rows[0].querySelector('.tool-sum').textContent,
                        pointer: rows[0].querySelector('[data-icon="pointer"]') !== null,
                      };
                    }"""
                )
                assert result == {
                    "before": ["Took 2 steps on the Mac", "Took 2 steps on the Mac"],
                    "after": "Took 5 steps on the Mac",
                    "order": [0, 1, 2, 3, 4],
                    "failed": True,
                    "refused": True,
                    "thought": True,
                    "title": "Desktop act",
                    "pointer": True,
                }
            finally:
                await browser.close()
