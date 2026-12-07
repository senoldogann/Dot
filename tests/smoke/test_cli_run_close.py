"""A run's end and what follows it in a process that closes (item 2747): a shutdown waits for what a run does past its
end before the store closes.

No model service is used: the scripted model plays the run.
"""

import asyncio
from collections.abc import Sequence

import pytest
import pytest_asyncio

from dotagent.agent.manager import RunManager
from dotagent.config import load_default_config
from dotagent.evals.runner import SCRIPTED_MODEL, eval_config, eval_environment, scratch_home
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedCall, ScriptedTurn
from dotagent.llm.router import parse_model_ref
from dotagent.runtime import Runtime, close_runtime, open_runtime
from dotagent.store.models import RunRecord
from dotagent.tools.meta import FINISH_TOOL
from dotagent.tools.shell import read_login_env

_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider
_TIME_LIMIT_S: float = 60.0


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def login_env() -> dict[str, str]:
    return await read_login_env(load_default_config().shell.login_env_timeout_s, ())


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
