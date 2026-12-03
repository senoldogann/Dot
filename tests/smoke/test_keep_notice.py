"""A line kept in a chat that no model wrote (item 571, ``RunManager.keep_notice``), in the real runtime and store: it
waits while a run of this process works in the chat, as its callers (the watchers' tells, a meeting's notes) expect, and
is kept once that run has ended (item 2522). No model service is used: the scripted model plays the run, held until the
test lets it answer.
"""

import asyncio

import pytest
import pytest_asyncio

from dotagent.agent.manager import RunManager
from dotagent.config import load_default_config
from dotagent.core.errors import RunConflict
from dotagent.evals.runner import SCRIPTED_MODEL, eval_config, eval_environment, scratch_home
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedCall, ScriptedTurn
from dotagent.llm.router import parse_model_ref
from dotagent.llm.types import ChatRequest, DeltaSink, ModelReply
from dotagent.runtime import Runtime, close_runtime, open_runtime
from dotagent.server import UI_SOURCE
from dotagent.store.models import RunRecord
from dotagent.tools.meta import FINISH_TOOL
from dotagent.tools.shell import read_login_env

pytestmark = pytest.mark.asyncio(loop_scope="module")

WAIT_S: float = 30.0
_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider
_FINISH: ScriptedTurn = ScriptedTurn(
    text="", calls=(ScriptedCall(tool=FINISH_TOOL, arguments={"answer": "Done.", "success": True}),)
)


class _Held(ScriptedProvider):
    """The scripted model, answering only once ``answer`` is set; ``asked`` is set at its first request."""

    def __init__(self, name: str, turns: list[ScriptedTurn]) -> None:
        super().__init__(name, turns)
        self.asked: asyncio.Event = asyncio.Event()
        self.answer: asyncio.Event = asyncio.Event()

    async def complete(self, request: ChatRequest, sink: DeltaSink) -> ModelReply:
        self.asked.set()
        await self.answer.wait()
        return await super().complete(request, sink)


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def login_env() -> dict[str, str]:
    return await read_login_env(load_default_config().shell.login_env_timeout_s, ())


async def test_a_line_waits_while_a_run_of_this_process_works_in_the_chat(login_env: dict[str, str]) -> None:
    with scratch_home() as home, eval_environment(home, {}):
        runtime: Runtime = await open_runtime(eval_config(load_default_config()), login_env)
        try:
            model: _Held = _Held(_PROVIDER, [_FINISH])
            await runtime.router.register(_PROVIDER, model)
            manager: RunManager = RunManager(runtime)
            try:
                run: RunRecord = await manager.start(
                    "Look at the logs.", "task", SCRIPTED_MODEL, None, UI_SOURCE, None, None, "standard", None,
                    "yolo", False, (),
                )  # fmt: skip
                async with asyncio.timeout(WAIT_S):
                    await model.asked.wait()
                with pytest.raises(RunConflict):
                    await manager.keep_notice(run.thread_id, "Watcher: a new mail", "A mail came.")
                assert [kept.id for kept in await runtime.store.list_runs(10, run.thread_id)] == [run.id]
                model.answer.set()
                async with asyncio.timeout(WAIT_S):
                    assert (await manager.wait(run.id)).status == "done"
                line: RunRecord = await manager.keep_notice(run.thread_id, "Watcher: a new mail", "A mail came.")
                assert (line.status, line.result) == ("done", "A mail came.")
                assert [kept.id for kept in await runtime.store.list_runs(10, run.thread_id)] == [line.id, run.id]
            finally:
                await manager.shutdown()
        finally:
            await close_runtime(runtime)
