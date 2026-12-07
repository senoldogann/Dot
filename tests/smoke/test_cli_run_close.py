"""A ``dotx run`` that works in its own process closes its run manager before its runtime (item 1284): the skill work a
run's end starts in the background, whose question to the review model may still be waiting, is cut while the store
is open, so its cut-off model call is recorded. Closed the other way round, the work was cut once the process ended,
into a closed store, and each such call was logged as ``model_call_not_recorded``.

No model service is used: the scripted model plays the run, and the skill writer's question waits until it is cut.
"""

import asyncio
from collections.abc import Sequence

import pytest
import pytest_asyncio
from structlog.testing import capture_logs

from dotagent.agent.manager import RunManager
from dotagent.cli_run import close_here
from dotagent.config import AppConfig, load_default_config
from dotagent.core.paths import db_path, screenshots_dir
from dotagent.evals.runner import SCRIPTED_MODEL, eval_config, eval_environment, scratch_home
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedCall, ScriptedTurn
from dotagent.llm.calls import CALL_EVENT, CANCELLED
from dotagent.llm.router import parse_model_ref
from dotagent.llm.types import ChatRequest, DeltaSink, ModelInfo, ModelReply
from dotagent.runtime import Runtime, close_runtime, open_runtime
from dotagent.store.db import Store
from dotagent.store.models import EventRecord, RunRecord
from dotagent.tools.meta import FINISH_TOOL
from dotagent.tools.shell import read_login_env

_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider
_TIME_LIMIT_S: float = 60.0


class WaitingWriter:
    """The scripted model for the run's turns; the call after them, the skill writer's question, waits until it is
    cut, and says so."""

    def __init__(self, script: ScriptedProvider, turns: int) -> None:
        self._script: ScriptedProvider = script
        self._turns: int = turns
        self._served: int = 0
        self.asked: asyncio.Event = asyncio.Event()
        self.cut: bool = False

    @property
    def name(self) -> str:
        return self._script.name

    async def complete(self, request: ChatRequest, sink: DeltaSink) -> ModelReply:
        self._served += 1
        if self._served <= self._turns:
            return await self._script.complete(request, sink)
        self.asked.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            self.cut = True
            raise
        raise AssertionError("the skill writer's question was never cut")

    async def model_info(self, model: str) -> ModelInfo:
        return await self._script.model_info(model)

    async def list_models(self) -> tuple[ModelInfo, ...]:
        return await self._script.list_models()

    async def aclose(self) -> None:
        await self._script.aclose()


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def login_env() -> dict[str, str]:
    return await read_login_env(load_default_config().shell.login_env_timeout_s, ())


def _config() -> AppConfig:
    """An eval run's configuration with learned skills on after three acting steps, lessons off, and the scripted
    model as the review model too."""
    config: AppConfig = eval_config(load_default_config())
    return config.model_copy(
        update={
            "agent": config.agent.model_copy(update={"playbooks": True, "skill_min_steps": 3, "lessons": "off"}),
            "models": config.models.model_copy(update={"review": SCRIPTED_MODEL}),
        }
    )


def _turns() -> Sequence[ScriptedTurn]:
    read: ScriptedCall = ScriptedCall(tool="read_file", arguments={"path": "notes.txt"})
    return [
        ScriptedTurn(
            text="", calls=(ScriptedCall(tool="write_file", arguments={"path": "notes.txt", "content": "hi"}),)
        ),
        ScriptedTurn(text="", calls=(read,)),
        ScriptedTurn(text="", calls=(read,)),
        ScriptedTurn(
            text="", calls=(ScriptedCall(tool=FINISH_TOOL, arguments={"answer": "It holds hi.", "success": True}),)
        ),
    ]


async def test_closing_a_dotx_run_cuts_the_skill_work_while_its_store_is_open(login_env: dict[str, str]) -> None:
    turns: Sequence[ScriptedTurn] = _turns()
    with scratch_home() as home, eval_environment(home, {}), capture_logs() as logs:
        runtime: Runtime = await open_runtime(_config(), login_env)
        model: WaitingWriter = WaitingWriter(ScriptedProvider(_PROVIDER, turns), len(turns))
        await runtime.router.register(_PROVIDER, model)
        manager: RunManager = RunManager(runtime)
        try:
            run: RunRecord = await manager.start(
                "Keep hi in notes.txt.", "task", SCRIPTED_MODEL, None, "test", None, None, "standard", None, "ask",
                False, (),
            )  # fmt: skip
            async with asyncio.timeout(_TIME_LIMIT_S):
                ended: RunRecord = await manager.wait(run.id)
                await model.asked.wait()
        finally:
            await close_here(manager, runtime)
        store: Store = await Store.open(db_path(), screenshots_dir())
        try:
            events: list[EventRecord] = await store.list_events(run.id, 0, 1000)
        finally:
            await store.close()
    assert ended.status == "done"
    assert model.cut
    assert [entry for entry in logs if entry["event"] == "model_call_not_recorded"] == []
    # The cut-off question of the skill writer is on the run's record.
    cut: list[EventRecord] = [
        event
        for event in events
        if event.kind == CALL_EVENT and event.data["purpose"] == "playbook" and event.data["error"] == CANCELLED
    ]
    assert len(cut) == 1, [event.data for event in events if event.kind == CALL_EVENT]


async def test_dropping_the_learning_leaves_a_live_run_to_its_stop(login_env: dict[str, str]) -> None:
    """A run that a second Ctrl-C left working is not waited for, nor ended as a daemon's stop, by the close: the
    command still quits after ``_QUIT_WAIT_S``, and the daemon closes the run as its command's death."""
    with scratch_home() as home, eval_environment(home, {}):
        runtime: Runtime = await open_runtime(_config(), login_env)
        model: WaitingWriter = WaitingWriter(ScriptedProvider(_PROVIDER, []), 0)
        await runtime.router.register(_PROVIDER, model)
        manager: RunManager = RunManager(runtime)
        try:
            run: RunRecord = await manager.start(
                "Keep hi in notes.txt.", "task", SCRIPTED_MODEL, None, "test", None, None, "standard", None, "ask",
                False, (),
            )  # fmt: skip
            async with asyncio.timeout(_TIME_LIMIT_S):
                await model.asked.wait()
                await manager.drop_learning()
            still: list[str] = manager.active_run_ids()
            cut_by_the_drop: bool = model.cut
        finally:
            await manager.shutdown()
            await close_runtime(runtime)
    assert run.id in still
    assert not cut_by_the_drop


async def test_a_shutdown_waits_for_what_a_run_does_past_its_end(
    login_env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A run's end wakes its waiter before its tail is over (the trace of its notes, its chat's queue): a shutdown right
    after waits for that tail, so the store that closes next is not closed under it (main's gate, run 47735009155:
    `queue_not_followed` with "Cannot operate on a closed database")."""
    turns: Sequence[ScriptedTurn] = _turns()
    with scratch_home() as home, eval_environment(home, {}):
        runtime: Runtime = await open_runtime(eval_config(load_default_config()), login_env)
        await runtime.router.register(_PROVIDER, ScriptedProvider(_PROVIDER, turns))
        manager: RunManager = RunManager(runtime)
        traced: asyncio.Event = asyncio.Event()
        # The tail's first step, slowed so that the stop comes inside it.
        trace = manager._trace_notes

        async def slow_trace(run_id: str, answer: str) -> None:
            await asyncio.sleep(0.5)
            await trace(run_id, answer)
            traced.set()

        monkeypatch.setattr(manager, "_trace_notes", slow_trace)
        try:
            run: RunRecord = await manager.start(
                "Keep hi in notes.txt.", "task", SCRIPTED_MODEL, None, "test", None, None, "standard", None, "ask",
                False, (),
            )  # fmt: skip
            async with asyncio.timeout(_TIME_LIMIT_S):
                ended: RunRecord = await manager.wait(run.id)
        finally:
            await manager.shutdown()
            done_at_shutdown: bool = traced.is_set()
            await close_runtime(runtime)
    assert ended.status == "done"
    assert done_at_shutdown
