"""Only the run's own questions are its to close or to ask again (item 2683): the hop limit's card (item 1741), which
the daemon leaves under ``ask_user`` as the owner's leave for a chain of agents, can be neither closed with
``close_question`` nor replaced by asking its words again, and the refusal does not hand the run its words."""

import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from dotagent.agent.approvals import ApprovalBroker
from dotagent.agent.question_cards import (
    AGENT_DECIDER,
    FINISH_QUESTION_KEY,
    HOP_CARD_KEY,
    MID_RUN_KEY,
    REPLACED_DECIDER,
    CardEnd,
)
from dotagent.agent.verify import new_facts
from dotagent.core.types import JsonObject
from dotagent.events import EventBus
from dotagent.runtime import Runtime
from dotagent.store.db import Store
from dotagent.store.models import ApprovalRecord
from dotagent.tools.base import ToolResult
from dotagent.tools.context import ToolContext
from dotagent.tools.meta import ASK_USER_TOOL, CLOSE_QUESTION_TOOL, build_meta_tools

HOP_QUESTION: str = (
    "The agents have handed work to each other 4 times in a row without a message of yours (the limit is 4). Let it "
    "go on?"
)
COLOUR: str = "Which colour should the buttons be?"
DAY: str = "Which day suits you?"


def _card(card_id: str, question: str, marks: JsonObject) -> ApprovalRecord:
    return ApprovalRecord(
        id=card_id,
        run_id="run-1",
        created_at=1.0,
        decided_at=None,
        status="left",
        tool=ASK_USER_TOOL,
        summary=question,
        severity="question",
        args={"question": question, "options": [], "multiple": False, **marks},
        decided_by=None,
        note="",
        digest=None,
        kept_until=None,
        permit_until=None,
        used_at=None,
        scope_thread_id=None,
    )


_HOP: ApprovalRecord = _card("apr-hop", HOP_QUESTION, {HOP_CARD_KEY: 5})
_ASKED: ApprovalRecord = _card("apr-asked", COLOUR, {MID_RUN_KEY: True})
_LEFT_AT_THE_END: ApprovalRecord = _card("apr-finish", DAY, {FINISH_QUESTION_KEY: True})


def _runtime(ended: list[tuple[str, CardEnd]]) -> SimpleNamespace:
    async def left_questions(thread_id: str) -> list[ApprovalRecord]:
        return [_HOP, _ASKED, _LEFT_AT_THE_END]

    async def end_card(record: ApprovalRecord, end: CardEnd) -> bool:
        ended.append((record.id, end))
        return True

    async def leave(*args: object) -> SimpleNamespace:
        return SimpleNamespace(status="left")

    async def notify(title: str, message: str) -> None:
        return None

    return SimpleNamespace(
        store=SimpleNamespace(left_questions=left_questions),
        approvals=SimpleNamespace(end_card=end_card, leave=leave, answering=asyncio.Lock()),
        notify=notify,
    )


def _context(runtime: SimpleNamespace, run_id: str = "run-1", thread_id: str = "thread-1") -> ToolContext:
    return ToolContext(
        runtime=cast(Runtime, runtime),
        browser=cast(Any, None),
        run_id=run_id,
        agent_id=None,
        thread_id=thread_id,
        mode="task",
        approvals="ask",
        questions="leave",
        workspace=Path(),
        gate=cast(Any, SimpleNamespace(add_instruction=lambda text: None, add_words=lambda words: None)),
        cancel=asyncio.Event(),
        output_chars=4_000,
        facts=new_facts,
    )


async def _called(tool_name: str, arguments: JsonObject, ended: list[tuple[str, CardEnd]]) -> ToolResult:
    tool = next(tool for tool in build_meta_tools() if tool.spec.name == tool_name)
    context: ToolContext = _context(_runtime(ended))
    prepared = await tool.prepare(arguments, context)
    return await prepared.run(context)


async def test_the_hop_limits_card_cannot_be_closed_and_the_refusal_does_not_name_it() -> None:
    ended: list[tuple[str, CardEnd]] = []
    result: ToolResult = await _called(CLOSE_QUESTION_TOOL, {"question": HOP_QUESTION, "reason": "not needed"}, ended)
    assert ended == []
    assert result.is_error
    assert HOP_QUESTION not in result.text and "handed work" not in result.text
    # The run's own open questions are the ones it is shown.
    assert COLOUR in result.text and DAY in result.text


async def test_asking_the_hop_limits_words_again_does_not_replace_its_card() -> None:
    ended: list[tuple[str, CardEnd]] = []
    await _called(ASK_USER_TOOL, {"question": HOP_QUESTION}, ended)
    assert ended == []


async def test_the_runs_own_questions_are_closed_and_replaced() -> None:
    ended: list[tuple[str, CardEnd]] = []
    closed: ToolResult = await _called(CLOSE_QUESTION_TOOL, {"question": COLOUR, "reason": "found it"}, ended)
    await _called(ASK_USER_TOOL, {"question": DAY}, ended)
    assert not closed.is_error
    assert [(card_id, end.decided_by) for card_id, end in ended] == [
        ("apr-asked", AGENT_DECIDER),
        ("apr-finish", REPLACED_DECIDER),
    ]


@pytest.mark.parametrize("tool_name", [ASK_USER_TOOL, CLOSE_QUESTION_TOOL])
async def test_an_open_finish_question_stored_before_item_2683_can_be_replaced_or_closed(
    tmp_path: Path, tool_name: str
) -> None:
    store: Store = await Store.open(tmp_path / "dot.db", tmp_path / "images")
    try:
        thread_id: str = (await store.create_thread("Old chat", "test")).id
        old_run = await store.create_run(
            thread_id, "goal", "task", "ollama:m", None, "test", "medium", "standard", None, "ask", False, None, None
        )
        # Before item 2683, finish persisted exactly these arguments, with no identity marker.
        legacy = await store.create_left_approval(
            old_run.id, ASK_USER_TOOL, DAY, "question", {"question": DAY, "options": [], "multiple": False}
        )
        run = await store.create_run(
            thread_id,
            "follow up",
            "task",
            "ollama:m",
            None,
            "test",
            "medium",
            "standard",
            None,
            "ask",
            False,
            None,
            None,
        )
        runtime = _runtime([])
        runtime.store = store
        runtime.approvals = ApprovalBroker(store, EventBus(store), 1.0)
        ctx = _context(runtime, run.id, thread_id)
        arguments: JsonObject = {"question": DAY}
        if tool_name == CLOSE_QUESTION_TOOL:
            arguments["reason"] = "found it"
        tool = next(tool for tool in build_meta_tools() if tool.spec.name == tool_name)
        prepared = await tool.prepare(arguments, ctx)
        result = await prepared.run(ctx)

        changed = await store.get_approval(legacy.id)
        assert not result.is_error, result.text
        assert changed.status == "expired"
        open_cards = await store.left_questions(thread_id)
        if tool_name == ASK_USER_TOOL:
            assert changed.decided_by == REPLACED_DECIDER
            assert [(card.run_id, card.summary) for card in open_cards] == [(run.id, DAY)]
        else:
            assert changed.decided_by == AGENT_DECIDER
            assert changed.note == "found it"
            assert open_cards == []
    finally:
        await store.close()
