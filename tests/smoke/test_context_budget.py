"""What a run's first step carries in a fresh home (item 735): the system prompt and the tools' schemas, recorded as a
``context_parts`` event and held under a budget, so that it no longer grows unseen (a fresh scheduled run of the
owner's went from 49,000 to 61,000 tokens before its first step in two weeks). A change that needs more raises the
budget here, saying why; one that saves some lowers it. No model service is used."""

import asyncio
import json

import pytest

from dotagent.agent.context_parts import CONTEXT_PARTS_EVENT, ContextParts
from dotagent.agent.manager import RunManager
from dotagent.config import AppConfig, load_default_config
from dotagent.evals.runner import SCRIPTED_MODEL, eval_config, eval_environment, scratch_home
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedCall, ScriptedTurn
from dotagent.llm.router import parse_model_ref
from dotagent.runtime import Runtime, close_runtime, open_runtime
from dotagent.store.models import EventRecord, RunRecord
from dotagent.tools.meta import FINISH_TOOL
from dotagent.tools.shell import read_login_env

pytestmark = pytest.mark.asyncio

_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider
_FINISH: ScriptedTurn = ScriptedTurn(
    text="", calls=(ScriptedCall(tool=FINISH_TOOL, arguments={"answer": "Done.", "success": True}),)
)
# Fresh home, full task prompt and every offered tool, using Dot's estimate of 3.2 characters per token.
# Item 2825 measured 37,036 total, 9,823 system, and 26,849 for 93 tool schemas after the feature removals.
# Leave some room for host-specific paths and user names; raise with a measurement and lower when words are removed.
# The system budget stays where it was: item 2775's memory lines brought it to 9,907 on a long worktree path.
BUDGET_TOKENS: int = 37_200
SYSTEM_BUDGET_TOKENS: int = 9_910
TOOLS_BUDGET_TOKENS: int = 27_000


async def _first_parts(config: AppConfig) -> ContextParts:
    with scratch_home() as home, eval_environment(home, {}):
        runtime: Runtime = await open_runtime(config, await read_login_env(10.0, ()))
        manager: RunManager = RunManager(runtime)
        try:
            await runtime.router.register(_PROVIDER, ScriptedProvider(_PROVIDER, [_FINISH]))
            run: RunRecord = await manager.start(
                "Write a short note about the weather in notes.txt.",
                "task",
                SCRIPTED_MODEL,
                None,
                "ui",
                None,
                None,
                "standard",
                None,
                "yolo",
                False,
                (),
            )
            async with asyncio.timeout(30.0):
                await manager.wait(run.id)
            told: list[EventRecord] = await runtime.store.events_of_kind(run.id, CONTEXT_PARTS_EVENT, 5)
        finally:
            await manager.shutdown()
            await close_runtime(runtime)
    assert len(told) == 1, "the first step's parts are recorded once a run"
    return ContextParts.model_validate_json(json.dumps(told[0].data))


async def test_a_fresh_homes_first_step_stays_within_its_budget() -> None:
    # The budget is that of every tool offered and the full prompt: the surface is `full` here (item 1280 made groups
    # the default, whose first step carries the core tools and the lines of the groups, and is smaller in all).
    config: AppConfig = eval_config(load_default_config())
    config = config.model_copy(update={"agent": config.agent.model_copy(update={"tool_surface": "full"})})
    parts: ContextParts = await _first_parts(config)
    system: int = round(sum(parts.system.values()) / 3.2)
    tools: int = round(sum(parts.tools.values()) / 3.2)
    said: str = (
        f"in all {parts.tokens}, system {system} ({parts.system}), tools {tools} in {parts.tools_offered} "
        f"({parts.tools}); raise the budget in this file saying why, or take back what grew"
    )
    assert parts.tokens <= BUDGET_TOKENS, said
    assert system <= SYSTEM_BUDGET_TOKENS, said
    assert tools <= TOOLS_BUDGET_TOKENS, said
    # The sections are the prompt's own headings, and the safety rules are among them.
    assert "Trust and safety" in parts.system and "core" in parts.tools
