"""Settings › Problems (items 919-921, 2727) in a real browser: the page of the book of what Dot's record shows going
wrong again and again, and nothing to fix. It names when the daily look is (or Off, and how to turn it on) and when Dot
last looked, lists the open problems with the most seen first, a few of them and the rest a click away, each with its
evidence, folds the earlier ones, settled or let go, under "Earlier", and has one button, Look now, which reads the
record at once; on a phone's width every row stays inside the screen."""

import asyncio
import dataclasses
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
import pytest_asyncio
from playwright.async_api import Browser, Page, async_playwright, expect

from dotagent.agent.manager import RunManager
from dotagent.config import load_config
from dotagent.evals.runner import SCRIPTED_MODEL
from dotagent.repair.problems import BOOK_KEY, EMPTY_BOOK, Book, Sighting, read_book, with_sightings
from dotagent.runtime import Runtime, build_runtime, close_runtime
from dotagent.scheduler.runner import Scheduler
from dotagent.server.app import create_app
from dotagent.server.context import ServerContext
from dotagent.server.daemon import DotServer, bind_listener, serving_config
from dotagent.server.links import ui_url

pytestmark = [pytest.mark.browser, pytest.mark.asyncio(loop_scope="module")]

TOKEN: str = "repair-page-token"
# Whether every row of the page keeps inside the screen.
FITS: str = """() => [...document.querySelectorAll(".set-row")].every(
  (row) => row.getBoundingClientRect().right <= window.innerWidth + 1
)"""


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def runtime(tmp_path_factory: pytest.TempPathFactory) -> AsyncIterator[Runtime]:
    home: Path = tmp_path_factory.mktemp("home")
    (home / "config.toml").write_text(
        f'[browser]\nheadless = true\n\n[models]\nmain = "{SCRIPTED_MODEL}"\n\n[agent]\ngoal_mode = false',
        encoding="utf-8",
    )
    patch: pytest.MonkeyPatch = pytest.MonkeyPatch()
    patch.setenv("DOT_HOME", str(home))
    patch.setenv("DOT_LOG_DIR", str(tmp_path_factory.mktemp("logs")))
    patch.setenv("DOT_CHROME_DIR", str(tmp_path_factory.mktemp("chrome")))
    built: Runtime = await build_runtime(load_config(home / "config.toml"))
    try:
        yield built
    finally:
        await close_runtime(built)
        patch.undo()


@asynccontextmanager
async def _serving(runtime: Runtime) -> AsyncIterator[tuple[str, int]]:
    manager: RunManager = RunManager(runtime)
    stopping: asyncio.Event = asyncio.Event()
    listener = bind_listener("127.0.0.1", 0)
    port: int = listener.getsockname()[1]
    context: ServerContext = ServerContext(
        runtime=runtime,
        manager=manager,
        scheduler=Scheduler(runtime, manager),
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
        yield "127.0.0.1", port
    finally:
        server.should_exit = True
        stopping.set()
        await serving
        await manager.shutdown()


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def browser(runtime: Runtime) -> AsyncIterator[Browser]:
    async with async_playwright() as playwright:
        launched: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
        try:
            yield launched
        finally:
            await launched.close()


async def _open(browser: Browser, address: tuple[str, int], width: int) -> Page:
    page: Page = await browser.new_page(viewport={"width": width, "height": 900})
    await page.add_init_script("sessionStorage.setItem('dot.opened', '1')")
    host, port = address
    await page.goto(ui_url(host, port, TOKEN))
    await page.goto(f"http://{host}:{port}/#/settings/repair")
    return page


async def test_off_it_says_how_to_turn_it_on_and_has_nothing_to_fix(browser: Browser, runtime: Runtime) -> None:
    await runtime.store.kv_delete(BOOK_KEY)
    repair = runtime.config.repair.model_copy(update={"time": "off"})
    off: Runtime = dataclasses.replace(runtime, config=runtime.config.model_copy(update={"repair": repair}))
    async with _serving(off) as address:
        page: Page = await _open(browser, address, 1280)
        try:
            overview = page.get_by_role("group", name="Overview")
            await expect(overview.locator(".stat-tile").first).to_contain_text("Off")
            await expect(overview).to_contain_text(
                "To turn it on, set the time option under [repair] in Dot's settings file."
            )
            await expect(overview).to_contain_text("Not yet")
            await expect(page.get_by_text("Nothing open")).to_be_visible()
            # The page only looks: it offers no fix, no run and no model to choose.
            await expect(page.get_by_role("region", name="Problems").get_by_role("button")).to_have_count(1)
            await expect(page.get_by_role("button", name="Look now")).to_be_enabled()
            await expect(page.get_by_role("heading", name="Earlier")).to_have_count(0)
        finally:
            await page.close()


@pytest.mark.parametrize("width", [1280, 390])
async def test_on_it_shows_the_open_problems_the_most_seen_first_and_the_earlier_ones_folded(
    browser: Browser, runtime: Runtime, width: int, tmp_path: Path
) -> None:
    """An overview leads; the open problems follow, a few of them and the rest a click away, each with its evidence;
    the earlier ones are folded; a problem's placeholders read as words."""
    now: float = time.time()
    seen: list[Sighting] = [
        Sighting(kind="daemon", words="schedule_start_failed: no such effort", evidence="a", at=now - 60),
        Sighting(kind="daemon", words="schedule_start_failed: no such effort", evidence="b", at=now - 30),
        Sighting(kind="tool_error", words="browser_open: waited 15 s for 'Allow'", evidence="first wait", at=now - 25),
        Sighting(kind="tool_error", words="browser_open: waited 16 s for 'Allow'", evidence="second wait", at=now - 20),
        *(
            Sighting(kind="tool_error", words="golf: broke", evidence=f"golf {number}", at=now - number)
            for number in range(1, 4)
        ),
        *(
            Sighting(kind="tool_error", words=f"{name}: broke", evidence=name, at=now - number)
            for number, name in enumerate(("alpha", "bravo", "charlie", "delta", "echo", "foxtrot"), 10)
        ),
    ]
    book: Book = with_sightings(EMPTY_BOOK, seen, now, 0.0)
    # What an earlier night settled: it is not open, and the page folds it.
    settled: Book = book.model_copy(
        update={
            "problems": tuple(
                problem.model_copy(update={"status": "fixed", "note": "Seen again after it was fixed."})
                if problem.kind == "daemon"
                else problem
                for problem in book.problems
            )
        }
    )
    await runtime.store.kv_set(BOOK_KEY, settled.model_dump_json())
    async with _serving(runtime) as address:
        page: Page = await _open(browser, address, width)
        try:
            overview = page.get_by_role("group", name="Overview")
            await expect(overview).to_contain_text("05:30")
            await expect(overview).to_contain_text("just now")
            await expect(overview).to_contain_text("Seen 2 times or more")
            await expect(overview.locator(".stat-tile")).to_have_count(4)
            await expect(page.get_by_role("button", name="Look now")).to_be_enabled()
            line = page.locator("section.set-section").filter(has=page.get_by_role("heading", name="Open problems"))
            await expect(line.locator(".set-row")).to_have_count(5)
            # The most seen first; the book's placeholders read as words.
            await expect(line.locator(".set-row").first).to_contain_text("golf: broke")
            await expect(line.locator(".set-row").first).to_contain_text("seen 3×")
            waited = line.locator(".set-row").nth(1)
            await expect(waited).to_contain_text("browser_open: waited … s for “…”")
            await waited.get_by_text("Evidence", exact=True).click()
            await expect(waited).to_contain_text("second wait")
            await line.get_by_role("button", name="Show all 8").click()
            await expect(line.locator(".set-row")).to_have_count(8)
            earlier = page.locator("section.set-section").filter(has=page.get_by_role("heading", name="Earlier"))
            await expect(earlier.get_by_text("1 earlier, settled or let go")).to_be_visible()
            await earlier.get_by_text("1 earlier, settled or let go").click()
            await expect(earlier.locator(".set-row")).to_have_count(1)
            await expect(earlier).to_contain_text("schedule_start_failed: no such effort")
            assert await page.evaluate(FITS)
            await page.screenshot(path=tmp_path / f"problems-{width}.png", full_page=True)
        finally:
            await page.close()
            await runtime.store.kv_delete(BOOK_KEY)


async def test_look_now_reads_the_record_and_says_when(browser: Browser, runtime: Runtime) -> None:
    """The one action: it asks the daemon for a look at once, which changes nothing but the book's time of looking."""
    await runtime.store.kv_delete(BOOK_KEY)
    async with _serving(runtime) as address:
        page: Page = await _open(browser, address, 390)
        try:
            overview = page.get_by_role("group", name="Overview")
            await expect(overview).to_contain_text("Not yet")
            await page.get_by_role("button", name="Look now").click()
            await expect(page.get_by_text("Dot looked at its record:")).to_be_visible()
            await expect(overview).to_contain_text("just now")
            await expect(page.get_by_role("button", name="Look now")).to_be_enabled()
            kept: str | None = await runtime.store.kv_get(BOOK_KEY)
            assert read_book(kept).looked_at is not None
        finally:
            await page.close()
            await runtime.store.kv_delete(BOOK_KEY)
