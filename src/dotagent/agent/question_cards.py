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
