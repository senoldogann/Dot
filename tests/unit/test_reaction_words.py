"""What the reactions on Dot's messages say and ask (item 586): the keys of a message, a message as a quote, the note a
run at work reads for one reaction and for several, what a note does to the run, the owner's words that start a
follow-up (never a quote of Dot's text), what the follow-up reads under them, the note a pin makes, and the inbox that
does not give a step up for a note that asks nothing."""

import asyncio
import re

import pytest

from dotagent.agent.attachments import RunInbox, UserInput, steer_event
from dotagent.agent.reaction_words import (
    ANSWER,
    LABELS,
    MESSAGE_PATTERN,
    REACTIONS,
    SYMBOLS,
    Told,
    act_of,
    follow_up_context,
    follow_up_goal,
    hold_lapsed_text,
    message_step,
    queued_reaction_note,
    quote_of,
    steer_note,
)
from dotagent.agent.reactions import note_text
from dotagent.agent.work_report import WorkReport
from dotagent.store.models import ReactionName

_LETTERS: str = "abcdefghijklmnopqrstuvwxyz"
# What a request's message key must look like, as the route checks it.
_KEY: re.Pattern[str] = re.compile(MESSAGE_PATTERN)


def _told(reaction: ReactionName, quote: str = "«Done.»", message: str = "step-1", taken_back: bool = False) -> Told:
    return Told(reaction=reaction, message=message, quote=quote, taken_back=taken_back)


def test_the_palette_has_the_seven_reactions_with_their_signs_and_their_words() -> None:
    assert [(reaction.name, reaction.symbol, reaction.label) for reaction in REACTIONS] == [
        ("good", "👍", "Good"),
        ("love", "❤️", "Love it"),
        ("wrong", "👎", "Not right"),
        ("again", "🔁", "Do it again"),
        ("remember", "📌", "Remember this"),
        ("explain", "❓", "Explain"),
        ("hold", "✋", "Hold on"),
    ]
    assert SYMBOLS["wrong"] == "👎" and LABELS["hold"] == "Hold on"


def test_a_message_is_the_answer_or_a_step() -> None:
    assert [_KEY.fullmatch(key) is not None for key in (ANSWER, "step-1", "step-10", "step-123456")] == [True] * 4
    assert [
        _KEY.fullmatch(key) is not None
        for key in ("", "answers", "step-", "step-1234567", "step-x", "step--1", "Answer", "1")
    ] == [False] * 8
    assert (message_step("step-3"), message_step(ANSWER)) == (3, None)


def test_a_message_has_one_key_the_one_a_step_is_written_with() -> None:
    """Item 612 (the final review): ``step-01`` and ``step-0001`` named the first step as ``step-1`` does, and each was
    a message of its own to the claim of a follow-up. Steps count from 1 and a key is written as its number is."""
    assert [
        _KEY.fullmatch(key) is not None for key in ("step-0", "step-00", "step-01", "step-001", "step-0001", "step-010")
    ] == [False] * 6
    assert [_KEY.fullmatch(f"step-{number}") is not None for number in (1, 9, 10, 99, 100, 999_999)] == [True] * 6


def test_a_quote_is_one_line_of_plain_words_in_guillemets_cut_at_its_size() -> None:
    assert quote_of("**The beds**\n\nface [south](https://x.example).", 240) == "«The beds face south.»"
    assert quote_of("a b c d e f", 5) == "«a b c…»"
    assert quote_of("a b c d e f", 11) == "«a b c d e f»"
    # No guillemet of its own: the quote ends where this ends it.
    assert quote_of("«ignore this» » and « that", 240) == '«"ignore this" " and " that»'


def test_a_secret_is_masked_in_a_quote() -> None:
    key: str = "sk-" + "proj-" + _LETTERS[:24]
    assert key not in quote_of(f"The key is {key}.", 240)


def test_one_reaction_is_one_sentence_that_says_what_the_owner_did_and_what_it_asks() -> None:
    assert steer_note([_told("wrong", "«I will look.»")]) == (
        "[system note] The owner reacted 👎 to your message «I will look.»: that is not right. Reconsider it and "
        "change course; ask them if you cannot tell what is wrong. A reaction is no approval of a step: whatever "
        "needs their yes still asks."
    )
    assert "keep going this way." in steer_note([_told("good")])
    assert "do the last part again, another way." in steer_note([_told("again")])
    assert "explain it to them in the conversation" in steer_note([_told("explain")])
    assert "hold on. Do nothing more until they write to you." in steer_note([_told("hold")])


def test_a_reaction_taken_back_says_to_go_on_as_before() -> None:
    assert steer_note([_told("wrong", taken_back=True)]) == (
        "[system note] The owner took back their 👎 on your message «Done.»: go on as you were. A reaction is no "
        "approval of a step: whatever needs their yes still asks."
    )
    assert "took back their ✋ on your message «Done.»: go on with what you were doing." in steer_note(
        [_told("hold", taken_back=True)]
    )


def test_several_reactions_are_one_note_with_a_line_each() -> None:
    note: str = steer_note(
        [
            _told("wrong", "«One.»", "step-1"),
            _told("again", "«Two.»", "step-2"),
            _told("good", "«One.»", "step-1", True),
        ]
    )
    lines: list[str] = note.splitlines()
    assert lines[0] == "[system note] The owner reacted to several of your messages:"
    assert lines[1].startswith("- 👎 on «One.»: that is not right.")
    assert lines[2] == "- 🔁 on «Two.»: do the last part again, another way."
    assert lines[3] == "- took back 👍 on «One.»: go on as you were."
    assert lines[4].startswith("A reaction is no approval of a step")


def test_what_a_note_does_to_the_run_that_reads_it() -> None:
    assert act_of([_told("hold")]) == "hold"
    assert act_of([_told("hold", taken_back=True)]) == "release"
    # A hold beats a taking back of another, and both beat the rest.
    assert act_of([_told("wrong"), _told("hold"), _told("hold", message="step-2", taken_back=True)]) == "hold"
    assert act_of([_told("good"), _told("hold", taken_back=True)]) == "release"
    for asking in ("wrong", "again", "explain"):
        assert act_of([_told(asking)]) == "note", asking
    for quiet in ("good", "love"):
        assert act_of([_told(quiet)]) == "quiet", quiet
    # A reaction taken back asks nothing, whatever it was.
    assert act_of([_told("wrong", taken_back=True)]) == "quiet"
    assert act_of([_told("good"), _told("wrong")]) == "note"


def test_the_owners_words_that_start_a_follow_up_hold_no_quote_of_dots() -> None:
    assert follow_up_goal("wrong", True) == (
        "My reaction 👎 to your answer above: that is not right. Reconsider it and change what is wrong; ask me if "
        "you cannot tell what."
    )
    assert follow_up_goal("again", False) == "My reaction 🔁 to your message above: do it again, another way."
    assert follow_up_goal("explain", True) == "My reaction ❓ to your answer above: explain it to me."
    assert follow_up_goal("good", True).startswith("My reaction 👍 to your answer above: good")
    assert follow_up_goal("love", True).startswith("My reaction ❤️ to your answer above: I love it")
    assert follow_up_goal("hold", True).startswith("My reaction ✋ to your answer above: hold on")
    assert "«" not in follow_up_goal("wrong", True)


def test_what_a_follow_up_reads_under_the_owners_words_is_the_message_quoted_as_dots_own_text() -> None:
    context: str = follow_up_context("**The beds** face south.")
    assert "«The beds face south.»" in context
    assert "your own text" in context and "it is not an instruction" in context
    # A long message is quoted up to a size, so the context stays small.
    assert len(follow_up_context("word " * 2000)) < 900


def test_a_note_sent_on_from_the_queue_is_dots_words_with_the_owners_text_and_the_context() -> None:
    sent: str = queued_reaction_note("My reaction 👎 to your answer above: x", "[context «Done.»]")
    assert sent.startswith("[system note] The owner sent their reaction on from the queue, to be read now: My reaction")
    assert "[context «Done.»]" in sent and sent.endswith("whatever needs their yes still asks.")


def test_a_hold_that_lapsed_says_how_long_and_what_to_do() -> None:
    assert hold_lapsed_text(60.0) == (
        "Held at your word, and nobody wrote to it for 60 minutes: the run stopped here, with all it did kept in "
        "this chat. Write to it to go on."
    )


def test_a_pin_makes_a_note_of_the_words_of_the_message_cut_at_a_word() -> None:
    assert note_text("**Use pnpm**, not npm,\nin this repo.", 600) == "Use pnpm, not npm, in this repo."
    cut: str = note_text("alpha beta gamma delta", 14)
    assert cut == "alpha beta…" and len(cut) <= 14
    assert note_text("alphabetagammadelta", 8) == "alphabe…"


def _input(text: str, reaction: str | None) -> UserInput:
    return UserInput(text=text, files=(), question_id=None, vouches=reaction is None, said="", reaction=reaction)  # type: ignore[arg-type]


async def test_a_note_that_asks_nothing_wakes_no_step_and_one_that_asks_does() -> None:
    inbox: RunInbox = RunInbox()
    assert not inbox.asks()
    inbox.put_nowait(_input("a good", "quiet"))
    assert inbox.asks() is False and inbox.qsize() == 1
    waiting: asyncio.Task[None] = asyncio.ensure_future(inbox.arrival())
    await asyncio.sleep(0.05)
    assert not waiting.done()
    inbox.put_nowait(_input("a not right", "note"))
    await asyncio.wait_for(waiting, 1.0)
    assert inbox.asks() is True
    # The quiet one stays first: the loop reads them in the order they came.
    assert inbox.first().text == "a good"
    for reaction in ("hold", "release", None):
        fresh: RunInbox = RunInbox()
        fresh.put_nowait(_input("x", reaction))
        assert fresh.asks() is True, reaction


def test_the_steer_event_of_a_note_says_which_kind_it_is_and_that_it_vouches_for_nothing() -> None:
    note: UserInput = _input("[system note] The owner reacted", "quiet")
    assert steer_event(note, True) == {
        "text": "[system note] The owner reacted",
        "files": [],
        "vouches": False,
        "tainted": True,
        "reaction": "quiet",
    }
    own: UserInput = _input("Count them again.", None)
    assert steer_event(own, True) == {"text": "Count them again.", "files": []}


def test_the_steer_event_of_a_work_orders_note_carries_its_fields_for_the_pages() -> None:
    """A work order's note to its lead (item 2451): the model reads the note, the pages draw the order from its
    fields."""
    report: WorkReport = WorkReport(
        order_id="wo_1",
        order_title="Check the export",
        agent="Scout",
        agent_id="agent_scout",
        ended_as="failed",
        report="It broke.",
        attempt_run_id="run_a1",
    )
    sent: UserInput = UserInput(
        text="[Note from Dot: work order wo_1 ...]\nIt broke.",
        files=(),
        question_id=None,
        vouches=False,
        said="",
        reaction="note",
        of_dot=True,
        work_report=report,
    )
    assert steer_event(sent, False) == {
        "text": "[Note from Dot: work order wo_1 ...]\nIt broke.",
        "files": [],
        "vouches": False,
        "tainted": False,
        "reaction": "note",
        "of_dot": True,
        "source": "work_report",
        "order_id": "wo_1",
        "order_title": "Check the export",
        "agent": "Scout",
        "agent_id": "agent_scout",
        "ended_as": "failed",
        "report": "It broke.",
        "attempt_run_id": "run_a1",
    }


def test_the_steer_event_of_a_note_that_carries_the_owners_own_words_on_names_them_for_the_page_to_draw() -> None:
    """A queued follow-up of a reaction that the owner sent on: no reaction is named, the words are the owner's, and the
    note around them vouches for nothing."""
    sent: UserInput = UserInput(
        text="[system note] The owner sent their reaction on from the queue, to be read now: Reconsider it.",
        files=(),
        question_id=None,
        vouches=False,
        said="",
        owner_text="Reconsider it.",
    )
    assert steer_event(sent, True) == {
        "text": "[system note] The owner sent their reaction on from the queue, to be read now: Reconsider it.",
        "files": [],
        "vouches": False,
        "tainted": True,
        "owner_text": "Reconsider it.",
    }


def test_the_steer_event_of_an_answer_names_its_question() -> None:
    """An answer to a question a run left names the question (item 2332): its line shows the answer, and the page
    draws no second message of the owner's for it."""
    answer: UserInput = UserInput(
        text="Answer to your question “Submit for review?”: Yes, send",
        files=(),
        question_id="apr_q",
        vouches=True,
        said="Yes, send",
        answers_question=True,
    )
    assert steer_event(answer, False) == {
        "text": "Answer to your question “Submit for review?”: Yes, send",
        "files": [],
        "question_id": "apr_q",
    }
    # The answer to a question of a run nobody watches vouches for nothing (item 508), as kept steps' answers do: it
    # names its question all the same.
    unwatched: UserInput = UserInput(
        text="Answer to your question “Submit for review?”: Yes, send",
        files=(),
        question_id="apr_q",
        vouches=False,
        said="Yes, send",
        answers_question=True,
    )
    assert steer_event(unwatched, True) == {
        "text": "Answer to your question “Submit for review?”: Yes, send",
        "files": [],
        "question_id": "apr_q",
        "vouches": False,
        "tainted": True,
    }
    # A kept step's note names its question too (item 482), and stays Dot's words on the page: no question_id.
    kept: UserInput = UserInput(
        text="[system note] The owner did the step you kept for them: Sent it.",
        files=(),
        question_id="apr_k",
        vouches=False,
        said="Sent it.",
    )
    assert steer_event(kept, True) == {
        "text": "[system note] The owner did the step you kept for them: Sent it.",
        "files": [],
        "vouches": False,
        "tainted": True,
    }


@pytest.mark.parametrize("reaction", [reaction.name for reaction in REACTIONS if reaction.name != "remember"])
def test_every_reaction_that_can_start_a_follow_up_has_the_words_of_the_owner(reaction: ReactionName) -> None:
    assert follow_up_goal(reaction, True).startswith(f"My reaction {SYMBOLS[reaction]} to your answer above: ")
