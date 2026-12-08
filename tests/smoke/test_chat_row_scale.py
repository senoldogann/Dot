"""The rows of the chat stand on one scale (item 2940, the owner's ask of 2026-12-08): the mark that leads a row, the
chevron at its end, the face of Dot or of a bot in a row and the words of every row are the same size wherever they are
drawn, and Settings › Appearance's interface size moves all of them together.

A scripted run keeps a command, writes a file, hands a part to a helper, hears a helper's late report and ends with
words that need the owner; the page draws it with the steps shown, and a helper's row is shown as it is while it asks.
Measured in Chrome on a real server; no model is called."""

import asyncio
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from playwright.async_api import Browser, Page, async_playwright, expect

from dotagent.agent.manager import RunManager
from dotagent.config import load_config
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
from dotagent.store.models import RunRecord
from dotagent.tools.delegate import DELEGATE_TOOL
from dotagent.tools.meta import FINISH_TOOL

pytestmark = [pytest.mark.browser, pytest.mark.asyncio]

TOKEN: str = "chat-row-scale-token"
_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider
_REPORT: dict[str, object] = {
    "text": "[system note] The agent X Radar kept working in the background",
    "files": [],
    "vouches": False,
    "tainted": False,
    "reaction": "note",
    "of_dot": True,
    "source": "helper_report",
    "helper_run_id": "run_late",
    "report": "Three accounts moved.",
    "agent_id": "agt_radar",
    "agent_name": "X Radar",
}
_TURNS: tuple[ScriptedTurn, ...] = (
    ScriptedTurn(
        text="Looking at the folder first.",
        calls=(
            ScriptedCall(tool="shell", arguments={"command": "ls"}),
            ScriptedCall(tool="write_file", arguments={"path": "notes/summary.md", "content": "# Notes\n"}),
        ),
    ),
    ScriptedTurn(text="", calls=(ScriptedCall(tool=DELEGATE_TOOL, arguments={"goal": "Read the first shelf"}),)),
    ScriptedTurn(
        text="", calls=(ScriptedCall(tool=FINISH_TOOL, arguments={"answer": "Forty books.", "success": True}),)
    ),
    ScriptedTurn(
        text="",
        calls=(
            ScriptedCall(
                tool=FINISH_TOOL,
                arguments={
                    "answer": "Done.\n\n```bash\nls\n```",
                    "success": True,
                    "needs_from_user": "Which file next?",
                },
            ),
        ),
    ),
)

# The computed box of every drawn node of a selector, in pixels, and the computed words of the first one.
_BOXES: str = """(selector) => [...document.querySelectorAll(selector)]
  .filter((node) => node.getBoundingClientRect().width > 0)
  .map((node) => {
    const box = node.getBoundingClientRect();
    return [Math.round(box.width * 100) / 100, Math.round(box.height * 100) / 100];
  })"""
_WORDS: str = """(selector) => { const node = [...document.querySelectorAll(selector)]
  .find((candidate) => candidate.getBoundingClientRect().width > 0);
  const style = getComputedStyle(node);
  return [style.fontSize, style.fontWeight, style.fontFamily]; }"""


class _Late(ScriptedProvider):
    """The scripted model, which hears a helper's late report between its steps, as a run at work does."""

    def __init__(self, runtime: Runtime) -> None:
        super().__init__(_PROVIDER, list(_TURNS))
        self._runtime: Runtime = runtime
        self._calls: int = 0

    async def complete(self, request: ChatRequest, sink: DeltaSink) -> ModelReply:
        self._calls += 1
        if self._calls == 2:
            (run,) = await self._runtime.store.list_runs(1, None)
            await self._runtime.store.add_event(run.id, "steer", _REPORT)  # type: ignore[arg-type]
        return await super().complete(request, sink)


@pytest.fixture
def own_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home: Path = tmp_path / "home"
    monkeypatch.setenv("DOT_HOME", str(home))
    monkeypatch.setenv("DOT_CHROME_DIR", str(tmp_path / "chrome"))
    ensure_layout()
    return home


@asynccontextmanager
async def _served(home: Path) -> AsyncIterator[tuple[RunManager, str, int]]:
    (home / "config.toml").write_text(
        f'[browser]\nheadless = true\n\n[models]\nmain = "{SCRIPTED_MODEL}"\n\n[agent]\ngoal_mode = false',
        encoding="utf-8",
    )
    runtime: Runtime = await build_runtime(load_config(home / "config.toml"))
    await runtime.router.register(_PROVIDER, _Late(runtime))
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
            yield manager, f"http://127.0.0.1:{port}", port
        finally:
            server.should_exit = True
            stopping.set()
            await serving
    finally:
        await manager.shutdown()
        await close_runtime(runtime)


async def _open(browser: Browser, address: str, port: int, run: RunRecord) -> Page:
    page: Page = await browser.new_page(viewport={"width": 1440, "height": 1400}, reduced_motion="reduce")
    await page.add_init_script("sessionStorage.setItem('dot.opened', '1'); localStorage.setItem('dot.work', 'steps')")
    await page.goto(ui_url("127.0.0.1", port, TOKEN))
    await page.goto(f"{address}/#/runs/{run.id}")
    await expect(page.locator(".answer")).to_be_visible()
    # A helper's row is out of the conversation unless it asks; it is drawn as it is while it asks.
    await page.evaluate(
        "document.querySelectorAll('details.child').forEach((row) => row.setAttribute('data-asking', ''))"
    )
    await page.evaluate("document.querySelectorAll('details').forEach((fold) => { fold.open = true; })")
    return page


async def test_the_marks_faces_and_words_of_the_rows_are_one_size_each(own_home: Path) -> None:
    async with _served(own_home) as (manager, address, port):
        run: RunRecord = await manager.start(
            "Look at the folder", "task", SCRIPTED_MODEL, None, "test", None, None, "standard", None, "yolo", False, ()
        )
        async with asyncio.timeout(60):
            assert (await manager.wait(run.id)).status == "done"
        async with async_playwright() as playwright:
            browser: Browser = await playwright.chromium.launch(headless=True)
            try:
                page: Page = await _open(browser, address, port, run)
                row = (16.0, 16.0)
                meta = (14.0, 14.0)
                # The mark that leads a row, the face of a helper in its row and the icon of an attention block: 16.
                for selector in (
                    ".tool-state > .icon",
                    ".steps-state > .icon",
                    ".report-note-head > .icon",
                    ".attention > .icon",
                    ".timeline .child-face .avatar",
                ):
                    boxes = await page.evaluate(_BOXES, selector)
                    assert boxes != [], selector
                    assert {tuple(box) for box in boxes} == {row}, (selector, boxes)
                # The chevron at a row's end and a chip's file: 14.
                for selector in (".step-chevron > .icon", ".report-note-head .chev > .icon", ".step-file > svg"):
                    boxes = await page.evaluate(_BOXES, selector)
                    assert boxes != [], selector
                    assert {tuple(box) for box in boxes} == {meta}, (selector, boxes)
                # A row's words are 13 over 18 in the text's weight, a row's metadata 12, an attention's title a label.
                for selector in (".tool-sum", ".steps-title", ".step-file > span", ".report-note-head > span"):
                    size, weight, _ = await page.evaluate(_WORDS, selector)
                    assert (size, weight) == ("13px", "400"), selector
                for selector in (".child-progress", ".child-state", ".attention-title"):
                    size, weight, _ = await page.evaluate(_WORDS, selector)
                    assert size == "12px", (selector, size)
                assert (await page.evaluate(_WORDS, ".attention-title"))[1] == "500"
                assert (await page.evaluate(_WORDS, ".child-title"))[:2] == ["13px", "500"]
                # The code of a step's command and result is the one monospace, as the code of an answer is.
                assert (await page.evaluate(_WORDS, ".code-out pre code"))[2] == (
                    await page.evaluate(_WORDS, ".prose-code pre code")
                )[2]
                # Settings › Appearance's interface size scales every one of them (--type-scale is its token).
                await page.evaluate("document.documentElement.style.setProperty('--type-scale', '1.25')")
                assert {tuple(box) for box in await page.evaluate(_BOXES, ".tool-state > .icon")} == {(20.0, 20.0)}
                assert {tuple(box) for box in await page.evaluate(_BOXES, ".timeline .child-face .avatar")} == {
                    (20.0, 20.0)
                }
                assert (await page.evaluate(_WORDS, ".tool-sum"))[0] == "16.25px"
            finally:
                await browser.close()
