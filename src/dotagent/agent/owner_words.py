"""The owner's words a run holds, told apart from what Dot wrote (items 2610, 2611): what a reviewer reads of them, what
a code check reads, and what lasts beyond the run. Pure functions over :class:`~dotagent.store.models.OwnerWord`."""

from collections.abc import Iterable, Sequence

from dotagent.agent.questions import OwnerAnswer, QuestionOption, owner_answer
from dotagent.store.models import OwnerWord

# What a typed answer to a question of the run is shown as: the owner's words alone, never the question, which the run
# wrote and a page it read may have written (the review of 2026-11-01).
ANSWER_MARK: str = "(Answer to a question of the run) "
# The quotes that hold a label in the sentence of a pick: a label loses its own, so that it cannot close the quote.
_QUOTES: tuple[str, ...] = ("“", "”", '"')


def typed(text: str) -> OwnerWord:
    """Words the owner typed."""
    return OwnerWord(kind="typed", text=text)


def typed_words(text: str) -> tuple[OwnerWord, ...]:
    """The owner's own message ``text`` as their words: none when it is empty."""
    return (typed(text),) if text.strip() else ()


def pick_sentence(label: str) -> str:
    """What a reviewer reads of an option of Dot's question that the owner picked (item 2610): Dot's fixed sentence
    around the label, on one line, with no quote of the label's own, which says that the wording is Dot's and that the
    pick is their yes to that option alone."""
    plain: str = " ".join(label.split())
    for quote in _QUOTES:
        plain = plain.replace(quote, "'")
    return (
        f"(The owner picked this option of a question Dot asked: “{plain}”. The option is Dot's wording: the pick is "
        "their yes to that option exactly as written, and to nothing else Dot's question or options say.)"
    )


def answer_words(options: Sequence[QuestionOption], answer: str) -> tuple[OwnerWord, ...]:
    """The owner's words an ``answer`` to a question offering ``options`` carries (:func:`owner_answer`): what they
    typed, marked as an answer, then each option they picked. Never the question."""
    told: OwnerAnswer = owner_answer(options, answer)
    written: tuple[OwnerWord, ...] = (typed(f"{ANSWER_MARK}{told.written}"),) if told.written else ()
    return (*written, *(OwnerWord(kind="pick", text=label) for label in told.picked))


def reviewed(words: Iterable[OwnerWord]) -> tuple[str, ...]:
    """The owner's ``words`` as the reviewers read them, oldest first: typed words and a secret note as written, a pick
    in Dot's sentence (:func:`pick_sentence`)."""
    return tuple(pick_sentence(word.text) if word.kind == "pick" else word.text for word in words)


def checked_text(words: Iterable[OwnerWord]) -> str:
    """The owner's ``words`` a code check reads (``ToolContext.user_text``: the hosts ``scope_add`` grounds, the text
    a secret field takes): what they typed and the secret notes they wrote, never a pick, whose wording is Dot's."""
    return "\n".join(word.text for word in words if word.kind != "pick")


def lasting(words: Iterable[OwnerWord]) -> tuple[OwnerWord, ...]:
    """What of the owner's ``words`` may be kept beyond the run (a schedule a run made, item 2611): all but the secret
    notes, a short code they wrote on a secret card."""
    return tuple(word for word in words if word.kind != "secret")


def said_text(words: Iterable[OwnerWord]) -> str:
    """What the owner typed among ``words``, joined: the words of theirs a model's prompt quotes as their message."""
    return "\n".join(word.text for word in words if word.kind == "typed")


def without_repeats(words: Iterable[OwnerWord]) -> tuple[OwnerWord, ...]:
    """``words`` with each one once, at its first place: the same words recorded on every firing of a schedule, or on
    a continuation and the run it goes on from, are read once."""
    return tuple(dict.fromkeys(words))
