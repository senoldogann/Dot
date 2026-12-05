"""A schedule's watched sources (item 2138), end to end against the real store, the real scheduler and a real page
served on this Mac: an unchanged page after a run that ended done starts no run and calls no model, a changed page, a
page that cannot be read, a page never read and the regular look each start the run, and what a firing read becomes the
schedule's only once its run ended done, so that a change is never skipped."""

import asyncio
import threading
import time
from collections.abc import AsyncIterator, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import pytest
import pytest_asyncio

from dotagent.agent.manager import RunManager
from dotagent.config import load_config
from dotagent.core.errors import DotError, InvalidValueError
from dotagent.llm.types import Effort, Speed
from dotagent.policy.types import ApprovalMode
from dotagent.runtime import Runtime, build_runtime, close_runtime
from dotagent.scheduler.plans import UNSET_OPTIONS, ScheduleRequest, create_schedule, remove_schedule
from dotagent.scheduler.runner import Scheduler
from dotagent.scheduler.watch import QUIET_STATUS, keep_done, read_state
from dotagent.server.app import create_app
from dotagent.server.context import ServerContext
from dotagent.store.models import OwnerWord, RunMode, RunRecord, RunStatus, ScheduleRecord

pytestmark = pytest.mark.asyncio(loop_scope="module")

GOAL: str = "Say what is new on the board."
TOKEN: str = "watch-token"


class _Page:
    """What the page served answers: its status and its HTML."""

    status: int = 200
    body: str = "<html><body><h1>Jobs</h1><ul><li>One</li></ul></body></html>"


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        port: str = str(self.headers.get("Host", "")).rsplit(":", 1)[-1]
        moves: dict[str, str] = {
            "/moved": "/jobs",
            "/away": f"http://localhost:{port}/jobs",
            "/loop": "/loop",
        }
        if self.path in moves:
            self.send_response(302)
            self.send_header("Location", moves[self.path])
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        data: bytes = _Page.body.encode("utf-8")
        self.send_response(_Page.status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format: str, *args: object) -> None:
        return


@pytest.fixture(scope="module")
def page() -> Iterator[str]:
    server: ThreadingHTTPServer = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread: threading.Thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/jobs"
    finally:
        server.shutdown()
        server.server_close()


@pytest.fixture(scope="module")
def home(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path: Path = tmp_path_factory.mktemp("home")
    (path / "config.toml").write_text(
        '[scheduler]\ntick_s = 0.2\nwatch_look_every = 3\n\n[agent]\ngoal_mode = false\nreflection_time = "off"\n',
        encoding="utf-8",
    )
    return path


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def runtime(home: Path) -> AsyncIterator[Runtime]:
    patch: pytest.MonkeyPatch = pytest.MonkeyPatch()
    patch.setenv("DOT_HOME", str(home))
    built: Runtime = await build_runtime(load_config(home / "config.toml"))
    try:
        yield built
    finally:
        await close_runtime(built)
        patch.undo()


@pytest_asyncio.fixture(autouse=True, loop_scope="module")
async def fresh(runtime: Runtime) -> None:
    for record in await runtime.store.list_schedules():
        await remove_schedule(runtime.store, record.id)
    _Page.status = 200
    _Page.body = "<html><body><h1>Jobs</h1><ul><li>One</li></ul></body></html>"


class _Started(RunManager):
    """A manager that keeps what a firing's run would start with, then refuses to start it, so no model is needed."""

    def __init__(self, runtime: Runtime) -> None:
        super().__init__(runtime)
        self.openings: list[str] = []

    async def start_firing(
        self,
        goal: str,
        opening: str,
        mode: RunMode,
        model: str | None,
        thread_id: str,
        effort: Effort | None,
        speed: Speed,
        approvals: ApprovalMode | None,
        goal_mode: bool | None,
        carried: tuple[str, ...],
        owner_words: tuple[OwnerWord, ...],
        skills: tuple[str, ...] = (),
        from_outside: bool = False,
        *,
        spoken: bool,
    ) -> RunRecord:
        self.openings.append(opening)
        raise DotError("kept for the test", {})


def _request(sources: tuple[str, ...], cron: str | None, check: str | None) -> ScheduleRequest:
    return ScheduleRequest(
        name="Board",
        goal=GOAL,
        cron=cron,
        at=None if cron is not None else "2099-01-01T09:00",
        mode="research",
        options=UNSET_OPTIONS.model_copy(update={"watch": sources, "precheck": check}),
    )


async def _schedule(runtime: Runtime, sources: tuple[str, ...]) -> ScheduleRecord:
    return await create_schedule(
        runtime.store,
        runtime.config.scheduler,
        runtime.schedule_zone,
        _request(sources, "0 9 * * *", None),
        time.time(),
        None,
    )


async def _fire(runtime: Runtime, manager: _Started, schedule_id: str) -> tuple[ScheduleRecord, str | None]:
    """One firing of the schedule: the schedule after it, and the opening of the run it would have started, if any."""
    record: ScheduleRecord = await runtime.store.get_schedule(schedule_id)
    assert record.next_run_at is not None
    before: int = len(manager.openings)
    await Scheduler(runtime, manager).tick(record.next_run_at + 5)
    after: ScheduleRecord = await runtime.store.get_schedule(schedule_id)
    assert after.next_run_at is not None and after.next_run_at > record.next_run_at
    return after, manager.openings[-1] if len(manager.openings) > before else None


async def _done(runtime: Runtime, schedule_id: str) -> None:
    """What the scheduler does when a firing's run ends done."""
    await keep_done(runtime.store, schedule_id)


async def test_an_unchanged_page_after_a_done_run_starts_no_run(runtime: Runtime, page: str) -> None:
    manager: _Started = _Started(runtime)
    record: ScheduleRecord = await _schedule(runtime, (page,))
    _, first = await _fire(runtime, manager, record.id)
    assert first is not None and "read for the first time" in first and GOAL in first
    await _done(runtime, record.id)
    after, opening = await _fire(runtime, manager, record.id)
    assert opening is None
    assert after.last_status == QUIET_STATUS
    assert after.skipped_in_row == 0
    assert (await read_state(runtime.store, record.id)).quiet_in_row == 1


async def test_a_change_wakes_the_run_and_a_run_not_done_keeps_it_a_change(runtime: Runtime, page: str) -> None:
    manager: _Started = _Started(runtime)
    record: ScheduleRecord = await _schedule(runtime, (page,))
    await _fire(runtime, manager, record.id)
    await _done(runtime, record.id)
    _Page.body = "<html><body><h1>Jobs</h1><ul><li>One</li><li>Two</li></ul></body></html>"
    _, changed = await _fire(runtime, manager, record.id)
    assert changed is not None and "changed since its last run" in changed and page in changed
    # Its run did not end done (here it did not start): the next firing sees the same change, never quiet.
    _, again = await _fire(runtime, manager, record.id)
    assert again is not None and "changed since its last run" in again
    await _done(runtime, record.id)
    _, quiet = await _fire(runtime, manager, record.id)
    assert quiet is None


async def test_a_script_only_change_is_no_change(runtime: Runtime, page: str) -> None:
    manager: _Started = _Started(runtime)
    record: ScheduleRecord = await _schedule(runtime, (page,))
    await _fire(runtime, manager, record.id)
    await _done(runtime, record.id)
    _Page.body = (
        "<html><head><script>var token='a1b2';</script></head><body><h1>Jobs</h1><ul><li>One</li></ul></body></html>"
    )
    _, opening = await _fire(runtime, manager, record.id)
    assert opening is None


async def test_a_page_that_cannot_be_read_wakes_the_run(runtime: Runtime, page: str) -> None:
    manager: _Started = _Started(runtime)
    record: ScheduleRecord = await _schedule(runtime, (page,))
    await _fire(runtime, manager, record.id)
    await _done(runtime, record.id)
    _Page.status = 429
    after, opening = await _fire(runtime, manager, record.id)
    assert opening is not None and "could not be read" in opening and "HTTP 429" in opening
    assert after.last_status != QUIET_STATUS


async def test_a_redirect_is_followed_on_its_host_only(runtime: Runtime, page: str) -> None:
    manager: _Started = _Started(runtime)
    moved: str = page.replace("/jobs", "/moved")
    record: ScheduleRecord = await _schedule(runtime, (moved,))
    await _fire(runtime, manager, record.id)
    await _done(runtime, record.id)
    _, quiet = await _fire(runtime, manager, record.id)
    assert quiet is None
    away: ScheduleRecord = await _schedule(runtime, (page.replace("/jobs", "/away"),))
    _, opening = await _fire(runtime, manager, away.id)
    assert opening is not None and "redirected to another host" in opening
    looping: ScheduleRecord = await _schedule(runtime, (page.replace("/jobs", "/loop"),))
    _, looped = await _fire(runtime, manager, looping.id)
    assert looped is not None and "redirected more than 3 times" in looped


async def test_the_regular_look_wakes_the_run_after_quiet_firings(runtime: Runtime, page: str) -> None:
    manager: _Started = _Started(runtime)
    record: ScheduleRecord = await _schedule(runtime, (page,))
    await _fire(runtime, manager, record.id)
    await _done(runtime, record.id)
    openings: list[str | None] = [(await _fire(runtime, manager, record.id))[1] for _ in range(3)]
    # watch_look_every = 3: two quiet firings, then the third runs the model all the same.
    assert openings[0] is None and openings[1] is None
    assert openings[2] is not None and "regular look" in openings[2]


async def test_watched_sources_are_refused_where_they_cannot_hold(runtime: Runtime, page: str) -> None:
    config = runtime.config.scheduler
    zone = runtime.schedule_zone
    with pytest.raises(InvalidValueError, match="repeating schedule"):
        await create_schedule(runtime.store, config, zone, _request((page,), None, None), time.time(), None)
    with pytest.raises(InvalidValueError, match="not both"):
        await create_schedule(runtime.store, config, zone, _request((page,), "0 9 * * *", "x.sh"), time.time(), None)
    with pytest.raises(InvalidValueError, match="watched source"):
        await create_schedule(
            runtime.store, config, zone, _request(("ftp://example.com/a",), "0 9 * * *", None), time.time(), None
        )


async def _run(runtime: Runtime, thread_id: str, source: str, status: RunStatus, tokens: int) -> None:
    run: RunRecord = await runtime.store.create_run(
        thread_id,
        GOAL,
        "task",
        "ollama:llama3",
        None,
        source,
        "medium",
        "standard",
        None,
        "ask",
        False,
        None,
        None,
    )
    await runtime.store.add_run_tokens(run.id, tokens, 0)
    await runtime.store.finish_run(run.id, status, "ok")


async def test_the_results_of_a_routine_and_of_the_week_count_verified_ends_and_quiet_firings(
    runtime: Runtime, page: str
) -> None:
    """Item 2139: a schedule's runs that ended and those that ended done, its quiet firings and the tokens they saved
    at its runs' mean, through ``GET /api/schedules/results``, and the week's whole in ``GET /api/usage``."""
    manager: _Started = _Started(runtime)
    record: ScheduleRecord = await _schedule(runtime, (page,))
    await _fire(runtime, manager, record.id)
    await _done(runtime, record.id)
    await _fire(runtime, manager, record.id)
    thread = await runtime.store.create_thread("Board", "schedule")
    await runtime.store.link_schedule_thread(thread.id, record.id)
    await _run(runtime, thread.id, "schedule", "done", 3_000)
    await _run(runtime, thread.id, "schedule", "failed", 1_000)
    other = await runtime.store.create_thread("Owner's", "ui")
    await _run(runtime, other.id, "ui", "done", 500)
    context: ServerContext = ServerContext(
        runtime=runtime,
        manager=manager,
        scheduler=None,
        token=TOKEN,
        host="127.0.0.1",
        port=18772,
        started_at=time.time(),
        stopping=asyncio.Event(),
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(context)),
        base_url="http://127.0.0.1:18772",
        headers={"Authorization": f"Bearer {TOKEN}"},
    ) as client:
        routines: httpx.Response = await client.get("/api/schedules/results", params={"days": 7})
        usage: httpx.Response = await client.get("/api/usage", params={"days": 7})
    assert routines.status_code == 200, routines.text
    mine: dict[str, object] = next(entry for entry in routines.json() if entry["schedule_id"] == record.id)
    assert (mine["runs"], mine["verified"], mine["tokens"], mine["quiet"], mine["saved_tokens"]) == (
        2,
        1,
        4_000,
        1,
        2_000,
    )
    assert usage.status_code == 200, usage.text
    week: dict[str, object] = usage.json()["results"]
    assert (week["runs"], week["verified"], week["tokens"], week["quiet"]) == (3, 2, 4_500, 1)
    assert isinstance(week["cost"], dict)
