"""How Dot watches its own health in use (item 2486), against the real store and run manager: the nightly report is
kept as a line of the chat "Dot'un sağlığı" and its first line is told to the owner. Nothing here reaches a model
service or a provider."""

import asyncio
import time
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import pytest_asyncio

from dotagent.agent.manager import RunManager
from dotagent.config import load_config
from dotagent.core.types import JsonObject
from dotagent.events import SYSTEM_RUN_ID
from dotagent.health.night import CHAT_KEY, REPORT_AT_KEY, nightly_report
from dotagent.health.report import TITLE as REPORT_TITLE
from dotagent.health.report import HealthReport
from dotagent.notify.owner import OWNER_TOLD_EVENT
from dotagent.runtime import Runtime, build_runtime, close_runtime
from dotagent.store.models import EventRecord, RunRecord

OPUS: str = "anthropic:claude-opus-5-5"


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def runtime(tmp_path_factory: pytest.TempPathFactory) -> AsyncIterator[Runtime]:
    home: Path = tmp_path_factory.mktemp("home")
    (home / "config.toml").write_text(
        f'[browser]\nheadless = true\n\n[models]\nmain = "{OPUS}"\n\n[agent]\ngoal_mode = false\n'
        'reflection_time = "off"\n',
        encoding="utf-8",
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


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def manager(runtime: Runtime) -> AsyncIterator[RunManager]:
    built: RunManager = RunManager(runtime)
    try:
        yield built
    finally:
        await built.shutdown()


class Told:
    """What Dot told the owner while it listens."""

    def __init__(self) -> None:
        self.owner: list[JsonObject] = []
        self.heard: asyncio.Event = asyncio.Event()

    async def listen(self, runtime: Runtime, ready: asyncio.Event) -> None:
        async with runtime.bus.subscribe(SYSTEM_RUN_ID) as events:
            ready.set()
            while True:
                event: EventRecord = await events.queue.get()
                if event.kind == OWNER_TOLD_EVENT:
                    self.owner.append(event.data)
                    self.heard.set()


@pytest_asyncio.fixture(loop_scope="module")
async def told(runtime: Runtime) -> AsyncIterator[Told]:
    listener: Told = Told()
    ready: asyncio.Event = asyncio.Event()
    task: asyncio.Task[None] = asyncio.create_task(listener.listen(runtime, ready))
    await ready.wait()
    try:
        yield listener
    finally:
        task.cancel()


async def _settled(told: Told) -> None:
    """Wait until the bus has carried a tell to the listener."""
    async with asyncio.timeout(10):
        await told.heard.wait()


@pytest.mark.asyncio(loop_scope="module")
async def test_the_nightly_report_is_kept_in_its_chat_and_its_first_line_told(
    runtime: Runtime, manager: RunManager, told: Told
) -> None:
    failed: RunRecord = await runtime.store.create_run(
        (await runtime.store.create_thread("work", "ui")).id,
        "a task that fails",
        "task",
        OPUS,
        None,
        "ui",
        "medium",
        "standard",
        None,
        "ask",
        False,
        None,
        None,
    )
    await runtime.store.finish_run(failed.id, "failed", "The model service refused the call.")
    now: float = time.time() + 1
    report: HealthReport = await nightly_report(runtime, manager, now)
    assert "Görevler: 1 başladı, 0 bitti, 1 başarısız" in report.text()
    await _settled(told)
    (tell,) = told.owner
    assert tell["title"] == REPORT_TITLE
    assert tell["text"] == report.headline
    line: RunRecord = await runtime.store.get_run(str(tell["url"]).removeprefix("#/runs/"))
    assert line.result == report.text()
    assert line.thread_id == await runtime.store.kv_get(CHAT_KEY)
    assert await runtime.store.kv_get(REPORT_AT_KEY) == repr(now)
