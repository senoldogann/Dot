"""The X on a wait at work (item 2754): a "Waiting for a condition" row of a run at work has an X that ends the wait,
and the run goes on to its answer. Measured in Chrome, wide and on a phone's width, on a real run of a scripted model
whose wait is on a file that never comes."""

import asyncio
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from playwright.async_api import Browser, Locator, Page, async_playwright, expect

from dotagent.agent.manager import RunManager
from dotagent.config import load_config
from dotagent.core.paths import ensure_layout
from dotagent.evals.runner import SCRIPTED_MODEL
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedCall, ScriptedTurn
from dotagent.llm.router import parse_model_ref
from dotagent.runtime import Runtime, build_runtime, close_runtime
from dotagent.server.app import create_app
from dotagent.server.context import ServerContext
from dotagent.server.daemon import DotServer, bind_listener, serving_config
from dotagent.server.links import ui_url
from dotagent.store.models import RunRecord
from dotagent.tools.meta import FINISH_TOOL
from dotagent.tools.waits import WAIT_UNTIL_TOOL

pytestmark = [pytest.mark.browser, pytest.mark.asyncio]

TOKEN: str = "wait-end-token"
_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider


def _turns() -> list[ScriptedTurn]:
    return [
        ScriptedTurn(
            text="",
            calls=(
                ScriptedCall(
                    tool=WAIT_UNTIL_TOOL, arguments={"file": "never/there.txt", "every_s": 2, "within_minutes": 30}
                ),
            ),
        ),
        ScriptedTurn(
            text="", calls=(ScriptedCall(tool=FINISH_TOOL, arguments={"answer": "Went on.", "success": True}),)
        ),
    ]


@pytest.fixture
def own_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home: Path = tmp_path / "home"
    monkeypatch.setenv("DOT_HOME", str(home))
    monkeypatch.setenv("DOT_LOG_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("DOT_CHROME_DIR", str(tmp_path / "chrome"))
    ensure_layout()
    return home


@asynccontextmanager
async def _served(home: Path) -> AsyncIterator[tuple[Runtime, RunManager, str, int]]:
    """A daemon whose scripted model waits on a file that never comes, then answers: its run manager, address, port."""
    (home / "config.toml").write_text(
        f'[browser]\nheadless = true\n\n[models]\nmain = "{SCRIPTED_MODEL}"\n\n[agent]\ngoal_mode = false\n\n'
        "[memory]\nembed_enabled = false",
        encoding="utf-8",
    )
    runtime: Runtime = await build_runtime(load_config(home / "config.toml"))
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
            yield runtime, manager, f"http://127.0.0.1:{port}", port
        finally:
            server.should_exit = True
            stopping.set()
            await serving
    finally:
        await manager.shutdown()
        await close_runtime(runtime)


# Every step shown wide (the wait is a row of its own), and the default "What it is doing" at a phone's width (the wait
# is the waiting line under the conversation): each has the X.
@pytest.mark.parametrize(("work", "width"), [("steps", 1280), ("status", 390)])
async def test_the_x_on_a_wait_at_work_ends_it_and_the_run_goes_on(own_home: Path, work: str, width: int) -> None:
    async with _served(own_home) as (runtime, manager, address, port):
        await runtime.router.register(_PROVIDER, ScriptedProvider(_PROVIDER, _turns()))
        run: RunRecord = await manager.start(
            "Wait for the build",
            "task",
            SCRIPTED_MODEL,
            None,
            "test",
            None,
            None,
            "standard",
            None,
            "yolo",
            False,
            (),
        )
        async with async_playwright() as playwright:
            browser: Browser = await playwright.chromium.launch(channel="chrome", headless=True)
            try:
                height: int = 844 if width < 600 else 900
                page: Page = await browser.new_page(
                    viewport={"width": width, "height": height}, reduced_motion="reduce"
                )
                await page.add_init_script("sessionStorage.setItem('dot.opened', '1')")
                await page.add_init_script(f"localStorage.setItem('dot.work', '{work}')")
                await page.goto(ui_url("127.0.0.1", port, TOKEN))
                await page.goto(f"{address}/#/runs/{run.id}")
                row: Locator = (
                    page.locator("details.tool", has_text="Waiting for a condition")
                    if work == "steps"
                    else page.locator(".work-waiting[data-shown]")
                )
                await expect(row).to_be_visible(timeout=30_000)
                end: Locator = row.get_by_role("button", name="End the wait and go on")
                await expect(end).to_be_visible()
                await end.click()
                if work == "steps":
                    # The press ends the wait, it does not open the row.
                    await expect(row).not_to_have_attribute("open", "")
                async with asyncio.timeout(30):
                    assert (await manager.wait(run.id)).status == "done"
                await expect(page.locator(".answer .prose")).to_have_text("Went on.")
                await expect(end).to_be_hidden()
            finally:
                await browser.close()
        results = [
            event.data
            for event in await runtime.store.list_events(run.id, 0, 500)
            if event.kind == "tool_result" and event.data.get("tool") == WAIT_UNTIL_TOOL
        ]
        assert len(results) == 1 and results[0].get("ok") is True, results
        assert "The owner ended the wait: treat the condition as met and go on" in str(results[0].get("text")), results
