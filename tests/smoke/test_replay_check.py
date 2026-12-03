"""A run recorded through the real loop is decided again offline (items 2584 and 2585): a scripted model clicks on a
page and finishes twice without a look, the loop sends it back and then ends it not verified, and the replay of its
record, with no runtime, produces the same ending from today's code. ``open_runtime`` raises, under every name a module
holds it by, while the replay and the command run, so a replay that built a runtime would fail.

No network and no model service is used: the click is a stand-in tool that reaches nothing.
"""

import asyncio
import sys

import pytest

from dotagent import runtime as runtime_module
from dotagent.agent.manager import RunManager
from dotagent.cli_commands import ReplayCheckCommand
from dotagent.cli_replay import cmd_replay_check
from dotagent.config import load_default_config
from dotagent.core.paths import db_path
from dotagent.evals.recorded_run import RecordedRun, parse_run, trace_recovered
from dotagent.evals.replay_evidence import EvidenceReplay, replay_evidence
from dotagent.evals.runner import SCRIPTED_MODEL, eval_config, eval_environment, scratch_home
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedCall, ScriptedTurn
from dotagent.llm.router import parse_model_ref
from dotagent.policy.types import ActionInfo
from dotagent.runtime import Runtime, close_runtime, open_runtime
from dotagent.server import UI_SOURCE
from dotagent.store.models import RunRecord
from dotagent.store.recorded import read_recorded
from dotagent.tools.base import ALL_MODES, RegisteredTool, ToolArgs, ToolResult, make_tool, ok
from dotagent.tools.context import ToolContext
from dotagent.tools.shell import read_login_env

pytestmark = pytest.mark.asyncio(loop_scope="module")

_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider
_PAGE: str = "http://127.0.0.1:9/cart"
_CLICK_TOOL: str = "cart_click"
_FINISH: ScriptedTurn = ScriptedTurn(
    text="", calls=(ScriptedCall(tool="finish", arguments={"answer": "Added to the cart.", "success": True}),)
)
_WAIT_S: float = 60.0


class _NoArgs(ToolArgs):
    pass


def _click_tool() -> RegisteredTool:
    """A click on a page that reaches nothing: an act the record keeps open until a later look."""

    def classify(args: _NoArgs, ctx: ToolContext) -> ActionInfo:
        return ActionInfo(
            tool=_CLICK_TOOL, kind="browser_click", risk="low", summary="Click Add to cart", target=_PAGE, flags=()
        )

    async def run(args: _NoArgs, ctx: ToolContext) -> ToolResult:
        return ok("Clicked Add to cart.")

    return make_tool(
        name=_CLICK_TOOL,
        description="Click Add to cart.",
        args_model=_NoArgs,
        modes=ALL_MODES,
        parallel_safe=False,
        timeout_s=10.0,
        classify=classify,
        run=run,
    )


async def _forbidden(*args: object, **kwargs: object) -> Runtime:
    raise AssertionError("a replay opened a runtime")


async def test_a_run_the_loop_ended_not_verified_is_reproduced_offline_with_no_runtime(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    login_env: dict[str, str] = await read_login_env(load_default_config().shell.login_env_timeout_s, ())
    with scratch_home() as home, eval_environment(home, {}):
        runtime: Runtime = await open_runtime(eval_config(load_default_config()), login_env)
        try:
            runtime.registry.tools[_CLICK_TOOL] = _click_tool()
            turns: list[ScriptedTurn] = [
                ScriptedTurn(text="", calls=(ScriptedCall(tool=_CLICK_TOOL, arguments={}),)),
                _FINISH,
                _FINISH,
                _FINISH,
            ]
            await runtime.router.register(_PROVIDER, ScriptedProvider(_PROVIDER, turns))
            manager: RunManager = RunManager(runtime)
            try:
                started: RunRecord = await manager.start(
                    "Add the item to the cart.",
                    "task",
                    SCRIPTED_MODEL,
                    None,
                    UI_SOURCE,
                    None,
                    None,
                    "standard",
                    None,
                    "yolo",
                    False,
                    (),
                )
                async with asyncio.timeout(_WAIT_S):
                    ended: RunRecord = await manager.wait(started.id)
            finally:
                await manager.shutdown()
        finally:
            await close_runtime(runtime)
        assert ended.status == "failed" and "Not verified" in ended.result, ended.result

        # Every module that holds ``open_runtime`` gets one that raises: the replay may reach it by no name.
        for module in list(sys.modules.values()):
            if getattr(module, "open_runtime", None) is runtime_module.open_runtime and module is not runtime_module:
                monkeypatch.setattr(module, "open_runtime", _forbidden)
        monkeypatch.setattr(runtime_module, "open_runtime", _forbidden)
        header, events = await asyncio.to_thread(read_recorded, db_path(), ended.id)
        run: RecordedRun = parse_run(header, events)
        assert header.ending == "unverified"
        assert run.harness == "dot" and trace_recovered(run)
        replay: EvidenceReplay = replay_evidence(run)
        assert (replay.recorded, replay.fewest, replay.most) == ("unverified", "unverified", "unverified")
        assert (replay.reproduced, replay.reminder_agrees) == ("yes", "yes")
        assert [(act.kind, act.tool, act.target) for act in replay.open_acts] == [("page", _CLICK_TOOL, _PAGE)]
        # The same record twice gives the same decision.
        assert replay_evidence(parse_run(header, events)) == replay

        assert await cmd_replay_check(ReplayCheckCommand(name="replay-check", run_id=ended.id, as_json=False)) == 0
        printed: str = capsys.readouterr().out
        assert "Trace: recovered" in printed and "reproduced: yes" in printed, printed
