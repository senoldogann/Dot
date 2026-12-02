"""A ``dotx run`` of the scripted model, for the smoke test of how it ends when it is told to: the run goes through
:func:`dotagent.cli_run.follow_run`, as the command's runs do.

Usage: ``python dot_cli_run.py <goal> <turn>``, with ``DOT_HOME`` set to a throw-away home and ``<turn>`` a
``ScriptedTurn`` as JSON. On the eval configuration, it starts a yolo run of ``dotx run`` whose model plays that one
turn, prints ``run <id>``, then ``call <tool>`` as each call starts, and ``ended <status>`` once the run is over.
"""

import asyncio
import contextlib
import os
import sys

from dotagent.agent.manager import RunManager
from dotagent.cli_run import close_here, follow_run
from dotagent.cli_ui import RuntimeDesk, TerminalUi, UiOptions
from dotagent.config import load_default_config
from dotagent.evals.runner import SCRIPTED_MODEL, eval_config
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedTurn
from dotagent.events import Subscription
from dotagent.llm.router import parse_model_ref
from dotagent.runtime import Runtime, open_runtime
from dotagent.store.models import EventRecord, RunRecord

_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider
_OPTIONS: UiOptions = UiOptions(interactive=False, stream_text=False, show_thinking=False, verbose=False)


def _say(line: str) -> None:
    sys.stdout.write(f"{line}\n")
    sys.stdout.flush()


async def _say_calls(subscription: Subscription) -> None:
    while True:
        event: EventRecord = await subscription.queue.get()
        if event.kind == "tool_call":
            _say(f"call {event.data['tool']}")


async def main(goal: str, turn: ScriptedTurn) -> None:
    runtime: Runtime = await open_runtime(eval_config(load_default_config()), dict(os.environ))
    await runtime.router.register(_PROVIDER, ScriptedProvider(_PROVIDER, [turn]))
    manager: RunManager = RunManager(runtime)
    # As ``dotx run`` does (:func:`dotagent.cli_run.run_here`): the daemon moves the chat's queue, and the runtime is
    # closed once the run that ended is over, a second Ctrl-C too.
    manager.leave_queues()
    try:

        async def launch() -> RunRecord:
            run: RunRecord = await manager.start(
                goal, "task", SCRIPTED_MODEL, None, "cli", None, None, "standard", None, "yolo", False, ()
            )
            _say(f"run {run.id}")
            return run

        async with runtime.bus.subscribe(None) as subscription:
            saying: asyncio.Task[None] = asyncio.create_task(_say_calls(subscription))
            try:
                finished: RunRecord = await follow_run(
                    runtime, manager, TerminalUi(RuntimeDesk(runtime), runtime.config.server, _OPTIONS), launch
                )
            finally:
                saying.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await saying
        _say(f"ended {finished.status}")
    finally:
        await close_here(manager, runtime)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], ScriptedTurn.model_validate_json(sys.argv[2])))
