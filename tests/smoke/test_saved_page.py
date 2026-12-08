"""Saved outputs (item 2867) in a real browser, wide and on a phone, against a real server: Save over a shown page keeps
it; the Saved page lists the pinned outputs first, searches by title and opens an output's current revision in the
viewer of pages; Pin and Remove change the list."""

import asyncio
import time
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from playwright.async_api import Browser, BrowserContext, Locator, Page, async_playwright, expect

from dotagent.agent.manager import RunManager
from dotagent.config import load_config
from dotagent.runtime import Runtime, build_runtime, close_runtime
from dotagent.server.app import create_app
from dotagent.server.context import ServerContext
from dotagent.server.daemon import DotServer, bind_listener, serving_config
from dotagent.server.links import ui_url
from dotagent.store.db import Store
from dotagent.store.models import RunRecord

pytestmark = [pytest.mark.browser, pytest.mark.asyncio(loop_scope="module")]

TOKEN: str = "saved-token"
_WIDTHS: tuple[int, ...] = (1280, 390)
_OVER_PX: int = 1
_OVERFLOW: str = "() => document.documentElement.scrollWidth - document.documentElement.clientWidth"
# What the served store was seeded with that a test needs: the run that showed the pages and an unsaved page.
SEEDED: dict[str, str] = {}


async def _run(store: Store, thread_id: str) -> RunRecord:
    run: RunRecord = await store.create_run(
        thread_id,
        "Make the report",
        "task",
        "ollama:x",
        None,
        "test",
        "low",
        "standard",
        None,
        "ask",
        False,
        None,
        None,
    )
    await store.finish_run(run.id, "done", "Here it is.")
    return run


class Served:
    def __init__(self, address: str, runtime: Runtime) -> None:
        self.address: str = address
        self.runtime: Runtime = runtime

    @property
    def port(self) -> int:
        return int(self.address.rpartition(":")[2])


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def served(tmp_path_factory: pytest.TempPathFactory) -> AsyncIterator[Served]:
    home: Path = tmp_path_factory.mktemp("home")
    (home / "config.toml").write_text(
        "[browser]\nheadless = true\n\n[memory]\nembed_enabled = false\n", encoding="utf-8"
    )
    patch: pytest.MonkeyPatch = pytest.MonkeyPatch()
    patch.setenv("DOT_HOME", str(home))
    patch.setenv("DOT_CHROME_DIR", str(tmp_path_factory.mktemp("chrome")))
    runtime: Runtime = await build_runtime(load_config(home / "config.toml"))
    store = runtime.store
    # A chat that showed two versions of a report and a budget, an ended run each (the chat's page opens on the latest).
    chat = await store.create_thread("Quarterly numbers", "test")
    first = await _run(store, chat.id)
    last = await _run(store, chat.id)
    v1 = await store.add_shown_page(first.id, "Q3 report", "<h1>Q3 report</h1><p>Draft one.</p>")
    await store.add_event(first.id, "page_shown", {"page_id": v1.id, "title": v1.title})
    v2 = await store.add_shown_page(last.id, "Q3 report", "<h1>Q3 report</h1><p>Draft two.</p>")
    await store.add_event(last.id, "page_shown", {"page_id": v2.id, "title": v2.title})
    budget = await store.add_shown_page(first.id, "Budget", "<h1>Budget</h1>")
    await store.save_page(v1.id)
    await store.revise_saved_output(v2)
    pinned = await store.save_page(budget.id)
    await store.pin_saved_output(pinned.id, True)
    SEEDED["fresh"] = (await store.add_shown_page(last.id, "Fresh page", "<h1>Fresh</h1>")).id
    await store.add_event(last.id, "page_shown", {"page_id": SEEDED["fresh"], "title": "Fresh page"})
    SEEDED["run"] = last.id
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
        yield Served(f"http://127.0.0.1:{port}", runtime)
    finally:
        server.should_exit = True
        stopping.set()
        await serving
        await manager.shutdown()
        await close_runtime(runtime)
        patch.undo()


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def browser(served: Served) -> AsyncIterator[Browser]:
    async with async_playwright() as playwright:
        launched: Browser = await playwright.chromium.launch(
            channel=served.runtime.config.browser.channel, headless=True
        )
        try:
            yield launched
        finally:
            await launched.close()


async def _opened(browser: Browser, served: Served, width: int, address: str) -> Page:
    context: BrowserContext = await browser.new_context(
        viewport={"width": width, "height": 900}, color_scheme="light", reduced_motion="reduce"
    )
    page: Page = await context.new_page()
    await page.add_init_script("sessionStorage.setItem('dot.opened', '1')")
    await page.goto(ui_url("127.0.0.1", served.port, TOKEN))
    await page.goto(f"{served.address}/#{address}")
    return page


async def _saved(served: Served) -> list[dict[str, object]]:
    async with httpx.AsyncClient(base_url=served.address, headers={"Authorization": f"Bearer {TOKEN}"}) as client:
        answer: httpx.Response = await client.get("/api/saved")
    assert answer.status_code == 200
    rows: list[dict[str, object]] = answer.json()
    return rows


async def test_save_over_a_shown_page_keeps_it_and_says_so_after_a_reload(browser: Browser, served: Served) -> None:
    page: Page = await _opened(browser, served, 1280, f"/runs/{SEEDED['run']}")
    card: Locator = page.locator("figure.shown-page", has=page.locator(f"[src*='{SEEDED['fresh']}']"))
    await expect(card).to_have_count(1, timeout=15000)
    save: Locator = card.get_by_role("button", name="Save")
    await save.click()
    await expect(card.get_by_role("button", name="Saved. Open the Saved list")).to_be_visible()
    assert [row["title"] for row in await _saved(served)].count("Fresh page") == 1
    await page.reload()
    await expect(card.get_by_role("button", name="Saved. Open the Saved list")).to_be_visible(timeout=15000)
    await page.context.close()


async def test_the_list_has_the_pinned_first_is_searched_by_title_and_opens_an_output(
    browser: Browser, served: Served
) -> None:
    for width in _WIDTHS:
        page: Page = await _opened(browser, served, width, "/saved")
        rows: Locator = page.locator(".saved-row")
        await expect(rows.first).to_contain_text("Budget")
        report: Locator = rows.filter(has_text="Q3 report")
        await expect(report).to_contain_text("Revision 2")
        await expect(report.get_by_role("link")).to_contain_text("Chat: Quarterly numbers")
        await page.get_by_role("searchbox", name="Search saved pages by title").fill("q3")
        await expect(rows).to_have_count(1)
        await page.get_by_role("searchbox", name="Search saved pages by title").fill("nothing like it")
        await expect(page.get_by_text("No saved page has that title")).to_be_visible()
        await page.get_by_role("searchbox", name="Search saved pages by title").fill("")
        await expect(rows).to_have_count(len(await _saved(served)))
        await report.get_by_role("button", name="Q3 report").click()
        await expect(
            page.frame_locator("dialog.viewer iframe.shown-page-frame").get_by_text("Draft two.")
        ).to_be_visible()
        await page.keyboard.press("Escape")
        await expect(page.locator("dialog.viewer")).to_have_count(0)
        over: object = await page.evaluate(_OVERFLOW)
        assert isinstance(over, int | float) and over <= _OVER_PX, f"{width}: {over} px past the screen's edge"
        await page.context.close()


async def test_pin_and_remove_change_the_list(browser: Browser, served: Served) -> None:
    page: Page = await _opened(browser, served, 1280, "/saved")
    rows: Locator = page.locator(".saved-row")
    await page.locator(".saved-row", has_text="Q3 report").get_by_role("button", name="Pin to the top").click()
    await expect(rows.first).to_contain_text("Q3 report")
    await expect(rows.first.get_by_role("button", name="Unpin")).to_be_visible()
    await page.locator(".saved-row", has_text="Budget").get_by_role("button", name="Remove").click()
    await page.get_by_role("dialog").get_by_role("button", name="Remove").click()
    await expect(page.locator(".saved-row", has_text="Budget")).to_have_count(0)
    assert "Budget" not in [row["title"] for row in await _saved(served)]
    await page.context.close()
