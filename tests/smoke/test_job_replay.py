"""A schedule's browser steps recorded and replayed (item 2742), through a real scheduler, run manager, gate, browser
tools and headless Chrome, against a local jobs board, with a stand-in model that reads the refs off the page it was
shown. Two firings done by the model make the same chain, which binds it; the third firing replays it before the
model's first step, and the model only answers; a renamed link stops the fourth firing's replay at that step and the
model reads the page and goes on from there; and an owner's rule that asks about the search makes the fifth firing's
replayed search wait for the owner, whose no stops the replay there."""

import asyncio
import re
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from pathlib import Path

import httpx
import pytest
import pytest_asyncio

from dotagent.agent.job_replay import JOB_REPLAY_EVENT
from dotagent.agent.manager import RunManager
from dotagent.browser.job_replay import JobRecording
from dotagent.browser.job_replay_store import job_replays_dir, read_recording
from dotagent.config import AppConfig, load_config
from dotagent.core.errors import EvalError
from dotagent.core.types import JsonObject
from dotagent.evals.runner import eval_config
from dotagent.evals.site import serve_recording_site
from dotagent.evals.types import SiteEndpoint, SitePage
from dotagent.llm.types import ChatRequest, DeltaSink, Message, ModelInfo, ModelReply, ToolCall, Usage
from dotagent.runtime import Runtime, build_runtime, close_runtime
from dotagent.scheduler.plans import UNSET_OPTIONS, ScheduleRequest, create_schedule
from dotagent.scheduler.runner import Scheduler
from dotagent.store.models import ApprovalRecord, EventRecord, RunRecord, ScheduleRecord

pytestmark = [pytest.mark.browser, pytest.mark.asyncio(loop_scope="module")]

_MODEL: str = "anthropic:claude-opus-5-5"
_WAIT_S: float = 120.0
_POLL_S: float = 0.1
_GOAL: str = "Look at the newest React developer listings at {site}/home and say which one is first."


def _page(path: str, body: str) -> SitePage:
    return SitePage(path=path, status=200, body=body, location=None)


def _html(title: str, *body: str) -> str:
    return f"<!doctype html><html><head><title>{title}</title></head><body>{''.join(body)}</body></html>"


_PAGES: tuple[SitePage, ...] = (
    _page("/home", _html("Jobs board", "<h1>Jobs board</h1>", '<p><a href="/listings">Listings</a></p>')),
    _page(
        "/listings",
        _html(
            "Listings",
            "<h1>Listings</h1>",
            '<form action="/results" method="get" role="search">',
            '<input type="search" name="q" aria-label="Search"></form>',
        ),
    ),
    _page("/results", _html("Results", "<h1>Results for {q}</h1>", '<p><a href="/newest">{last_newest}</a></p>')),
    _page("/newest", _html("Newest", "<h1>Newest</h1>", '<p><a href="/job/7">React developer at Acme</a></p>')),
)
# The label of the link to the newest listings is what the site holds: a POST here renames it, as a site redesigned
# between two firings does.
_LABEL: SiteEndpoint = SiteEndpoint(
    path="/admin/label", delay_s=0.0, answer=_html("Renamed", "<p>Renamed</p>"), holds={"newest": "Newest first"}
)

type Turn = Callable[[str], tuple[ToolCall, ...]]


def _ref(page: str, role: str, name: str) -> str:
    found: re.Match[str] | None = re.search(rf'{role} "{re.escape(name)}"[^\n]*?\[ref=([a-z0-9]+)\]', page)
    if found is None:
        raise EvalError("the stand-in model did not find its element on the page", {"role": role, "name": name})
    return found.group(1)


def _call(tool: str, arguments: JsonObject) -> tuple[ToolCall, ...]:
    return (ToolCall(id=f"call_{time.monotonic_ns()}", name=tool, arguments=arguments),)


def _open(site: str) -> Turn:
    return lambda page: _call("browser_open", {"url": f"{site}/home"})


def _click(name: str) -> Turn:
    return lambda page: _call("browser_act", {"steps": [{"action": "click", "ref": _ref(page, "link", name)}]})


def _search(page: str) -> tuple[ToolCall, ...]:
    field_ref: str = _ref(page, "searchbox", "Search")
    return _call(
        "browser_act",
        {
            "steps": [
                {"action": "fill", "ref": field_ref, "text": "React developer"},
                {"action": "press", "ref": field_ref, "key": "Enter"},
            ]
        },
    )


def _look(page: str) -> tuple[ToolCall, ...]:
    return _call("browser_snapshot", {})


def _finish(page: str) -> tuple[ToolCall, ...]:
    return _call("finish", {"answer": "The first listing is React developer at Acme.", "success": True})


@dataclass
class Steps:
    """The stand-in model: each step of a run is the next turn of the firing's script, read against the latest tool
    result the run was handed; a call with no tools (a side question) is answered in words. It keeps the first message
    of each run's first step, and how many steps each firing asked for."""

    script: list[Turn] = field(default_factory=list)
    steps: int = 0
    openings: list[str] = field(default_factory=list)

    @property
    def name(self) -> str:
        return "anthropic"

    def play(self, script: list[Turn]) -> None:
        self.script, self.steps = list(script), 0

    async def complete(self, request: ChatRequest, sink: DeltaSink) -> ModelReply:
        if not request.tools:
            return _reply(request, "Fine.", ())
        if not self.script:
            raise EvalError("the stand-in model has no step left for this firing", {"steps": self.steps})
        if self.steps == 0:
            # The goal's message and the notes under it: the replay's note is the goal's last paragraph.
            said: list[str] = [message.content for message in request.messages if message.role == "user"]
            self.openings.append(next(text for text in reversed(said) if "[Dot replayed" in text or _GOAL[:20] in text))
        self.steps += 1
        tools: list[Message] = [message for message in request.messages if message.role == "tool"]
        return _reply(request, "", self.script.pop(0)(tools[-1].content if tools else ""))

    async def model_info(self, model: str) -> ModelInfo:
        return ModelInfo(
            id=model,
            vision=False,
            tools=True,
            thinking=False,
            context_length=1_000_000,
            own_context_length=None,
            window_source="provider",
            efforts=(),
            free=False,
        )

    async def list_models(self) -> tuple[ModelInfo, ...]:
        return (await self.model_info("claude-opus-5-5"),)

    async def aclose(self) -> None:
        return None


def _reply(request: ChatRequest, text: str, calls: tuple[ToolCall, ...]) -> ModelReply:
    return ModelReply(
        model=request.model,
        text=text,
        thinking="",
        tool_calls=calls,
        usage=Usage(input_tokens=1000, output_tokens=50, cached_tokens=0),
        finish="tool_calls" if calls else "stop",
        raw_finish="tool_calls" if calls else "stop",
        raw=(),
    )


MODEL: Steps = Steps()


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def runtime(tmp_path_factory: pytest.TempPathFactory) -> AsyncIterator[Runtime]:
    home: Path = tmp_path_factory.mktemp("home")
    (home / "config.toml").write_text(f'[models]\nmain = "{_MODEL}"\n', encoding="utf-8")
    patch: pytest.MonkeyPatch = pytest.MonkeyPatch()
    patch.setenv("DOT_HOME", str(home))
    patch.setenv("DOT_CHROME_DIR", str(tmp_path_factory.mktemp("chrome")))
    config: AppConfig = eval_config(load_config(home / "config.toml"))
    built: Runtime = await build_runtime(config)
    await built.router.register("anthropic", MODEL)
    try:
        yield built
    finally:
        await close_runtime(built)
        patch.undo()


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def scheduler(runtime: Runtime) -> AsyncIterator[tuple[Scheduler, RunManager]]:
    manager: RunManager = RunManager(runtime)
    built: Scheduler = Scheduler(runtime, manager)
    try:
        yield built, manager
    finally:
        await built.stop()
        await manager.shutdown()
        await built.drain()


async def _fire(runtime: Runtime, scheduler: tuple[Scheduler, RunManager], schedule: ScheduleRecord) -> RunRecord:
    """Fire the schedule by hand and wait for its run's end."""
    run: RunRecord = await scheduler[0].fire_by_hand(schedule.id, time.time())
    async with asyncio.timeout(_WAIT_S):
        await scheduler[1].wait(run.id)
    return await runtime.store.get_run(run.id)


async def _recording(schedule: ScheduleRecord, ready: Callable[[JobRecording | None], bool]) -> JobRecording | None:
    """The schedule's recording once ``ready`` holds of it: a run's recording is written after its end is told."""
    async with asyncio.timeout(_WAIT_S):
        while True:
            recording: JobRecording | None = await asyncio.to_thread(read_recording, job_replays_dir(), schedule.id)
            if ready(recording):
                return recording
            await asyncio.sleep(_POLL_S)


async def _events(runtime: Runtime, run_id: str, kind: str) -> list[EventRecord]:
    return [event for event in await runtime.store.list_events(run_id, 0, 10_000) if event.kind == kind]


async def _replayed_calls(runtime: Runtime, run_id: str) -> list[str]:
    return [
        str(event.data["tool"])
        for event in await _events(runtime, run_id, "tool_call")
        if event.data.get("via") == "job_replay"
    ]


async def test_a_schedule_s_steps_replay_stop_at_a_change_and_wait_for_the_owner_s_rule(
    runtime: Runtime, scheduler: tuple[Scheduler, RunManager]
) -> None:
    with serve_recording_site(_PAGES, (_LABEL,)) as site:
        schedule: ScheduleRecord = await create_schedule(
            runtime.store,
            runtime.config.scheduler,
            runtime.schedule_zone,
            ScheduleRequest(
                name="Newest React listings",
                goal=_GOAL.replace("{site}", site.address),
                cron="0 9 * * *",
                at=None,
                mode="task",
                options=UNSET_OPTIONS,
            ),
            time.time(),
            None,
        )
        by_hand: list[Turn] = [
            _open(site.address),
            _click("Listings"),
            _search,
            _click("Newest first"),
            _finish,
        ]

        # Two firings the model does whole make the same chain: the first waits, the second binds it.
        MODEL.play(by_hand)
        first: RunRecord = await _fire(runtime, scheduler, schedule)
        assert first.status == "done", first.result
        waiting: JobRecording | None = await _recording(schedule, lambda found: found is not None)
        assert waiting is not None and waiting.binding is None and waiting.candidate is not None
        MODEL.play(by_hand)
        second: RunRecord = await _fire(runtime, scheduler, schedule)
        assert second.status == "done", second.result
        bound: JobRecording | None = await _recording(
            schedule, lambda found: found is not None and found.binding is not None
        )
        assert bound is not None and bound.binding is not None and bound.binding.version == 1

        # The third firing replays every step before the model's first step: the model only answers.
        MODEL.play([_finish])
        third: RunRecord = await _fire(runtime, scheduler, schedule)
        assert third.status == "done", third.result
        assert MODEL.steps == 1
        assert MODEL.openings[-1].endswith("go on with the rest of the task from there.]"), MODEL.openings[-1]
        assert "all 4 steps on 127.0.0.1 went through" in MODEL.openings[-1], MODEL.openings[-1]
        assert await _replayed_calls(runtime, third.id) == ["browser_open", "browser_act", "browser_act", "browser_act"]
        replayed: list[EventRecord] = await _events(runtime, third.id, JOB_REPLAY_EVENT)
        assert [(e.data["done"], e.data["steps"], e.data["total"]) for e in replayed] == [(True, 4, 4)]

        # The link is renamed: the replay stops before that step, nothing of it sent, and the model clicks it.
        async with httpx.AsyncClient() as http:
            renamed: httpx.Response = await http.post(f"{site.address}/admin/label", data={"newest": "Latest first"})
        assert renamed.status_code == 200
        MODEL.play([_look, _click("Latest first"), _finish])
        fourth: RunRecord = await _fire(runtime, scheduler, schedule)
        assert fourth.status == "done", fourth.result
        assert MODEL.steps == 3
        stopped: list[EventRecord] = await _events(runtime, fourth.id, JOB_REPLAY_EVENT)
        assert [(e.data["done"], e.data["steps"], e.data["stopped_at"], e.data["reason"]) for e in stopped] == [
            (False, 3, 4, "not_found")
        ]
        assert "steps 1 to 3 of 4 went through" in MODEL.openings[-1], MODEL.openings[-1]
        # The model's finish records the healed chain as the next to bind; the bound one stays until a second run.
        healed: JobRecording | None = await _recording(
            schedule, lambda found: found is not None and found.candidate is not None
        )
        assert healed is not None and healed.binding is not None and healed.binding.version == 1

        # The owner's rule asks about the search: the replayed fill waits for the owner like the model's would, and
        # their no stops the replay there.
        await runtime.store.add_rule("ask", "browser_act", "'Search'", "Ask before a search on the jobs board")
        MODEL.play([_finish])
        fired: asyncio.Task[RunRecord] = asyncio.create_task(_fire(runtime, scheduler, schedule))
        asked: list[ApprovalRecord] = []
        async with asyncio.timeout(_WAIT_S):
            while not asked:
                asked = await runtime.store.list_approvals("pending", 10)
                await asyncio.sleep(_POLL_S)
        assert "'Search'" in asked[0].summary, asked[0].summary
        await runtime.approvals.resolve(asked[0].id, False, "test", "", None)
        fifth: RunRecord = await fired
        assert fifth.status == "done", fifth.result
        refused: list[EventRecord] = await _events(runtime, fifth.id, JOB_REPLAY_EVENT)
        assert [(e.data["steps"], e.data["reason"]) for e in refused] == [(1, "refused")]
        assert "the refusal stands" in MODEL.openings[-1], MODEL.openings[-1]
        assert [record.path for record in site.taken()] == ["/admin/label"]
