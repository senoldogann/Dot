"""Standing orders (item 2846) in a real browser, wide and on a phone, against a real server: the top of Settings ›
Scheduled tasks lists a schedule, a watcher and a hook with what sets each off and what it does; the pause switch of a
row is its kind's own switch; Edit goes where its kind is edited; nothing runs past the screen's edge; and neither the
page nor `GET /api/standing-orders` ever holds the hook's secret."""

import asyncio
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

import httpx
import pytest
import pytest_asyncio
from playwright.async_api import Browser, BrowserContext, Locator, Page, async_playwright, expect

from dotagent.agent.manager import RunManager
from dotagent.config import load_config
from dotagent.core.paths import hooks_path
from dotagent.hooks.admin import MadeHook, add_hook
from dotagent.hooks.model import HookDraft
from dotagent.proactive.watchers import WatcherRequest, add_watcher
from dotagent.runtime import Runtime, build_runtime, close_runtime
from dotagent.scheduler.plans import UNSET_OPTIONS, ScheduleRequest, create_schedule
from dotagent.server.app import create_app
from dotagent.server.context import ServerContext
from dotagent.server.daemon import DotServer, bind_listener, serving_config
from dotagent.server.links import ui_url
from dotagent.store.models import ScheduleRecord

pytestmark = [pytest.mark.browser, pytest.mark.asyncio(loop_scope="module")]

TOKEN: str = "standing-orders-token"
_SHOTS: tuple[tuple[int, Literal["light", "dark"]], ...] = ((1280, "light"), (390, "dark"))
_OVER_PX: int = 1
_OVERFLOW: str = "() => document.documentElement.scrollWidth - document.documentElement.clientWidth"


class Served:
    def __init__(self, address: str, runtime: Runtime, schedule: ScheduleRecord, hook: MadeHook) -> None:
        self.address: str = address
        self.runtime: Runtime = runtime
        self.schedule: ScheduleRecord = schedule
        self.hook: MadeHook = hook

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
    now: float = time.time()
    schedule: ScheduleRecord = await create_schedule(
        runtime.store,
        runtime.config.scheduler,
        ZoneInfo("UTC"),
        ScheduleRequest(
            name="Weekday digest", goal="Digest.", cron="0 9 * * 1-5", at=None, mode="task", options=UNSET_OPTIONS
        ),
        now,
        None,
    )
    await add_watcher(
        runtime.store,
        WatcherRequest(name="Landlord", kind="mail", account="me@example.com", words="the landlord", minutes=5),
        now,
    )
    hook: MadeHook = await add_hook(
        runtime.store,
        hooks_path(),
        HookDraft(name="Builds", binding="schedule", target_id=schedule.id, template="", fields=(), per_minute=10),
        now,
    )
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
        started_at=now,
        stopping=stopping,
    )
    server: DotServer = DotServer(serving_config(create_app(context)), stopping)
    serving: asyncio.Task[None] = asyncio.create_task(server.serve(sockets=[listener]))
    while not server.started:
        assert not serving.done(), "the server stopped while starting"
        await asyncio.sleep(0.05)
    try:
        yield Served(f"http://127.0.0.1:{port}", runtime, schedule, hook)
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


async def _opened(browser: Browser, served: Served, width: int, scheme: Literal["light", "dark"]) -> Page:
    context: BrowserContext = await browser.new_context(
        viewport={"width": width, "height": 900}, color_scheme=scheme, reduced_motion="reduce"
    )
    page: Page = await context.new_page()
    await page.add_init_script("sessionStorage.setItem('dot.opened', '1')")
    await page.goto(ui_url("127.0.0.1", served.port, TOKEN))
    await page.goto(f"{served.address}/#/settings/schedules")
    return page


async def test_the_list_shows_each_order_pauses_it_and_never_holds_a_secret(browser: Browser, served: Served) -> None:
    for width, scheme in _SHOTS:
        page: Page = await _opened(browser, served, width, scheme)
        section: Locator = page.locator("[data-standing-orders]")
        await expect(section.get_by_role("heading", name="Standing orders")).to_be_visible()
        rows: Locator = section.locator(".set-row")
        await expect(rows).to_have_count(3)
        digest: Locator = rows.filter(has_text="Weekday digest")
        await expect(digest).to_contain_text("On a time")
        await expect(digest).to_contain_text("Starts a task")
        await expect(digest).to_contain_text("Has not fired yet")
        await expect(rows.filter(has_text="Landlord")).to_contain_text("When mail comes")
        await expect(rows.filter(has_text="Landlord")).to_contain_text("Tells you")
        await expect(rows.filter(has_text="Builds")).to_contain_text("When a service calls")
        # Edit goes where the kind is edited.
        await expect(digest.get_by_role("link", name="Edit Weekday digest")).to_have_attribute(
            "href", f"#/settings/schedules/{served.schedule.id}"
        )
        await expect(rows.filter(has_text="Builds").get_by_role("link", name="Edit Builds")).to_have_attribute(
            "href", "#/settings/hooks"
        )
        over: object = await page.evaluate(_OVERFLOW)
        assert isinstance(over, int | float) and over <= _OVER_PX, f"{width}: {over} px past the screen's edge"
        # The switch is the schedule's own: it pauses the schedule, and the row says so.
        await digest.get_by_role("switch", name="Pause Weekday digest").click()
        await expect(digest.get_by_role("switch", name="Resume Weekday digest")).to_have_attribute(
            "aria-checked", "false"
        )
        await expect(digest).to_contain_text("Paused")
        assert not (await served.runtime.store.get_schedule(served.schedule.id)).enabled
        await digest.get_by_role("switch", name="Resume Weekday digest").click()
        await expect(digest.get_by_role("switch", name="Pause Weekday digest")).to_have_attribute(
            "aria-checked", "true"
        )
        assert (await served.runtime.store.get_schedule(served.schedule.id)).enabled
        assert served.hook.secret not in await page.content()
        await page.context.close()
    async with httpx.AsyncClient(base_url=served.address, headers={"Authorization": f"Bearer {TOKEN}"}) as client:
        answer: httpx.Response = await client.get("/api/standing-orders")
    assert answer.status_code == 200
    assert [row["kind"] for row in answer.json()] == ["schedule", "watcher", "hook"]
    assert served.hook.secret not in answer.text
