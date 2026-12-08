"""A helper's late report in the conversation (items 2329 and 2899, the owner's shot of 2026-12-08: a folded row opened
to "[system note] The agent X Radar kept working in the background …" and the report's fence): the row opens to the
report alone, drawn as Markdown, whether its event carries the report as fields or was written before them, and the page
never shows a word meant for the model: no system note, no run id, no fence. Measured in Chrome on a scripted run."""

import asyncio
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from playwright.async_api import Browser, Page, async_playwright, expect
from pydantic import JsonValue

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
from dotagent.store.db import Store
from dotagent.store.models import RunRecord
from dotagent.tools.meta import FINISH_TOOL

pytestmark = [pytest.mark.browser, pytest.mark.asyncio]

TOKEN: str = "helper-report-token"
_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider
_REPORT: str = "Three accounts moved: **@a** gained 4k.\n\n- @b lost 1k\n- The `watch.md` notes"
_MEMBER_REPORT: str = "@Dot: the **three** accounts are in `radar.md`.\n\n- @a gained 4k"
_NONCE: str = "3fb1f238564eb38e"
# The note the model reads for the late reply of a bot, as the daemon wrote it before the report was a field.
_NOTE: str = (
    "[system note] The agent X Radar kept working in the background and its reply came late. Its report reached you as "
    "this note, not as the result of a call, so no plan step was marked by it.\n"
    f'X Radar (run run_mx9a1_5bd3) ended as done after 12 steps.\n<agent_reply nonce="{_NONCE}" run="run_mx9a1_5bd3">\n'
    f'{_REPORT}\n</agent_reply nonce="{_NONCE}">'
)
_MARKS: tuple[str, ...] = ("[system note]", "run_mx9a1", "nonce", "agent_reply", "ended as done", "came late")


@pytest.fixture
def own_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home: Path = tmp_path / "home"
    monkeypatch.setenv("DOT_HOME", str(home))
    monkeypatch.setenv("DOT_CHROME_DIR", str(tmp_path / "chrome"))
    ensure_layout()
    return home


_STEER: dict[str, JsonValue] = {
    "text": _NOTE,
    "files": [],
    "vouches": False,
    "tainted": False,
    "reaction": "note",
    "of_dot": True,
    "source": "helper_report",
}


class _ReadingProvider(ScriptedProvider):
    """A scripted model that answers once, after the run read three late reports: one written before the report was a
    field (the owner's shot), one with the fields and one that is a group chat member's, stored as the daemon stores
    what a run reads."""

    def __init__(self) -> None:
        turn: ScriptedTurn = ScriptedTurn(
            text="", calls=(ScriptedCall(tool=FINISH_TOOL, arguments={"answer": "Read it.", "success": True}),)
        )
        super().__init__(_PROVIDER, [turn])
        self.store: Store | None = None

    async def complete(self, request: ChatRequest, sink: DeltaSink) -> ModelReply:
        assert self.store is not None
        (run,) = await self.store.list_runs(1, None)
        await self.store.add_event(run.id, "steer", {**_STEER, "helper_run_id": "run_old"})
        fields: dict[str, JsonValue] = {"report": _REPORT, "agent_id": "agt_radar", "agent_name": "X Radar"}
        await self.store.add_event(run.id, "steer", {**_STEER, "helper_run_id": "run_new", **fields})
        # A member's reply in a group chat (item 2900) is the member's own message.
        await self.store.add_event(
            run.id,
            "steer",
            {**_STEER, "helper_run_id": "run_member", **fields, "report": _MEMBER_REPORT, "group": True},
        )
        return await super().complete(request, sink)


@asynccontextmanager
async def _served(home: Path, provider: ScriptedProvider) -> AsyncIterator[tuple[RunManager, Runtime, str, int]]:
    """A daemon whose scripted model is ``provider``: its run manager, runtime, address and port."""
    (home / "config.toml").write_text(
        f'[browser]\nheadless = true\n\n[models]\nmain = "{SCRIPTED_MODEL}"\n\n[agent]\ngoal_mode = false',
        encoding="utf-8",
    )
    runtime: Runtime = await build_runtime(load_config(home / "config.toml"))
    await runtime.router.register(_PROVIDER, provider)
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


async def test_a_late_report_opens_to_the_report_alone_with_its_fields_and_without_them(own_home: Path) -> None:
    provider: _ReadingProvider = _ReadingProvider()
    async with _served(own_home, provider) as (manager, runtime, address, port):
        provider.store = runtime.store
        run: RunRecord = await manager.start(
            "Watch X", "task", SCRIPTED_MODEL, None, "test", None, None, "standard", None, "yolo", False, ()
        )
        async with asyncio.timeout(30):
            assert (await manager.wait(run.id)).status == "done"
        async with async_playwright() as playwright:
            browser: Browser = await playwright.chromium.launch(headless=True)
            try:
                page: Page = await browser.new_page(viewport={"width": 390, "height": 900}, reduced_motion="reduce")
                await page.add_init_script("sessionStorage.setItem('dot.opened', '1')")
                await page.goto(ui_url("127.0.0.1", port, TOKEN))
                await page.goto(f"{address}/#/runs/{run.id}")
                rows = page.locator(".report-note")
                await expect(rows).to_have_count(2)
                # Folded, a row says who reported back: the bot by name when the event names it.
                await expect(rows.nth(0).locator("summary")).to_have_text("A helper reported back")
                await expect(rows.nth(1).locator("summary")).to_have_text("X Radar reported back")
                for index in range(2):
                    await rows.nth(index).locator("summary").click()
                    body = rows.nth(index).locator(".report-note-body")
                    await expect(body.locator("strong")).to_have_text("@a")
                    await expect(body.locator("li")).to_have_text(["@b lost 1k", "The watch.md notes"])
                    await expect(body).not_to_contain_text("**")
                text: str = await page.locator(".report-note").evaluate_all(
                    "rows => rows.map(row => row.textContent).join(' ')"
                )
                assert not [mark for mark in _MARKS if mark in text], text
                await page.close()
            finally:
                await browser.close()
