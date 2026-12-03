"""Owed outcomes (item 2581): who may owe one, what holds a page, which ends become partly done, what a run that goes
on takes over. Pure functions over records; the end to end runs are in ``tests/smoke/test_owed_plan_page.py``."""

import pytest

from dotagent.agent.owed import (
    OutcomeAssessment,
    Owed,
    OwedSuperseded,
    active_owed,
    assess,
    carried_over,
    owed_by_words,
    owed_ending,
    page_receipts,
)
from dotagent.store.endings import GOAL_CHECK_MARK, HANDED_BACK_NOTE, OWNER_WAIT_NOTE, PARTIAL
from dotagent.store.models import EventRecord, RunMode, RunRecord, RunStatus

_GOAL: str = "Bir plan yap bakalım kısa"


def _run(source: str, parent: str | None, mode: RunMode, goal: str) -> RunRecord:
    return RunRecord(
        id="run_a",
        thread_id="thread_a",
        goal=goal,
        mode=mode,
        model="anthropic:claude-opus-5-5",
        status="running",
        created_at=1.0,
        finished_at=None,
        result="",
        steps=0,
        input_tokens=0,
        output_tokens=0,
        parent_run_id=parent,
        source=source,
        effort=None,
        speed="standard",
        once=None,
        approvals="yolo",
        goal_mode=False,
        agent_id=None,
        rewindable=False,
    )


def _owed(owed_id: str) -> Owed:
    return Owed(version=1, id=owed_id, kind="page", by="owner_words", rule=1, set_by="run_a")


def _page_event(event_id: int, page_id: str) -> EventRecord:
    return EventRecord(id=event_id, run_id="run_a", ts=1.0, kind="page_shown", data={"page_id": page_id, "title": "P"})


def test_only_the_owners_own_task_or_research_run_owes_a_page() -> None:
    assert [owed.kind for owed in owed_by_words(_run("ui", None, "task", _GOAL))] == ["page"]
    assert owed_by_words(_run("cli", None, "research", _GOAL)) != ()
    # A schedule, a helper, a chat turn and a request for text owe nothing.
    assert owed_by_words(_run("schedule", None, "task", _GOAL)) == ()
    assert owed_by_words(_run("ui", "run_parent", "task", _GOAL)) == ()
    assert owed_by_words(_run("ui", None, "chat", _GOAL)) == ()
    assert owed_by_words(_run("ui", None, "task", "Bir plan yap, metin olarak yaz")) == ()


def test_a_page_is_held_only_by_a_page_shown_event_whose_page_is_a_row_of_the_same_run() -> None:
    events: tuple[EventRecord, ...] = (_page_event(5, "page_mine"), _page_event(6, "page_other_run"))
    receipts: tuple[int, ...] = page_receipts(events, frozenset({"page_mine"}))
    assert receipts == (5,)
    assessment: OutcomeAssessment = assess((_owed("owed_1"),), receipts)
    assert [(check.state, check.evidence) for check in assessment.checks] == [("held", (5,))]
    assert [check.state for check in assess((_owed("owed_1"),), ()).checks] == ["missing"]


@pytest.mark.parametrize(
    ("status", "result", "expected"),
    [
        ("done", "1. Pack.\n2. Move.", PARTIAL),
        # A wait for the owner and a part handed back stay as they are, and so does every end that is not done.
        ("done", f"Plan.{GOAL_CHECK_MARK}{OWNER_WAIT_NOTE}the owner picks the date.", None),
        ("done", f"Plan.{GOAL_CHECK_MARK}{HANDED_BACK_NOTE}", None),
        ("failed", "It could not be done.", None),
        # An empty answer is no part delivered.
        ("done", "  ", None),
    ],
)
def test_only_a_finished_done_end_with_an_undelivered_outcome_becomes_partly_done(
    status: RunStatus, result: str, expected: str | None
) -> None:
    missing: OutcomeAssessment = assess((_owed("owed_1"),), ())
    assert owed_ending(status, result, "", 0, missing) == expected
    assert owed_ending(status, result, "", 0, assess((_owed("owed_1"),), (5,))) is None
    # A finish that waits on the owner (what it needs, a question it named) is not held to the outcome at its end, as
    # it is not sent back for it.
    assert owed_ending(status, result, "The date you prefer.", 0, missing) is None
    assert owed_ending(status, result, "", 1, missing) is None


def test_a_run_that_goes_on_takes_over_what_was_not_delivered_and_the_owner_can_withdraw_it() -> None:
    owed: tuple[Owed, ...] = (_owed("owed_1"), _owed("owed_2"))
    ended: OutcomeAssessment = OutcomeAssessment(
        version=1,
        checks=(
            assess((owed[0],), (5,)).checks[0],
            assess((owed[1],), ()).checks[0],
        ),
    )
    assert carried_over(owed, ended) == (owed[1],)
    # A run cut off kept no assessment: all of it goes on.
    assert carried_over(owed, None) == owed
    gone: OwedSuperseded = OwedSuperseded(version=1, id="owed_2", by_run="run_b")
    assert active_owed((*owed, owed[0]), (gone,)) == (owed[0],)
