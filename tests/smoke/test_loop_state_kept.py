"""A run keeps only its newest ``loop_state`` snapshot (item 2272): the only one that is ever read, by a run that goes
on from it. A scripted model plays the run; no model is called and nothing leaves the Mac."""

import pytest

from dotagent.agent.loop_state import LOOP_STATE_EVENT, LoopState, load_loop_state
from dotagent.agent.manager import RunManager
from dotagent.config import load_default_config
from dotagent.evals.runner import SCRIPTED_MODEL, eval_config, eval_environment, scratch_home
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedCall, ScriptedTurn
from dotagent.llm.router import parse_model_ref
from dotagent.runtime import Runtime, close_runtime, open_runtime
from dotagent.store.models import EventRecord, RunRecord
from dotagent.tools.shell import read_login_env

_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider


def _call(tool: str, **arguments: object) -> ScriptedTurn:
    return ScriptedTurn(text="", calls=(ScriptedCall(tool=tool, arguments=dict(arguments)),))


@pytest.mark.asyncio
async def test_a_run_of_several_steps_keeps_one_snapshot_the_newest_which_a_resumed_run_reads() -> None:
    turns: list[ScriptedTurn] = [
        _call("memory_search", query="the notes"),
        _call("memory_search", query="the plan"),
        _call("memory_search", query="the files"),
        _call("finish", answer="Done.", success=True),
    ]
    with scratch_home() as home, eval_environment(home, {}):
        runtime: Runtime = await open_runtime(eval_config(load_default_config()), await read_login_env(10.0, ()))
        manager: RunManager = RunManager(runtime)
        try:
            await runtime.router.register(_PROVIDER, ScriptedProvider(_PROVIDER, turns))
            run: RunRecord = await manager.start(
                "Look the three things up.", "task", SCRIPTED_MODEL, None, "ui", None, None, "standard", None,
                "yolo", False, (),
            )  # fmt: skip
            assert (await manager.wait(run.id)).status == "done"
            steps: list[EventRecord] = await runtime.store.events_of_kind(run.id, "tool_call", 50)
            assert len(steps) == 4
            # Written at the end of every step, and each write took the one before it out of the store.
            kept: list[EventRecord] = await runtime.store.events_of_kind(run.id, LOOP_STATE_EVENT, 50)
            assert len(kept) == 1
            state: LoopState | None = await load_loop_state(runtime.store, run.id)
            assert state is not None
            # The newest: its ledger holds the three look-ups the run made before it finished.
            assert sum(1 for action in state.ledger.actions if action.tool == "memory_search") == 3
        finally:
            await manager.shutdown()
            await close_runtime(runtime)
