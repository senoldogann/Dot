"""The life of a question card (item 2683): a question ``ask_user`` (or a ``finish``) left on the chat, from open to how
it ended. The card is an approval record (``ApprovalStatus``); how a card that is no longer open ended is read from its
status and who decided it, so the states live here, in one place, and the page mirrors them
(``static/js/cardstate.js``):

- ``open``: it waits for the owner (``pending`` or ``left``);
- ``answered``: the owner tapped an option or wrote an answer on the card, or wrote in the chat instead of pressing it
  (``approved``, :data:`CHAT_DECIDER`, the words they wrote as its note);
- ``skipped``: the owner dismissed it (``denied``);
- ``replaced``: the run asked the same question again, and the new card is the one to answer (``expired``,
  :data:`REPLACED_DECIDER`);
- ``closed``: the run closed it itself, as it no longer needs an answer (``expired``, :data:`AGENT_DECIDER`, the run's
  reason as its note);
- ``expired``: anything else that ended it unanswered: its chat rewound to before it, its time run out.

Each move away from ``open`` is a :class:`CardEnd`, made by one function here; the broker stores it
(``ApprovalBroker.end_card``), and only on a card that is still open."""

import re
from typing import Literal

from dotagent.core.types import FrozenModel
from dotagent.store.models import ApprovalRecord, ApprovalStatus

type CardState = Literal["open", "answered", "skipped", "replaced", "closed", "expired"]

# The tool whose cards are questions to the owner: the run's own (``ask_user``, a ``finish``'s questions), and cards the
# daemon leaves under its name, such as the hop limit's (item 1741), which are no question of the run's.
ASK_USER_TOOL: str = "ask_user"
# The marks in a card's args of the questions the run asked itself: one ``ask_user`` put while the run works (item
# 2457), which the chat draws as a card in the conversation, answered with a tap, whose dismissal tells the run to pick
# itself; and one a ``finish`` left as it ends (item 2130). Only these are the run's to close or to ask again.
MID_RUN_KEY: str = "mid_run"
FINISH_QUESTION_KEY: str = "finish_question"
# The mark of the hop limit's card (item 1741): the owner's leave for a chain of agents to go on, never the run's.
HOP_CARD_KEY: str = "hop_limit"
# Who decided a card that ended without a press on it.
CHAT_DECIDER: str = "chat"
REPLACED_DECIDER: str = "replaced"
AGENT_DECIDER: str = "agent"
# What a card keeps of the message that answered it, and of the reason the run closed it: the message itself stands in
# the chat, and the reason is a line on the card.
ANSWER_NOTE_MAX_CHARS: int = 2000
CLOSE_REASON_MAX_CHARS: int = 200
_SPACES: re.Pattern[str] = re.compile(r"\s+")
# The marks a question may end with or not and still be the same question.
_END_MARKS: str = "?？.!…:;"


class CardEnd(FrozenModel):
    """How an open card ends: the status, who decided and the note the approval record keeps."""

    status: Literal["approved", "expired"]
    decided_by: str
    note: str


def card_state(status: ApprovalStatus, decided_by: str | None) -> CardState:
    """The state of a card whose record has ``status``, decided by ``decided_by`` (None while open)."""
    match status:
        case "pending" | "left":
            return "open"
        case "approved":
            return "answered"
        case "denied":
            return "skipped"
        case "expired":
            if decided_by == REPLACED_DECIDER:
                return "replaced"
            if decided_by == AGENT_DECIDER:
                return "closed"
            return "expired"


def is_open(card: ApprovalRecord) -> bool:
    """Whether ``card`` is an open question card left on its chat: ``left`` and no step kept for the owner (item 482,
    which has a time of its own and is not a question)."""
    return card.status == "left" and card.kept_until is None


def asked_by_the_run(card: ApprovalRecord) -> bool:
    """Whether ``card`` is an open question its run asked itself, with ``ask_user`` while it worked or in its
    ``finish``: the cards a run may close (``close_question``) or replace by asking again. Defined by the marks those
    two put, so that a card the daemon leaves under ``ask_user`` (the hop limit's, a later one) is never the run's."""
    return (
        is_open(card)
        and card.tool == ASK_USER_TOOL
        and card.args.get(HOP_CARD_KEY) is None
        and (card.args.get(MID_RUN_KEY) is True or card.args.get(FINISH_QUESTION_KEY) is True)
    )


def answerable_in_chat(card: ApprovalRecord) -> bool:
    """Whether a message written in the chat answers ``card``: an open question its run asked while it worked, which
    says "Or answer in the chat below" and whose run was told the answer comes as the owner's message. A ``finish``'s
    questions have an answer each in the panel."""
    return asked_by_the_run(card) and card.args.get(MID_RUN_KEY) is True


def asked_before(card: ApprovalRecord, moment: float) -> bool:
    """Whether ``card`` was asked by ``moment``: a message answers only the cards open when it was sent, not one its
    run asked after reading it."""
    return card.created_at <= moment


def _clipped(text: str, most: int) -> str:
    stripped: str = text.strip()
    return stripped if len(stripped) <= most else f"{stripped[: most - 1].rstrip()}…"


def answered_in_chat(text: str) -> CardEnd:
    """The end of an open card the owner answered by writing ``text`` in the chat instead of pressing it."""
    return CardEnd(status="approved", decided_by=CHAT_DECIDER, note=_clipped(text, ANSWER_NOTE_MAX_CHARS))


def replaced() -> CardEnd:
    """The end of an open card whose question the run asked again: the new card is the one to answer."""
    return CardEnd(status="expired", decided_by=REPLACED_DECIDER, note="")


def closed_by_agent(reason: str) -> CardEnd:
    """The end of an open card the run closed itself, for ``reason``."""
    return CardEnd(status="expired", decided_by=AGENT_DECIDER, note=_clipped(reason, CLOSE_REASON_MAX_CHARS))


def question_key(text: str) -> str:
    """A question's words as two askings of it are compared: case, runs of white space and the marks it ends with
    do not count."""
    return _SPACES.sub(" ", text).strip().rstrip(_END_MARKS).strip().casefold()


def same_question(asked: str, other: str) -> bool:
    """Whether ``asked`` and ``other`` are the same question (:func:`question_key`)."""
    return question_key(asked) == question_key(other)
