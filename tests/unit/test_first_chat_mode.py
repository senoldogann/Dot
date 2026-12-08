"""The mode a chat keeps from its first run (item 2881): a message sent on Auto leaves the chat on Auto, whatever its
words settled; a mode the owner named, or a run that says nothing of what it asked, keeps the run's own."""

import pytest

from dotagent.agent.chat_choices import first_chat_mode
from dotagent.agent.mode_words import resolve_mode_with_reason
from dotagent.store.models import ChatMode, RunMode


@pytest.mark.parametrize(
    ("words", "settled"),
    [
        ("Fix the failing tests.", "task"),
        ("What is two plus two?", "task"),
        ("Don't change anything, just find the bug.", "research"),
        ("Salt okunur kal, özetle.", "research"),
    ],
)
def test_a_chat_started_on_auto_stays_on_auto_whatever_its_words_settled(words: str, settled: RunMode) -> None:
    mode, audit = resolve_mode_with_reason("auto", words)
    assert mode == settled
    assert first_chat_mode(mode, audit) == "auto"


@pytest.mark.parametrize("named", ["task", "chat", "research"])
def test_a_mode_the_owner_named_is_the_chats(named: ChatMode) -> None:
    mode, audit = resolve_mode_with_reason(named, "Just research the market.")
    assert first_chat_mode(mode, audit) == named


def test_a_run_that_says_nothing_of_what_it_asked_keeps_its_own_mode() -> None:
    assert first_chat_mode("research", None) == "research"
    assert first_chat_mode("task", None) == "task"
