"""A stop of the daemon, in the real loop, store and scheduler, on a scripted model in a throw-away home: a step it cuts
keeps the results of the calls that had ended, so only the calls it cut are left for a resumed run to look at. No model
is called.
"""

import asyncio
from pathlib import Path

import pytest
import pytest_asyncio

from dotagent.agent.manager import RunManager
from dotagent.agent.resume import InterruptedCall, interrupted_calls
from dotagent.config import load_default_config
from dotagent.evals.runner import SCRIPTED_MODEL, eval_config, eval_environment, scratch_home
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedCall, ScriptedTurn
from dotagent.events import Subscription
from dotagent.llm.router import parse_model_ref
from dotagent.llm.types import (
    Message,
    ToolCall,
    assistant_message,
    tool_message,
    user_message,
)
from dotagent.runtime import Runtime, close_runtime, open_runtime
from dotagent.server import UI_SOURCE
from dotagent.store.endings import RESULT_SHUTDOWN
from dotagent.store.models import EventRecord, RunRecord
from dotagent.tools.shell import read_login_env

pytestmark = pytest.mark.asyncio(loop_scope="module")

GOAL: str = "Build report.md from data.csv."
_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider
_TIME_LIMIT_S: float = 60.0
# Runs until the test creates the file ``stop``, at most 30 seconds: the shell tool starts each command in a session of
# its own, so the end of the run does not reach it.
_WAIT_COMMAND: str = "for i in $(seq 300); do [ -e stop ] && break; sleep 0.1; done"
WRITE: ScriptedCall = ScriptedCall(tool="write_file", arguments={"path": "report.md", "content": "# Report"})
SHELL: ScriptedCall = ScriptedCall(tool="shell", arguments={"command": _WAIT_COMMAND})


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def login_env() -> dict[str, str]:
    return await read_login_env(load_default_config().shell.login_env_timeout_s, ())


async def _call_starts(subscription: Subscription, run_id: str, tool: str) -> None:
    """Wait until run ``run_id`` starts a call of ``tool``."""
    while True:
        event: EventRecord = await subscription.queue.get()
        if event.run_id == run_id and event.kind == "tool_call" and event.data.get("tool") == tool:
            return


def _let_the_command_end(workspace: Path) -> None:
    """The cut command goes on in a session of its own: let it end."""
    if workspace.is_dir():
        (workspace / "stop").touch()


async def test_a_step_a_stop_of_the_daemon_cuts_keeps_the_results_of_the_calls_that_ended(
    login_env: dict[str, str],
) -> None:
    with scratch_home() as home, eval_environment(home, {}):
        runtime: Runtime = await open_runtime(eval_config(load_default_config()), login_env)
        try:
            step: ScriptedTurn = ScriptedTurn(text="", calls=(WRITE, SHELL))
            await runtime.router.register(_PROVIDER, ScriptedProvider(_PROVIDER, [step]))
            manager: RunManager = RunManager(runtime)
            try:
                async with runtime.bus.subscribe(None) as subscription:
                    run: RunRecord = await manager.start(
                        GOAL, "task", SCRIPTED_MODEL, None, UI_SOURCE, None, None, "standard", None, "yolo", False, ()
                    )
                    async with asyncio.timeout(_TIME_LIMIT_S):
                        await _call_starts(subscription, run.id, SHELL.tool)
            finally:
                # The daemon's way out cuts the run while the command runs, after the write has ended.
                await manager.shutdown()
                await asyncio.to_thread(_let_the_command_end, runtime.workspace)
            cut: RunRecord = await runtime.store.get_run(run.id)
            messages: list[Message] = await runtime.store.load_messages(cut.thread_id, 0)
            left: tuple[InterruptedCall, ...] = await interrupted_calls(runtime, cut)
        finally:
            await close_runtime(runtime)
    assert (cut.status, cut.result) == ("cancelled", RESULT_SHUTDOWN)
    results: dict[str | None, str] = {
        message.tool_name: message.content for message in messages if message.role == "tool"
    }
    # The write had ended: its result is in the thread, as a run that goes on there reads it.
    assert list(results) == [WRITE.tool]
    assert results[WRITE.tool].startswith("Wrote 8 bytes (1 lines) to ")
    # Only the command was cut, so only it is left for a resumed run to look at.
    assert [call.tool for call in left] == [SHELL.tool]


async def test_a_call_cut_after_another_of_its_step_ended_is_said_to_have_started(
    login_env: dict[str, str],
) -> None:
    """Item 351: the calls of a step that started were read from its newest events, as many as the calls left without a
    result, so a call cut while a later call of its step (two run side by side) had ended was said not to have started,
    and its note said nothing of it ran. The store holds the step as such a stop leaves it."""
    first: ToolCall = ToolCall(id="call_1", name="read_file", arguments={"path": "data.csv"})
    second: ToolCall = ToolCall(id="call_2", name="list_dir", arguments={"path": "."})
    with scratch_home() as home, eval_environment(home, {}):
        runtime: Runtime = await open_runtime(eval_config(load_default_config()), login_env)
        try:
            store = runtime.store
            thread = await store.create_thread(GOAL, UI_SOURCE)
            run: RunRecord = await store.create_run(
                thread.id,
                GOAL,
                "task",
                SCRIPTED_MODEL,
                None,
                UI_SOURCE,
                "medium",
                "standard",
                None,
                "yolo",
                False,
                None,
                None,
            )
            await store.set_run_steps(run.id, 1)
            await store.add_event(run.id, "assistant", {"step": 1})
            await store.append_messages(
                thread.id,
                [
                    user_message(GOAL, ()),
                    assistant_message("", None, (first, second)),
                    tool_message(second, "data.csv", ()),
                ],
            )
            for call in (first, second):
                await store.add_event(run.id, "tool_call", {"call_id": call.id, "tool": call.name})
            await store.add_event(run.id, "tool_result", {"call_id": second.id, "tool": second.name, "ok": True})
            left: tuple[InterruptedCall, ...] = await interrupted_calls(runtime, await store.get_run(run.id))
        finally:
            await close_runtime(runtime)
    assert [(call.tool, call.end) for call in left] == [(first.name, "cut_off")]
