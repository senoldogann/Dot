"""The states of a question card and the moves out of open (item 2683, agent/question_cards.py)."""

import pytest

from dotagent.agent.question_cards import (
    AGENT_DECIDER,
    ANSWER_NOTE_MAX_CHARS,
    CHAT_DECIDER,
    CLOSE_REASON_MAX_CHARS,
    REPLACED_DECIDER,
    CardState,
    answered_in_chat,
    card_state,
    closed_by_agent,
    replaced,
    same_question,
)
from dotagent.server.routes_queue import _answered_task
from dotagent.store.models import ApprovalStatus


@pytest.mark.parametrize(
    ("status", "decided_by", "state"),
    [
        ("pending", None, "open"),
        ("left", None, "open"),
        ("approved", "ui", "answered"),
        ("approved", CHAT_DECIDER, "answered"),
        ("denied", "ui", "skipped"),
        ("expired", REPLACED_DECIDER, "replaced"),
        ("expired", AGENT_DECIDER, "closed"),
        ("expired", "system", "expired"),
        ("expired", "timeout", "expired"),
    ],
)
def test_a_cards_state_is_read_from_its_status_and_who_decided(
    status: ApprovalStatus, decided_by: str | None, state: CardState
) -> None:
    assert card_state(status, decided_by) == state


def test_each_end_reads_back_as_the_state_it_makes() -> None:
    assert card_state(answered_in_chat("Blue").status, answered_in_chat("Blue").decided_by) == "answered"
    assert card_state(replaced().status, replaced().decided_by) == "replaced"
    closed = closed_by_agent("found it in the README")
    assert card_state(closed.status, closed.decided_by) == "closed"


def test_the_card_keeps_the_message_that_answered_it_and_the_reason_it_was_closed() -> None:
    assert answered_in_chat("  blue, and make it bold \n").note == "blue, and make it bold"
    assert closed_by_agent(" found it in the README ").note == "found it in the README"
    assert replaced().note == ""


def test_a_long_message_or_reason_is_cut_with_an_ellipsis() -> None:
    note: str = answered_in_chat("a" * (ANSWER_NOTE_MAX_CHARS + 50)).note
    assert len(note) == ANSWER_NOTE_MAX_CHARS and note.endswith("…")
    reason: str = closed_by_agent("b" * (CLOSE_REASON_MAX_CHARS + 1)).note
    assert len(reason) == CLOSE_REASON_MAX_CHARS and reason.endswith("…")


def test_the_same_question_asked_again_matches_whatever_its_case_spaces_and_end_mark() -> None:
    assert same_question("Which colour should the buttons be?", "which colour  should the buttons be")
    assert same_question("Which colour?", "Which colour?\n")
    assert not same_question("Which colour should the buttons be?", "Which colour should the links be?")


@pytest.mark.parametrize(
    ("target", "answered"),
    [
        ("que_mxa_1a2b3c", "thr_chat"),
        ("steered:run_mxa_1a2b3c", "thr_chat"),
        ("run_mxa_1a2b3c", None),
        ('routed:{"kind":"queued","thread_id":"thr_lane","run_id":null,"message_id":"que_1"}', "thr_lane"),
        ('routed:{"kind":"steered","thread_id":"thr_lane","run_id":"run_1","message_id":null}', "thr_lane"),
        ('routed:{"kind":"continued","thread_id":"thr_lane","run_id":"run_1","message_id":null}', "thr_lane"),
        ('routed:{"kind":"new","thread_id":"thr_new","run_id":"run_1","message_id":null}', None),
        ('routed:{"kind":"stopped","thread_id":"thr_chat","run_id":"run_1","message_id":null}', None),
    ],
)
def test_a_message_answers_the_cards_of_the_task_it_went_to(target: str, answered: str | None) -> None:
    """Queued or steered where it was sent, or routed to a task, it answers that task's cards; a request that started
    in a chat of its own, a new task or a stop answers none (item 2683)."""
    assert _answered_task(target, "thr_chat") == answered
