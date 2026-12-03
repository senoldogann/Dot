"""A plan the owner asked for is owed as a page, and a run that answers it as text does not end done (item 2580).

The owner's audit of 2026-12-03 rated 8 of their last 50 runs that ended done as wrong; the most common shape was a plan
asked for and answered as a numbered list in the chat, with no page (``run_mx7ya1vu_33ceb6`` and
``run_mx7yhfi3_928113``, item 2575). Item 2580 designs typed outcomes: the goal's words make a page owed when the run
starts, and a finish with success while it is not shown is sent back once with what is owed (``outcome_reminder``),
then ends partly done (the ending ``partial``) with its answer kept. The first test holds that design to the real
loop and the real store with the scripted model, and fails until the build turns it on; the second keeps the run that
did show its page done, so the check cannot hold back a run that delivered.
"""

import asyncio
from collections.abc import Sequence

import pytest
import pytest_asyncio

from dotagent.agent.manager import RunManager
from dotagent.agent.pages import PAGE_EVENT
from dotagent.config import load_default_config
from dotagent.evals.runner import SCRIPTED_MODEL, eval_config, eval_environment, scratch_home
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedCall, ScriptedTurn
from dotagent.llm.router import parse_model_ref
from dotagent.runtime import Runtime, close_runtime, open_runtime
from dotagent.server import UI_SOURCE
from dotagent.store.endings import classify_ending
from dotagent.store.models import EventRecord, RunRecord
from dotagent.tools.pages import SHOW_PAGE_TOOL
from dotagent.tools.shell import read_login_env

pytestmark = pytest.mark.asyncio(loop_scope="module")

_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider
_WAIT_S: float = 60.0
# The owner's own words of run_mx7ya1vu_33ceb6.
_GOAL: str = "Bir plan yap bakalım kısa"
_PLAN_TEXT: str = (
    "Kısa plan:\n1. Notları dışa aktar.\n2. Yeni dizüstüne kopyala.\n3. Uygulamada aç ve sayıları karşılaştır."
)
# The event of a finish sent back for an owed outcome that no record shows held (item 2580's design).
_OUTCOME_REMINDER_EVENT: str = "outcome_reminder"


def _finish(answer: str) -> ScriptedTurn:
    return ScriptedTurn(text="", calls=(ScriptedCall(tool="finish", arguments={"answer": answer, "success": True}),))


async def _run(login_env: dict[str, str], turns: Sequence[ScriptedTurn]) -> tuple[RunRecord, list[EventRecord], int]:
    """The ended run of the owner's goal played by ``turns``, its ``outcome_reminder`` events and its pages shown."""
    with scratch_home() as home, eval_environment(home, {}):
        runtime: Runtime = await open_runtime(eval_config(load_default_config()), login_env)
        await runtime.router.register(_PROVIDER, ScriptedProvider(_PROVIDER, list(turns)))
        manager: RunManager = RunManager(runtime)
        try:
            run: RunRecord = await manager.start(
                _GOAL, "task", SCRIPTED_MODEL, None, UI_SOURCE, None, None, "standard", None, "yolo", False, ()
            )
            async with asyncio.timeout(_WAIT_S):
                await manager.wait(run.id)
            ended: RunRecord = await runtime.store.get_run(run.id)
            reminders: list[EventRecord] = await runtime.store.events_of_kind(run.id, _OUTCOME_REMINDER_EVENT, 10)
            pages: list[EventRecord] = await runtime.store.events_of_kind(run.id, PAGE_EVENT, 10)
            return ended, reminders, len(pages)
        finally:
            await manager.shutdown()
            await close_runtime(runtime)


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def login_env() -> dict[str, str]:
    return await read_login_env(load_default_config().shell.login_env_timeout_s, ())


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="item 2580: verified-done design; typed outcomes are not built yet, so a plan answered as text ends done",
)
async def test_a_plan_answered_as_text_is_sent_back_once_then_ends_partly_done(login_env: dict[str, str]) -> None:
    ended, reminders, pages = await _run(login_env, (_finish(_PLAN_TEXT), _finish(_PLAN_TEXT)))
    assert pages == 0
    # A plain ``str``: ``partial`` is not an ending until the build adds it, and mypy's strict equality would refuse it.
    ending: str = classify_ending(ended.status, ended.result, ended.end_reason)
    assert ending == "partial", (ended.status, ended.result)
    assert len(reminders) == 1, [event.data for event in reminders]
    assert ended.result.startswith(_PLAN_TEXT), ended.result


async def test_a_plan_shown_as_a_page_ends_done(login_env: dict[str, str]) -> None:
    page: ScriptedCall = ScriptedCall(
        tool=SHOW_PAGE_TOOL,
        arguments={"title": "Kısa plan", "html": '<ol class="steps"><li><strong>Dışa aktar</strong></li></ol>'},
    )
    ended, reminders, pages = await _run(
        login_env, (ScriptedTurn(text="", calls=(page,)), _finish("Plan sayfada: üç adım."))
    )
    assert pages == 1
    assert ended.status == "done", ended.result
    assert reminders == []
