"""The offer to run a schedule only when something changed (item 2362), through a real scheduler, a stand-in model and
the daemon's routes: the firings that found nothing new are written to their schedule as they end, the offer is made
once four of the last six did, the tap sets the source offered as the edit does and nothing else, a dismissal keeps it
away, and the Schedules page shows the offer and its two buttons at a desktop's width and a phone's."""

import asyncio
import time
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from playwright.async_api import Browser, Locator, Page, async_playwright, expect

from dotagent.agent.manager import RunManager
from dotagent.config import load_config
from dotagent.core.jsonutil import dumps_compact
from dotagent.core.types import JsonObject
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedCall, ScriptedTurn
from dotagent.llm.types import ChatRequest, DeltaSink, ModelInfo, ModelReply
from dotagent.runtime import Runtime, build_runtime, close_runtime
from dotagent.scheduler.idle import LOOKED, IdleState, RunEnd, note_end, read_idle, with_end
from dotagent.scheduler.runner import Scheduler
from dotagent.server.app import create_app
from dotagent.server.context import ServerContext
from dotagent.server.daemon import DotServer, bind_listener, serving_config
from dotagent.server.links import ui_url
from dotagent.store.models import RunRecord, ScheduleRecord

pytestmark = [pytest.mark.asyncio(loop_scope="module")]

TOKEN: str = "idle-schedules-token"
OPUS: str = "anthropic:claude-opus-5-5"
_WAIT_S: float = 60.0
FEED: str = "https://example.com/jobs.rss"
FEED_GOAL: str = f"See whether {FEED} lists a new job."
MAIL_GOAL: str = "Check the mail inbox for replies from clients and say what is new."


class Outcomes:
    """A provider whose run looks at the mail (a call that finds no account signed in, which counts all the same), then
    finishes done, saying it found nothing new while ``nothing_new`` is set."""

    def __init__(self) -> None:
        self.nothing_new: bool = False
        self.looked: bool = False

    @property
    def name(self) -> str:
        return "anthropic"

    async def complete(self, request: ChatRequest, sink: DeltaSink) -> ModelReply:
        if not self.looked:
            self.looked = True
            look: ScriptedTurn = ScriptedTurn(
                text="", calls=(ScriptedCall(tool="mail_search", arguments={"account": "owner@example.com"}),)
            )
            return await ScriptedProvider(self.name, [look]).complete(request, sink)
        self.looked = False
        answer: JsonObject = {"answer": "Nothing new." if self.nothing_new else "Two replies.", "success": True}
        if self.nothing_new:
            answer["nothing_new"] = True
        finish: ScriptedTurn = ScriptedTurn(text="", calls=(ScriptedCall(tool="finish", arguments=answer),))
        return await ScriptedProvider(self.name, [finish]).complete(request, sink)

    async def model_info(self, model: str) -> ModelInfo:
        return ModelInfo(
            id=model,
            vision=True,
            tools=True,
            thinking=True,
            context_length=1_000_000,
            own_context_length=None,
            window_source="provider",
            efforts=("low", "medium", "high"),
            free=False,
        )

    async def list_models(self) -> tuple[ModelInfo, ...]:
        return (await self.model_info("claude-opus-5-5"),)

    async def aclose(self) -> None:
        return None


MODEL: Outcomes = Outcomes()


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def runtime(tmp_path_factory: pytest.TempPathFactory) -> AsyncIterator[Runtime]:
    home: Path = tmp_path_factory.mktemp("home")
    (home / "config.toml").write_text(
        f'[browser]\nheadless = true\n\n[models]\nmain = "{OPUS}"\n\n'
        # A tick past the nightly reflection's time would start it, and drain() would wait on a model the test lacks.
        '[agent]\ngoal_mode = false\nreflection_time = "off"\n',
        encoding="utf-8",
    )
    patch: pytest.MonkeyPatch = pytest.MonkeyPatch()
    patch.setenv("DOT_HOME", str(home))
    patch.setenv("DOT_CHROME_DIR", str(tmp_path_factory.mktemp("chrome")))
    built: Runtime = await build_runtime(load_config(home / "config.toml"))
    await built.router.register("anthropic", MODEL)
    try:
        yield built
    finally:
        await close_runtime(built)
        patch.undo()


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def manager(runtime: Runtime) -> AsyncIterator[RunManager]:
    built: RunManager = RunManager(runtime)
    try:
        yield built
    finally:
        await built.shutdown()


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def scheduler(runtime: Runtime, manager: RunManager) -> AsyncIterator[Scheduler]:
    built: Scheduler = Scheduler(runtime, manager)
    try:
        yield built
    finally:
        await built.drain()


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def client(runtime: Runtime, manager: RunManager, scheduler: Scheduler) -> AsyncIterator[httpx.AsyncClient]:
    stopping: asyncio.Event = asyncio.Event()
    listener = bind_listener("127.0.0.1", 0)
    port: int = listener.getsockname()[1]
    context: ServerContext = ServerContext(
        runtime=runtime,
        manager=manager,
        scheduler=scheduler,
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
        async with httpx.AsyncClient(
            base_url=f"http://127.0.0.1:{port}", headers={"Authorization": f"Bearer {TOKEN}"}, timeout=_WAIT_S
        ) as http:
            yield http
    finally:
        server.should_exit = True
        stopping.set()
        await serving


async def _schedule(client: httpx.AsyncClient, body: JsonObject) -> ScheduleRecord:
    created: httpx.Response = await client.post("/api/schedules", json=body)
    assert created.status_code == 201, created.text
    return ScheduleRecord.model_validate(created.json()["record"])


async def _fired(
    runtime: Runtime, manager: RunManager, scheduler: Scheduler, schedule_id: str, nothing_new: bool
) -> str:
    """Fire the schedule at its time, its run ending done saying whether it found ``nothing_new``; the run's id once
    its watch is over."""
    MODEL.nothing_new = nothing_new
    due: ScheduleRecord = await runtime.store.get_schedule(schedule_id)
    assert due.next_run_at is not None
    await scheduler.tick(due.next_run_at + 1)
    run_id: str = scheduler._in_flight[schedule_id]
    async with asyncio.timeout(_WAIT_S):
        await manager.wait(run_id)
        await scheduler.drain()
    await asyncio.sleep(0.1)
    return run_id


async def _offers(client: httpx.AsyncClient) -> list[JsonObject]:
    answer: httpx.Response = await client.get("/api/schedule-offers")
    assert answer.status_code == 200, answer.text
    found: list[JsonObject] = answer.json()
    return found


async def _quiet_row(runtime: Runtime, schedule_id: str, quiet: int, mail: bool, pages: tuple[str, ...]) -> None:
    """Write a row of ends as six firings that read ``mail`` or ``pages`` would have, ``quiet`` of them nothing new."""
    state: IdleState = IdleState()
    for index in range(LOOKED):
        end: RunEnd = RunEnd(
            run_id=f"run_{schedule_id}_{index}", nothing_new=index < quiet, mail=mail, pages=pages, other=False
        )
        state = with_end(state, end)
    await runtime.store.kv_set(f"scheduler.idle.{schedule_id}", dumps_compact(state.model_dump(mode="json")))


async def test_firings_that_find_nothing_new_bring_the_offer_and_the_tap_sets_its_source_alone(
    runtime: Runtime, manager: RunManager, scheduler: Scheduler, client: httpx.AsyncClient
) -> None:
    mail: ScheduleRecord = await _schedule(
        client, {"name": "Client mail", "goal": MAIL_GOAL, "cron": "*/5 * * * *", "notify": "never"}
    )
    ran: list[str] = [await _fired(runtime, manager, scheduler, mail.id, index != 2) for index in range(LOOKED - 1)]
    # A run started by hand is the owner's ask, not a firing: it is not written to the row.
    MODEL.nothing_new = True
    started: httpx.Response = await client.post(f"/api/schedules/{mail.id}/run")
    assert started.status_code == 201, started.text
    async with asyncio.timeout(_WAIT_S):
        by_hand: RunRecord = await manager.wait(started.json()["id"])
        await scheduler.drain()
    await asyncio.sleep(0.1)
    assert by_hand.status == "done"
    state: IdleState = await read_idle(runtime.store, mail.id)
    assert [end.run_id for end in state.ends] == ran
    assert [end.nothing_new for end in state.ends] == [True, True, False, True, True]
    assert await _offers(client) == []
    ran.append(await _fired(runtime, manager, scheduler, mail.id, True))
    assert await _offers(client) == [
        {"schedule_id": mail.id, "name": "Client mail", "quiet": 5, "looked": 6, "sources": ["mail"], "kind": "mail"}
    ]
    before: ScheduleRecord = await runtime.store.get_schedule(mail.id)
    assert before.options.watch == ()
    took: httpx.Response = await client.post(f"/api/schedule-offers/{mail.id}/watch")
    assert took.status_code == 200, took.text
    after: ScheduleRecord = ScheduleRecord.model_validate(took.json()["record"])
    assert after.options.watch == ("mail",)
    # Everything else of it is as it was.
    assert after.options.model_copy(update={"watch": ()}) == before.options
    assert (after.name, after.goal, after.cron, after.mode, after.enabled) == (
        before.name,
        before.goal,
        before.cron,
        before.mode,
        before.enabled,
    )
    assert await _offers(client) == []
    assert (await read_idle(runtime.store, mail.id)).ends == ()
    again: httpx.Response = await client.post(f"/api/schedule-offers/{mail.id}/watch")
    assert again.status_code == 409, again.text


async def test_a_dismissed_offer_stays_away_and_nothing_is_changed_without_the_tap(
    runtime: Runtime, client: httpx.AsyncClient
) -> None:
    feed: ScheduleRecord = await _schedule(
        client,
        {"name": "Job feed", "goal": FEED_GOAL, "cron": "0 9 * * *"},
    )
    few: ScheduleRecord = await _schedule(client, {"name": "Busy feed", "goal": feed.goal, "cron": "0 10 * * *"})
    await _quiet_row(runtime, feed.id, 4, False, (FEED,))
    await _quiet_row(runtime, few.id, 3, False, (FEED,))
    offers: list[JsonObject] = [offer for offer in await _offers(client) if offer["schedule_id"] in (feed.id, few.id)]
    assert offers == [
        {
            "schedule_id": feed.id,
            "name": "Job feed",
            "quiet": 4,
            "looked": 6,
            "sources": [FEED],
            "kind": "page",
        }
    ]
    # An offer changes nothing by itself.
    assert (await runtime.store.get_schedule(feed.id)).options.watch == ()
    dismissed: httpx.Response = await client.post(f"/api/schedule-offers/{feed.id}/dismiss")
    assert dismissed.status_code == 204, dismissed.text
    assert all(offer["schedule_id"] != feed.id for offer in await _offers(client))
    assert (await client.post(f"/api/schedule-offers/{feed.id}/watch")).status_code == 409
    assert (await runtime.store.get_schedule(feed.id)).options.watch == ()
    assert (await client.post("/api/schedule-offers/sch_gone/dismiss")).status_code == 404
    # The offers live apart from /api/schedules/{id}: a Mac from before them answers the phone's read with the plain
    # 404 of a route it does not know ("Not Found", `daemonTooOld` on the phone): a Mac too old to make offers.
    unknown: httpx.Response = await client.get("/api/schedule-offers-from-a-later-dot")
    assert (unknown.status_code, unknown.json()["message"]) == (404, "Not Found")
    # A deleted schedule takes its row with it, and a run of it that ends afterwards writes none again.
    assert (await client.delete(f"/api/schedules/{few.id}")).status_code == 200
    assert await runtime.store.kv_get(f"scheduler.idle.{few.id}") is None
    ended: RunRecord = RunRecord(
        id="run_after_delete",
        thread_id="thr_gone",
        goal=FEED_GOAL,
        mode="task",
        model=OPUS,
        status="done",
        created_at=time.time(),
        finished_at=time.time(),
        result="Nothing new.",
        steps=1,
        input_tokens=0,
        output_tokens=0,
        parent_run_id=None,
        source="schedule",
        effort=None,
        speed="standard",
        once=None,
        approvals="ask",
        goal_mode=False,
        agent_id=None,
        rewindable=False,
    )
    await note_end(runtime.store, few.id, ended)
    assert await runtime.store.kv_get(f"scheduler.idle.{few.id}") is None


async def _schedules_page(browser: Browser, port: int, width: int, scheme: str, language: str) -> Page:
    phone: bool = width < 720
    page: Page = await browser.new_page(
        viewport={"width": width, "height": 900},
        color_scheme="dark" if scheme == "dark" else "light",
        is_mobile=phone,
        has_touch=phone,
        reduced_motion="reduce",
    )
    await page.add_init_script(f"localStorage.setItem('dot.uiLanguage', '{language}')")
    await page.goto(ui_url("127.0.0.1", port, TOKEN))
    await page.goto(f"http://127.0.0.1:{port}/#/settings/schedules")
    return page


@pytest.mark.browser
async def test_the_schedules_page_offers_the_watch_and_its_buttons_take_or_dismiss_it(
    runtime: Runtime, client: httpx.AsyncClient, tmp_path: Path
) -> None:
    inbox: ScheduleRecord = await _schedule(client, {"name": "Inbox check", "goal": MAIL_GOAL, "cron": "0 */2 * * *"})
    feed: ScheduleRecord = await _schedule(
        client,
        {
            "name": "Feed check",
            "goal": FEED_GOAL,
            "cron": "0 8 * * *",
        },
    )
    await _quiet_row(runtime, inbox.id, 5, True, ())
    await _quiet_row(runtime, feed.id, 4, False, (FEED,))
    port: int | None = client.base_url.port
    assert port is not None
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
        try:
            desktop: Page = await _schedules_page(browser, port, 1280, "light", "en")
            offer: Locator = desktop.locator(f'[data-idle="{inbox.id}"]')
            await expect(offer).to_contain_text(
                "This routine found nothing new in 5 of its last 6 tasks; run it only when something changes?"
            )
            await expect(offer).to_contain_text("inboxes of the mail accounts signed in")
            await expect(desktop.locator(f'[data-idle="{feed.id}"]')).to_contain_text("https://example.com/jobs.rss")
            await desktop.screenshot(path=str(tmp_path / "idle-1280-light-en.png"), full_page=True)
            await desktop.close()
            phone: Page = await _schedules_page(browser, port, 390, "dark", "tr")
            mine: Locator = phone.locator(f'[data-idle="{inbox.id}"]')
            await expect(mine).to_contain_text(
                "Bu zamanlama son 6 çalışmasında 5 kez yeni bir şey bulmadı; yalnızca bir şey değişince çalışsın mı?"
            )
            assert await phone.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            await phone.screenshot(path=str(tmp_path / "idle-390-dark-tr.png"), full_page=True)
            await mine.get_by_role("button", name="Inbox check yalnızca bir şey değişince çalışsın").click()
            await expect(phone.get_by_text("“Inbox check” artık yalnızca bir şey değişince çalışacak.")).to_be_visible()
            await expect(mine).to_have_count(0)
            assert (await runtime.store.get_schedule(inbox.id)).options.watch == ("mail",)
            await expect(phone.locator(f'[data-schedule="{inbox.id}"]')).to_contain_text("Inbox check")
            other: Locator = phone.locator(f'[data-idle="{feed.id}"]')
            await other.get_by_role("button", name="Feed check önerisini kapat").click()
            await expect(other).to_have_count(0)
            await phone.reload()
            await expect(phone.locator(f'[data-schedule="{feed.id}"]')).to_be_visible()
            await expect(phone.locator("[data-idle]")).to_have_count(0)
            assert (await runtime.store.get_schedule(feed.id)).options.watch == ()
            assert (await read_idle(runtime.store, feed.id)).dismissed
            await phone.screenshot(path=str(tmp_path / "idle-390-dark-tr-after.png"), full_page=True)
            await phone.close()
        finally:
            await browser.close()
