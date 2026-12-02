"""A chat keeps the instructions it began with, and is told what changed in a note (item 2268).

A provider reads a prompt back from its cache only while the prompt starts with what an earlier call sent. A chat's
system prompt was built anew from the state of the moment at every message, and that state moves between two messages
of one chat: a skill learned meanwhile, an MCP server that connected, a bot made, the iPhone's app opened or closed, the
day. On the owner's runs of 2026-11-29 and 11-30 the system prompt differed from the run before it in 21 of 59
follow-ups, and those read 0 to 1 % of their first step from the cache where the others read 92 % (DeepSeek: 18.3 s
against 8.0 s for that step; Anthropic: 0 % against 99 %).

So the parts of the instructions that list what a run has (:class:`dotagent.agent.prompt.PromptSection`, ``listed``)
are kept per chat as they were when its instructions were written (the pin), and a later run of the chat sends those
same bytes. What the parts would list now is told in a note under the run's message, whole each time: every
difference between the instructions and now, in place of any earlier note.

Whether the chat was told is read from the chat itself, never kept beside it (:func:`note_to_tell`): the newest such
note among the messages its history holds is the one that stands, so a note a rewind took out, one a run was cut before
writing, or one a schedule's condensed history left out is simply written again. The rules are never kept: when a part
that is rules differs (a deploy, another mode or approval, the owner's free mode), when the kept parts hold a value
saved as a secret since, when the chat's history was written
anew (a compaction, a rewind to a version before), when the differences have grown long or when the kept instructions
no longer fit the run's window, the instructions are written again as they stand, and the pin with them; a note of the
old instructions still in the history is then said to hold no more.

Pure: the loop reads and stores the pin and stores the note."""

import hashlib
from collections.abc import Mapping, Sequence
from typing import Literal

from dotagent.agent.prompt import PromptSection
from dotagent.core.text import mask_known
from dotagent.core.types import FrozenModel

# The note's first line, and the note of a chat whose instructions list again what holds.
CHANGES_LEAD: str = (
    "[system note] What your instructions list has changed since they were written for this chat. Where they and "
    "this note differ, this note holds; it stands in place of any earlier note like it:"
)
BACK_NOTE: str = (
    "[system note] What your instructions list holds again as written there; an earlier note that said otherwise "
    "holds no more."
)
_ADDED: str = "Now also:"
_REMOVED: str = "No longer:"
# What follows a note in the message that holds it: nothing, or the next note of that message.
_NEXT_NOTE: str = "\n\n[system note]"
# The event a run records of its instructions: ``reason`` (:data:`PinReason`), the keys of the listed parts that
# differ from the kept text (``changed``) and whether a note told the chat of them (``told``; never when the
# instructions were written again, which hold them).
PIN_EVENT: str = "prompt_pin"
# Differences longer than this are no note: the instructions are written again, which costs one cold step and ends
# the growth (the listed parts together are some 20,000 characters on the owner's Dot).
REPIN_CHARS: int = 6_000

# Why a run's instructions are the chat's kept ones ("kept") or were written again: the chat's first run, rules that
# differ, kept instructions that hold a value Dot holds as a secret now, a history written anew, differences grown
# long, kept instructions that no longer fit the run's window.
PinReason = Literal["kept", "first", "rules", "secret", "history", "size", "window"]


class PromptPin(FrozenModel):
    """What a chat keeps of its instructions: the digest of the rules they were written with, the version of the
    chat's history then, and each listed part's text as the instructions hold it."""

    rules: str
    version: int
    pinned: dict[str, str]


class PinnedPrompt(FrozenModel):
    """A run's instructions and what goes with them: ``system``, the prompt it sends; ``since``, every difference
    between the instructions and now ("" for none), which :func:`note_to_tell` tells under the run's message and the
    loop hands again after a compaction; ``pin``, what the chat keeps for its next run; ``reason``, and the keys of the
    listed parts that differ now from the instructions the chat kept (``changed``), also when those were written again
    (which parts had moved by then, beside the reason)."""

    system: str
    since: str
    pin: PromptPin
    reason: PinReason
    changed: tuple[str, ...]


def rules_digest(rules: str, tail: str) -> str:
    """The digest of a run's rules: the parts of its prompt that are rules, and what is written after its parts
    (``tail``, the line of the owner's free mode)."""
    return hashlib.sha256(f"{rules}\n\n{tail}".encode()).hexdigest()


def _lines(text: str) -> list[str]:
    return [line.rstrip() for line in text.splitlines() if line.strip()]


def _listed(text: str) -> list[str]:
    """What a part lists: its lines but for its heading, which a note says once as the part's name."""
    return [line for line in _lines(text) if not line.startswith("# ")]


def _title(key: str, *texts: str) -> str:
    """What a note calls a part: its heading, as the instructions or the present state write it, else its key."""
    for text in texts:
        first: str = next(iter(_lines(text)), "")
        if first.startswith("# "):
            return first[2:]
    return key


def changes_note(order: Sequence[str], pinned: Mapping[str, str], now: Mapping[str, str]) -> str:
    """Every difference between the listed parts as the instructions hold them (``pinned``) and as they stand
    (``now``), part by part in ``order``: the lines that stand now and are not in the instructions, and those of the
    instructions that stand no more. The same lines in another order are no difference. "" when nothing differs."""
    blocks: list[str] = []
    for key in order:
        was: list[str] = _listed(pinned.get(key, ""))
        stands: list[str] = _listed(now.get(key, ""))
        in_instructions: set[str] = set(was)
        standing: set[str] = set(stands)
        added: list[str] = [line for line in stands if line not in in_instructions]
        removed: list[str] = [line for line in was if line not in standing]
        if not added and not removed:
            continue
        block: list[str] = [f"{_title(key, pinned.get(key, ''), now.get(key, ''))}:"]
        if added:
            block.extend([_ADDED, *added])
        if removed:
            block.extend([_REMOVED, *removed])
        blocks.append("\n".join(block))
    return "" if not blocks else "\n\n".join([CHANGES_LEAD, *blocks])


def _written(sections: Sequence[PromptSection], texts: Mapping[str, str], tail: str) -> str:
    """The system prompt of ``sections`` with each listed part as ``texts`` holds it."""
    parts: list[str] = [texts.get(part.key, "") if part.listed else part.text for part in sections]
    return "\n\n".join(part for part in parts if part) + tail


def holds_secret(pin: PromptPin, held: Sequence[str]) -> bool:
    """Whether a listed part ``pin`` keeps holds one of ``held``, the values Dot holds as secrets now: the parts are
    masked as they are written, and a value saved as a secret after that (or a note of it, item 2375) would else go
    to the provider with every later message of the chat (item 2376)."""
    return any(mask_known(text, held) != text for text in pin.pinned.values())


def pin_prompt(
    sections: Sequence[PromptSection],
    rules: str,
    tail: str,
    version: int,
    pin: PromptPin | None,
    held: Sequence[str],
) -> PinnedPrompt:
    """The instructions of a run of a chat whose kept instructions are ``pin`` (``None``: it keeps none) and whose
    history is at ``version``, from the parts of its prompt as they stand (``sections``, which the caller masks;
    ``held``, the values Dot holds as secrets now, says whether the kept ones still hold one), the digest of its rules
    and what is written after the parts (``tail``); see the module."""
    order: list[str] = [part.key for part in sections if part.listed]
    now: dict[str, str] = {part.key: part.text for part in sections if part.listed}
    since: str = "" if pin is None else changes_note(order, pin.pinned, now)
    reason: PinReason = (
        "first"
        if pin is None
        else "rules"
        if pin.rules != rules
        else "secret"
        if holds_secret(pin, held)
        else "history"
        if pin.version != version
        else "size"
        if len(since) > REPIN_CHARS
        else "kept"
    )
    changed: tuple[str, ...] = (
        ()
        if pin is None
        else tuple(key for key in order if set(_listed(pin.pinned.get(key, ""))) != set(_listed(now[key])))
    )
    if pin is None or reason != "kept":
        fresh: PromptPin = PromptPin(rules=rules, version=version, pinned=now)
        return PinnedPrompt(system=_written(sections, now, tail), since="", pin=fresh, reason=reason, changed=changed)
    return PinnedPrompt(
        system=_written(sections, pin.pinned, tail), since=since, pin=pin, reason="kept", changed=changed
    )


def written_again(
    sections: Sequence[PromptSection], rules: str, tail: str, kept: PinnedPrompt, held: Sequence[str]
) -> PinnedPrompt:
    """The instructions written as they stand in place of ``kept``, which do not fit the run's window with every tool
    (they list something that is gone since, so those of the moment are smaller): the chat keeps these from here on.
    Left as they were, the kept ones would fail the same measure at every later message and the chat would keep
    nothing again (the pre-push review)."""
    fresh: PinnedPrompt = pin_prompt(sections, rules, tail, kept.pin.version, None, held)
    return fresh.model_copy(update={"reason": "window", "changed": kept.changed})


def holds_note(text: str, note: str) -> bool:
    """Whether the message ``text`` holds ``note`` whole: at its end, or with another note after it. A longer note that
    begins as ``note`` does is another note."""
    at: int = text.find(note)
    while at != -1:
        rest: str = text[at + len(note) :]
        if rest == "" or rest.startswith(_NEXT_NOTE):
            return True
        at = text.find(note, at + 1)
    return False


def note_to_tell(since: str, said: Sequence[str]) -> str:
    """What a run tells under its message of what its instructions list: ``since`` (every difference from them now, ""
    for none) unless the chat was told so already, read from ``said``, the user messages its history holds, oldest
    first. The newest note of this kind among them is the one that stands: when it is ``since``, nothing is told; when
    it says of other differences, ``since`` is, or, with no difference left (the state came back, or the instructions
    were written again), that the instructions hold. A chat no note stands in is told ``since`` alone. "" when nothing
    is to be told. A run that sends the instructions of the moment (one on the owner's Claude plan, a window too small
    for every tool, the switch off) asks with no difference, so that a note of a kept prompt it does not send is said
    to hold no more."""
    newest: str | None = next((text for text in reversed(said) if CHANGES_LEAD in text or BACK_NOTE in text), None)
    # In a text that holds several such notes (a session's messages in one), the last of them is the newest.
    told_at: int = -1 if newest is None else newest.rfind(CHANGES_LEAD)
    stands: bool = newest is not None and told_at > newest.rfind(BACK_NOTE)
    if since == "":
        return BACK_NOTE if stands else ""
    return "" if newest is not None and stands and holds_note(newest[told_at:], since) else since
