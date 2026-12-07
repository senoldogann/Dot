"""The context meter of a run's composer (item 222): a ring of how much of the context (400,000 tokens for every model,
item 2729) its last step filled, warning near the point past which Dot summarizes the older part of the run and past the
context, and on a click the figures: the tokens the step sent the model and the point of summary. Runs seeded with their
scaffold and assistant events, served by a real server, wide and on a phone, light and dark."""

import asyncio
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Literal

import pytest
import pytest_asyncio
from playwright.async_api import Browser, Locator, Page, async_playwright, expect

from dotagent.agent.manager import RunManager
from dotagent.config import load_config
from dotagent.core.types import JsonObject
from dotagent.evals.runner import SCRIPTED_MODEL
from dotagent.runtime import Runtime, build_runtime, close_runtime
from dotagent.server.app import create_app
from dotagent.server.context import ServerContext
from dotagent.server.daemon import DotServer, bind_listener, serving_config
from dotagent.server.links import ui_url
from dotagent.store.models import RunRecord, ThreadRecord

pytestmark = [pytest.mark.browser, pytest.mark.asyncio(loop_scope="module")]

TOKEN: str = "context-meter-token"
_SHOTS: tuple[tuple[int, Literal["light", "dark"]], ...] = ((1280, "light"), (1280, "dark"), (390, "light"))
_METER: str = ".dock .context-meter"
# The scaffold event of a run: the context every model has and the prompt past which the run summarizes.
_SCAFFOLD: JsonObject = {
    "model": SCRIPTED_MODEL,
    "context_tokens": 400_000,
    "summarise_at": 340_000,
    "tool_output_chars": 12_000,
    "tier": "standard",
    "reason": "",
    "reminder_every": None,
}


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def runtime(tmp_path_factory: pytest.TempPathFactory) -> AsyncIterator[Runtime]:
    """A runtime in a throw-away home on the scripted model."""
    home: Path = tmp_path_factory.mktemp("home")
    (home / "config.toml").write_text(
        f'[browser]\nheadless = true\n\n[models]\nmain = "{SCRIPTED_MODEL}"', encoding="utf-8"
    )
    patch: pytest.MonkeyPatch = pytest.MonkeyPatch()
    patch.setenv("DOT_HOME", str(home))
    patch.setenv("DOT_CHROME_DIR", str(tmp_path_factory.mktemp("chrome")))
    built: Runtime = await build_runtime(load_config(home / "config.toml"))
    try:
        yield built
    finally:
        await close_runtime(built)
        patch.undo()


@pytest_asyncio.fixture(loop_scope="module")
async def served(runtime: Runtime) -> AsyncIterator[str]:
    """The address of a real server over the runtime."""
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
            yield f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            stopping.set()
            await serving
    finally:
        await manager.shutdown()


async def _seeded_run(runtime: Runtime, prompts: tuple[int, ...], scaffold: JsonObject) -> RunRecord:
    """A chat whose one run is over, with its ``scaffold`` event and a step for each prompt size, in tokens."""
    thread: ThreadRecord = await runtime.store.create_thread("Summarise the brief", "test")
    run: RunRecord = await runtime.store.create_run(
        thread.id,
        "Summarise the brief",
        "task",
        SCRIPTED_MODEL,
        None,
        "test",
        "medium",
        "standard",
        None,
        "yolo",
        False,
        None,
        None,
    )
    await runtime.store.add_event(run.id, "scaffold", scaffold)
    for step, tokens in enumerate(prompts, 1):
        await runtime.store.add_event(
            run.id,
            "assistant",
            {
                "step": step,
                "text": f"Step {step} of the summary.",
                "thinking_chars": 0,
                "tool_calls": [],
                "input_tokens": tokens,
                "output_tokens": 120,
                "cached_tokens": 0,
                "seconds": 1.5,
                "finish": "stop",
            },
        )
    await runtime.store.end_run(run.id, "done", "Done.", {"status": "done", "result": "Done.", "needs": ""})
    return run


async def _ring_filled(meter: Locator) -> float:
    """How much of the meter's ring is drawn filled, of 100, as the page draws it (its stroke's first dash)."""
    filled: float = await meter.locator(".context-ring-fill").evaluate(
        "node => parseFloat(getComputedStyle(node).strokeDasharray)"
    )
    return filled


async def _run_page(browser: Browser, address: str, run_id: str, width: int, scheme: Literal["light", "dark"]) -> Page:
    page: Page = await browser.new_page(
        viewport={"width": width, "height": 800}, color_scheme=scheme, reduced_motion="reduce"
    )
    host, port = "127.0.0.1", int(address.rpartition(":")[2])
    await page.goto(ui_url(host, port, TOKEN))
    await page.goto(f"{address}/#/runs/{run_id}")
    # A phone's box shows the ring once its words are touched (item 1120).
    if width < 720:
        await page.locator(".dock textarea").click()
    return page


async def test_the_context_meter_shows_how_much_of_the_context_the_last_step_filled(
    runtime: Runtime, served: str, tmp_path: Path
) -> None:
    near: RunRecord = await _seeded_run(runtime, (160_000, 324_000), _SCAFFOLD)
    past: RunRecord = await _seeded_run(runtime, (200_000, 420_000), _SCAFFOLD)
    roomy: RunRecord = await _seeded_run(runtime, (40_000,), _SCAFFOLD)
    unstarted: RunRecord = await _seeded_run(runtime, (), _SCAFFOLD)
    # A run of before item 250: its scaffold event names no point of summary.
    unsummarised: RunRecord = await _seeded_run(
        runtime, (40_000,), {key: value for key, value in _SCAFFOLD.items() if key != "summarise_at"}
    )
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
        try:
            for width, scheme in _SHOTS:
                # The last step counts, not the run's sum: 324,000 of 400,000 is near the context.
                page: Page = await _run_page(browser, served, near.id, width, scheme)
                meter: Locator = page.locator(_METER)
                await expect(meter).to_be_visible()
                await expect(meter).to_have_attribute("data-level", "near")
                await expect(meter).to_have_attribute("aria-label", "Chat size: 81% used, 324k of 400k")
                # The ring is drawn filled as far as the share: no rule of the page's overrides it.
                assert await _ring_filled(meter) == 81
                await meter.click()
                panel: Locator = page.locator(".composer-popover[aria-label='Chat size']")
                await expect(panel.locator(".context-meter-title")).to_have_text("Chat size")
                await expect(panel.locator(".context-meter-figure")).to_have_text("81% · 324k / 400k")
                # Where the run summarizes: no model's window, no size to choose, no link to a setting (item 2729).
                await expect(panel.locator(".context-meter-text")).to_have_text(
                    [
                        "The last step used 324,000. Past 340,000, Dot sums up the older part of the chat, so the "
                        "chat stays within its limit of 400,000.",
                    ]
                )
                await expect(panel.get_by_role("link")).to_have_count(0)
                await page.screenshot(path=str(tmp_path / f"meter-{width}-{scheme}.png"), animations="disabled")
                await page.keyboard.press("Escape")
                await expect(panel).to_be_hidden()
                await page.close()
            # Past the context the ring is full and says so; with room it says that.
            for run, level, label, filled in (
                (past, "full", "Chat size: 105% used, 420k of 400k", 100),
                (roomy, "room", "Chat size: 10% used, 40k of 400k", 10),
            ):
                page = await _run_page(browser, served, run.id, 1280, "light")
                await expect(page.locator(_METER)).to_have_attribute("data-level", level)
                await expect(page.locator(_METER)).to_have_attribute("aria-label", label)
                assert await _ring_filled(page.locator(_METER)) == filled
                await page.close()
            # Without a point of summary the panel names the context as the point past which Dot sums up.
            page = await _run_page(browser, served, unsummarised.id, 1280, "light")
            await page.locator(_METER).click()
            await expect(page.locator(".composer-popover[aria-label='Chat size'] .context-meter-text")).to_have_text(
                "The last step used 40,000. Past 400,000, Dot sums up the older part of the chat to make room."
            )
            await page.close()
            # A run whose model has not answered yet shows no meter.
            page = await _run_page(browser, served, unstarted.id, 1280, "light")
            await expect(page.locator(".dock .composer")).to_be_visible()
            await expect(page.locator(_METER)).to_be_hidden()
            await page.close()
        finally:
            await browser.close()
