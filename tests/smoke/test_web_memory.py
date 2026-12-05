"""Chat navigation releases the DOM and listeners of the previous view."""

import asyncio

import pytest
from playwright.async_api import async_playwright
from test_chat_calm import TOKEN, _daemon, _done

from dotagent.evals.runner import SCRIPTED_MODEL, eval_environment, scratch_home
from dotagent.evals.types import ScriptedTurn
from dotagent.server.links import ui_url
from dotagent.store.models import RunRecord

pytestmark = [pytest.mark.browser, pytest.mark.asyncio]

# Slow only the run's delayed work so a busy CI runner cannot let stale callbacks
# fire before the leak is measured. Navigation must cancel them itself.
_WATCH_CHATS = """
(() => {
    const schedule = window.setTimeout.bind(window);
    window.setTimeout = (callback, delay, ...args) => {
        const stack = new Error().stack;
        const runDebounce = stack.includes("/js/dom.js") && stack.includes("/js/views/run.js");
        return schedule(callback, runDebounce ? 60_000 : delay, ...args);
    };
    window.leftThreads = [];
})()
"""


async def test_chat_switch_releases_browser_resources() -> None:
    turns = [ScriptedTurn(text=f"Answer number {i}.", calls=()) for i in range(2)]
    with scratch_home() as home, eval_environment(home, {"DOT_LOG_DIR": str(home / "logs")}):
        async with _daemon({}, turns) as (runtime, manager, address), async_playwright() as playwright:
            runs: list[RunRecord] = []
            for i in range(len(turns)):
                run = await manager.start(
                    f"Memory chat {i}",
                    "chat",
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
                runs.append(await _done(runtime, run))

            browser = await playwright.chromium.launch()
            page = await browser.new_page(reduced_motion="reduce")
            await page.add_init_script(_WATCH_CHATS)
            port = int(address.rsplit(":", 1)[1])
            await page.goto(ui_url("127.0.0.1", port, TOKEN))
            cdp = await page.context.new_cdp_session(page)

            async def visit(i: int) -> None:
                await page.goto(f"{address}/#/runs/{runs[i].id}")
                await page.wait_for_function(
                    "(answer) => document.querySelector('article.answer')?.textContent.includes(answer)",
                    arg=f"Answer number {i}.",
                )

            await visit(0)
            for i in range(10):
                await page.evaluate("window.leftThreads.push(new WeakRef(document.querySelector('.run-thread')))")
                await visit((i + 1) % 2)

            # A WeakRef does not hold a detached thread alive. Allow in-flight requests
            # and animation frames to finish before checking for old views held by the page.
            for _ in range(12):
                await cdp.send("Runtime.discardConsoleEntries")
                await cdp.send("HeapProfiler.collectGarbage")
                left = await page.evaluate("window.leftThreads.filter((ref) => ref.deref() !== undefined).length")
                if left == 0:
                    break
                await asyncio.sleep(0.15)
            assert left == 0, f"{left} detached chat threads are still retained"
