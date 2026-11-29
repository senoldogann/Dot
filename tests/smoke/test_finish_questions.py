"""A run that cannot go on without the owner's decisions ends with them as questions on one card (item 2130), not as a
list in its answer. Its finish names each decision (`questions`); they are left on the chat as `ask_user` leaves a
question, the run ends "Waiting for you" (`owner_wait`) with goal mode off as with it on, and the owner's answers carry
the work on in the chat. In yolo too: a question left is a card, nothing waits on it, as `ask_user` is there. Run on a
scripted model; no model is called."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

from dotagent.agent.manager import RunManager
from dotagent.config import load_config
from dotagent.core.paths import ensure_layout
from dotagent.evals.runner import SCRIPTED_MODEL
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedCall, ScriptedTurn
from dotagent.llm.router import parse_model_ref
from dotagent.runtime import Runtime, build_runtime, close_runtime
from dotagent.store.endings import classify_ending
from dotagent.store.models import ApprovalRecord, EventRecord, RunRecord
from dotagent.tools.meta import FINISH_TOOL

pytestmark = pytest.mark.asyncio

_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider
_QUESTIONS: list[dict[str, object]] = [
    {
        "question": "Which domain should the site go live on?",
        "options": [{"label": "dot.example", "recommended": True}, {"label": "example.dev"}],
    },
    {"question": "Which pages go in the menu?", "options": ["Home", "Pricing", "Blog"], "multiple": True},
]
_ASKING: tuple[ScriptedTurn, ...] = (
    ScriptedTurn(
        text="",
        calls=(
            ScriptedCall(
                tool=FINISH_TOOL,
                arguments={
                    "answer": "The site is built and waits on two choices.",
                    "success": False,
                    "questions": _QUESTIONS,
                },
            ),
        ),
    ),
)


@pytest.fixture
def own_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home: Path = tmp_path / "home"
    monkeypatch.setenv("DOT_HOME", str(home))
    monkeypatch.setenv("DOT_CHROME_DIR", str(tmp_path / "chrome"))
    ensure_layout()
    return home


@asynccontextmanager
async def _manager(home: Path, turns: tuple[ScriptedTurn, ...]) -> AsyncIterator[tuple[RunManager, Runtime]]:
    (home / "config.toml").write_text(
        f'[browser]\nheadless = true\n\n[models]\nmain = "{SCRIPTED_MODEL}"\n\n[agent]\ngoal_mode = false',
        encoding="utf-8",
    )
    runtime: Runtime = await build_runtime(load_config(home / "config.toml"))
    await runtime.router.register(_PROVIDER, ScriptedProvider(_PROVIDER, list(turns)))
    manager: RunManager = RunManager(runtime)
    try:
        yield manager, runtime
    finally:
        await manager.shutdown()
        await close_runtime(runtime)


async def _start(manager: RunManager, approvals: str) -> RunRecord:
    return await manager.start(
        "Put the site live", "task", SCRIPTED_MODEL, None, "ui", None, None, "standard", None, approvals, False, ()
    )


@pytest.mark.parametrize("approvals", ["ask", "yolo"])
async def test_a_run_waiting_on_decisions_leaves_them_as_questions_and_ends_waiting(
    own_home: Path, approvals: str
) -> None:
    async with _manager(own_home, _ASKING) as (manager, runtime):
        run: RunRecord = await _start(manager, approvals)
        ended: RunRecord = await manager.wait(run.id)
        assert ended.status == "done", ended.result
        assert classify_ending(ended.status, ended.result, ended.end_reason) == "owner_wait"
        assert ended.result.startswith("The site is built and waits on two choices.")
        left: list[ApprovalRecord] = await runtime.store.list_left_questions(run.id)
        assert [record.summary for record in left] == [str(question["question"]) for question in _QUESTIONS]
        assert left[1].args["multiple"] is True
        options: object = left[0].args["options"]
        assert isinstance(options, list)
        assert [option["label"] for option in options if isinstance(option, dict)] == ["dot.example", "example.dev"]
        events: list[EventRecord] = await runtime.store.list_events(run.id, 0, 1000)
        finished: EventRecord = next(event for event in events if event.kind == "run_finished")
        assert finished.data["waiting"] is True
        assert finished.data["needs"] == ""


async def test_a_question_that_asks_for_a_secret_refuses_the_finish(own_home: Path) -> None:
    """A code or a password asked on a question would stay in the chat for good: the finish is refused, as ask_user
    refuses such a question, and the run goes on to end otherwise."""
    secret: ScriptedTurn = ScriptedTurn(
        text="",
        calls=(
            ScriptedCall(
                tool=FINISH_TOOL,
                arguments={
                    "answer": "I need to sign in.",
                    "success": False,
                    "questions": [{"question": "What is your password for the shop?"}],
                },
            ),
        ),
    )
    plain: ScriptedTurn = ScriptedTurn(
        text="",
        calls=(ScriptedCall(tool=FINISH_TOOL, arguments={"answer": "Signed out; nothing done.", "success": False}),),
    )
    async with _manager(own_home, (secret, plain)) as (manager, runtime):
        run: RunRecord = await _start(manager, "ask")
        ended: RunRecord = await manager.wait(run.id)
        assert ended.result.startswith("Signed out; nothing done.")
        assert await runtime.store.list_left_questions(run.id) == []
