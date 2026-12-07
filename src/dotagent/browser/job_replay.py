"""A schedule's browser steps, recorded from its runs that ended done and replayed at its next firing before the
model takes its first step (item 2742), with no model choosing to save or to replay.

A recording is a site action of item 2638 (:mod:`dotagent.browser.site_actions`): a run's ``browser_act`` batches with
a locator in place of every ref, kept apart from the actions runs save (:mod:`dotagent.browser.job_replay_store`), so
that no save, heal or listing of a run reaches it. Only the leading chain of batches a firing may take again unattended
is kept (:func:`job_chain`), and by an allowlist, not by the gate's flags, which only know the words of a label: clicks
on links, tabs, menu and tree items, a hover or a scroll, text from the schedule's own goal written into a search box or
a combo box, Enter in a search box and keys that only move. A button, a box to tick, a choice, Enter in any other field
or a chord ends the chain, so a replay never submits, sends, posts or changes anything; the run's model does that after
it. The chain also ends where a batch does not start at the address the one before left the tab at, leaves the first
batch's site, was weighed by the gate with any flag, or holds a step written into a field that takes a secret; the
first address may hold no query or fragment (an account or a workspace in it would not be replayed).

A text a step writes is a parameter, its value read again from the schedule's goal at each firing (:class:`ParamSpan`,
held with the goal's digest): it must stand in the goal once, at word boundaries, so no word a run typed is stored, and
a goal edited since stops the replays. A chain is bound only once two runs that ended done made it alike
(:func:`after_run`): one page that steered one run makes no step every later firing takes. A replay plays exactly the
bound version, whose file's digest the binding keeps.

Everything here is pure; the files are :mod:`dotagent.browser.job_replay_store`, the recording and the replay
:mod:`dotagent.agent.job_replay`.
"""

import hashlib
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field

from dotagent.browser.site_actions import (
    ActionBatch,
    ActionStep,
    Draft,
    SiteAction,
    TrailEntry,
    TrailStep,
    action_of,
    host_of,
    texts_of,
)
from dotagent.browser.types import WRITING_ACTIONS
from dotagent.core.types import FrozenModel, JsonObject

# A recording of one batch saves less than the replay costs (a snapshot, and the model reads the page after it anyway).
MIN_BATCHES: int = 2
# A written text shorter than this is found in almost any goal by chance, so it says nothing of where it came from.
MIN_TEXT_CHARS: int = 3
_PREFIX: str = "job-"
_CLICK_ROLES: frozenset[str] = frozenset({"link", "tab", "menuitem", "treeitem"})
_FIELD_ROLES: frozenset[str] = frozenset({"searchbox", "combobox"})
_ANY_ROLE: frozenset[str] = frozenset({"hover", "scroll_into_view"})
_MOVING_KEYS: frozenset[str] = frozenset(
    {"escape", "tab", "arrowdown", "arrowup", "arrowleft", "arrowright", "pagedown", "pageup", "home", "end"}
)
# What a locator or an address of a recording may not hold: a mail address, a phone number (no dots: an IP address is
# none), an account number.
_PERSONAL: re.Pattern[str] = re.compile(
    r"[^\s@]+@[^\s@]+\.[a-z]{2,}|\+?\(?\d[\d ()-]{7,}\d|\b[a-z]{2}\d{2}(?: ?[a-z0-9]){10,30}\b", re.IGNORECASE
)
_SCHEDULE_ID: re.Pattern[str] = re.compile(r"^[A-Za-z0-9_-]{1,120}$")

type StopReason = Literal["not_found", "refused", "flagged", "failed"]


class ParamSpan(FrozenModel):
    """A parameter of the recorded action and where its value stands in the schedule's goal: ``goal[start:end]``."""

    name: str = Field(min_length=1, max_length=60)
    start: int = Field(ge=0)
    end: int = Field(ge=1)


class JobBinding(FrozenModel):
    """The recording a schedule's firings replay: the action ``site``/``name`` at ``version`` and the digest of its
    file, the digest of its steps (:func:`steps_digest`) and of the goal it was recorded under, its parameters' places
    in that goal, and the two runs that made it."""

    site: str = Field(min_length=1, max_length=253)
    name: str = Field(min_length=1, max_length=60)
    version: int = Field(ge=1)
    file_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    steps_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    goal_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    params: tuple[ParamSpan, ...]
    run_ids: tuple[str, ...]
    bound_at: float


class JobCandidate(FrozenModel):
    """A chain one run made, waiting for the next run that ends done to make it alike."""

    steps_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    goal_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    run_id: str
    seen_at: float


class JobRecording(FrozenModel):
    """A schedule's recording: the binding its firings replay (``None`` before two runs made one alike) and the chain
    waiting to be bound."""

    schedule_id: str = Field(pattern=_SCHEDULE_ID.pattern)
    binding: JobBinding | None
    candidate: JobCandidate | None


def schedule_folder_name(schedule_id: str) -> str | None:
    """``schedule_id`` as a folder is named, ``None`` for an id no folder may carry."""
    return schedule_id if _SCHEDULE_ID.match(schedule_id) else None


def goal_digest(goal: str) -> str:
    return hashlib.sha256(goal.encode("utf-8")).hexdigest()


def action_name_of(schedule_id: str) -> str:
    """The name of a schedule's recorded action: ``job-`` and its id, lower-case, kept to what a slug holds."""
    kept: str = "".join(char if char.isascii() and (char.isalnum() or char in "-_") else "-" for char in schedule_id)
    return (_PREFIX + kept.lower())[:60]


def _written(trail: TrailStep) -> str | None:
    step = trail.step
    return step.text if step.action in WRITING_ACTIONS and step.text is not None else None


def goal_place(text: str, goal: str) -> int | None:
    """Where ``text`` stands in ``goal``: only when it stands there once, at word boundaries, with no line break and at
    least :data:`MIN_TEXT_CHARS` characters; ``None`` otherwise."""
    if len(text.strip()) < MIN_TEXT_CHARS or "\n" in text or "\r" in text:
        return None
    places: list[int] = [match.start() for match in re.finditer(re.escape(text), goal)]
    if len(places) != 1:
        return None
    start: int = places[0]
    end: int = start + len(text)
    before: str = goal[start - 1] if start > 0 else " "
    after: str = goal[end] if end < len(goal) else " "
    return start if not before.isalnum() and not after.isalnum() else None


def _allowed(trail: TrailStep, goal: str) -> bool:
    """Whether a step that went through is one a firing may take again unattended (see the module)."""
    step = trail.step
    if trail.secret or (step.ref is not None and trail.target is None):
        return False
    role: str | None = None if trail.target is None else trail.target.role
    if step.action == "click":
        return role in _CLICK_ROLES
    if step.action in _ANY_ROLE:
        return trail.target is not None
    if step.action in WRITING_ACTIONS:
        written: str | None = _written(trail)
        return role in _FIELD_ROLES and written is not None and goal_place(written, goal) is not None
    if step.action == "press" and step.key:
        key: str = step.key.lower()
        if "+" in key:
            return False
        return role == "searchbox" if key == "enter" else key in _MOVING_KEYS
    return False


def _plain_start(url: str) -> bool:
    parts = urlsplit(url)
    return parts.scheme in ("http", "https") and not parts.query and not parts.fragment


def job_chain(entries: Sequence[TrailEntry], goal: str, limit: int) -> tuple[TrailEntry, ...]:
    """The leading batches of a run's ``entries`` a later firing may replay unattended (see the module); each holds at
    most ``limit`` steps (``[browser] max_batch_steps``)."""
    if not entries or not _plain_start(entries[0].url_before):
        return ()
    site: str | None = host_of(entries[0].url_before)
    if site is None:
        return ()
    chain: list[TrailEntry] = []
    for entry in entries:
        if chain and entry.url_before != chain[-1].url_after:
            break
        if host_of(entry.url_before) != site or host_of(entry.url_after) != site:
            break
        if entry.flags or len(entry.steps) > limit:
            break
        if not all(_allowed(trail, goal) for trail in entry.steps):
            break
        chain.append(entry)
    return tuple(chain)


def goal_params(chain: Sequence[TrailEntry], goal: str) -> tuple[dict[str, str], tuple[ParamSpan, ...]]:
    """A parameter for each distinct text the ``chain`` writes, by name (``text1``, ``text2``, …), and where it stands
    in ``goal``. Every such text stands there once: :func:`job_chain` keeps no other."""
    texts: list[str] = []
    for entry in chain:
        for trail in entry.steps:
            written: str | None = _written(trail)
            if written is not None and written not in texts:
                texts.append(written)
    values: dict[str, str] = {}
    spans: list[ParamSpan] = []
    for index, text in enumerate(texts, start=1):
        start: int | None = goal_place(text, goal)
        if start is None:
            raise ValueError("a text of the chain does not stand once in the goal")
        values[f"text{index}"] = text
        spans.append(ParamSpan(name=f"text{index}", start=start, end=start + len(text)))
    return values, tuple(spans)


def _plain_step(step: ActionStep) -> ActionStep:
    # The words and the address a run expected are page text: a replay checks the address itself.
    return step.model_copy(update={"expect_text": None, "expect_url": None})


def job_action(chain: Sequence[TrailEntry], draft: Draft) -> SiteAction | None:
    """The action a chain is recorded as, with no expected words or addresses; ``None`` when a locator, an address or
    the description holds what looks like a mail address, a phone number or an account number."""
    action: SiteAction = action_of(chain, draft, 1)
    plain: SiteAction = action.model_copy(
        update={
            "batches": tuple(
                batch.model_copy(update={"steps": tuple(_plain_step(step) for step in batch.steps)})
                for batch in action.batches
            )
        }
    )
    if any(_PERSONAL.search(text) for text in texts_of(plain)):
        return None
    return plain


def steps_digest(action: SiteAction) -> str:
    """The digest of what a replay of ``action`` does: its start address, its parameters and its batches."""
    shape: str = "\n".join(
        [action.start_url, ",".join(param.name for param in action.params)]
        + [batch.model_dump_json() for batch in action.batches]
    )
    return hashlib.sha256(shape.encode("utf-8")).hexdigest()


def values_of(binding: JobBinding, goal: str) -> dict[str, str] | None:
    """The parameters' values read from ``goal``; ``None`` when it is not the goal the binding was recorded under."""
    if goal_digest(goal) != binding.goal_sha256:
        return None
    return {span.name: goal[span.start : span.end] for span in binding.params}


type RecordingMove = Literal["keep", "bind", "wait"]


def after_run(recording: JobRecording | None, steps_sha256: str, goal_sha256: str) -> RecordingMove:
    """What a run that ended done with a chain of digest ``steps_sha256`` does to the schedule's recording: ``keep``
    when it is the bound one, ``bind`` when it is the one waiting (the second run alike), ``wait`` otherwise (it waits
    for the next run; a binding stays until then)."""
    if recording is not None and recording.binding is not None:
        bound: JobBinding = recording.binding
        if (bound.steps_sha256, bound.goal_sha256) == (steps_sha256, goal_sha256):
            return "keep"
    if recording is not None and recording.candidate is not None:
        waiting: JobCandidate = recording.candidate
        if (waiting.steps_sha256, waiting.goal_sha256) == (steps_sha256, goal_sha256):
            return "bind"
    return "wait"


def same_place(url: str, start_url: str, path: str) -> bool:
    """Whether the tab at ``url`` is on the scheme, host and port of ``start_url``, at ``path``."""
    try:
        here = urlsplit(url)
        start = urlsplit(start_url)
        return (here.scheme, here.hostname, here.port, here.path or "/") == (
            start.scheme,
            start.hostname,
            start.port,
            path,
        )
    except ValueError:
        return False


@dataclass(frozen=True, slots=True)
class ReplayReport:
    """What a firing's replay came to: whether every batch went through (``done``), how many recorded steps went
    through of ``total``, in how many seconds, and, when it stopped, why."""

    site: str
    done: bool
    steps: int
    total: int
    seconds: float
    reason: StopReason | None


def steps_through(action: SiteAction, batches: int) -> int:
    return sum(len(batch.steps) for batch in action.batches[:batches])


def report_of(action: SiteAction, went: int, reason: StopReason | None, seconds: float) -> ReplayReport:
    """The report of a replay of ``action`` whose first ``went`` batches went through, stopped for ``reason`` (``None``
    when every batch went)."""
    return ReplayReport(
        site=action.site,
        done=reason is None,
        steps=steps_through(action, went),
        total=steps_through(action, len(action.batches)),
        seconds=round(seconds, 1),
        reason=reason,
    )


_WHY: Mapping[StopReason, str] = {
    "not_found": "the page no longer showed the element that step acts on as it was recorded",
    "refused": "that step was refused, and the refusal stands: do not do it another way",
    "flagged": "the page now has that step send, post or change something, which a replay never does",
    "failed": "that step failed or the page was not where the recording left it",
}


def replay_note(report: ReplayReport) -> str:
    """What the run's model is told under its goal of the replay made before its first step. Dot's words alone: no
    text of a page is in it."""
    lead: str = "[Dot replayed the browser steps recorded from this schedule's earlier runs before you started"
    if report.done:
        return (
            f"{lead}: all {report.total} steps on {report.site} went through in {report.seconds:.1f} s, and the tab is "
            "where they left it. Do not do them again: read the page (browser_snapshot or browser_read_text) and go on "
            "with the rest of the task from there.]"
        )
    sent: str = (
        "no step was sent"
        if report.steps == 0
        else f"steps 1 to {report.steps} of {report.total} went through and nothing after them was sent"
    )
    return (
        f"{lead}, on {report.site}: {sent}. It stopped before step {report.steps + 1}, because "
        f"{_WHY[report.reason or 'failed']}. The tab is where it stopped: read the page and do the rest of the task "
        "yourself, without doing those steps again.]"
    )


def report_event_data(report: ReplayReport) -> JsonObject:
    """The ``job_replay`` event's data, which the chat shows as a line of the run (web and Dot Next)."""
    return {
        "site": report.site,
        "done": report.done,
        "steps": report.steps,
        "total": report.total,
        "seconds": report.seconds,
        "stopped_at": None if report.done else report.steps + 1,
        "reason": report.reason,
    }


def batches_fit(batches: Sequence[ActionBatch], limit: int) -> bool:
    return all(len(batch.steps) <= limit for batch in batches)
