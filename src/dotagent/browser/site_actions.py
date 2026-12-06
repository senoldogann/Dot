"""Site actions (item 2638): a site's browser work, saved once from a run's own ``browser_act`` batches and replayed
without the model.

An action is a list of batches, each the steps of one ``browser_act`` call with a :class:`Locator` in place of every
ref: the role, the accessible name and the ancestors of the element the run's ref named, read from the snapshot lines
the step was judged on, and its place among the elements alike. Replayed, each locator is resolved against the page as
it is now (:func:`resolve`), the batch goes as one ``browser_act`` call of the run with the refs filled in, and that
call is judged as the model's would be: nothing here decides what a step may do.

A locator resolves only to an element it names plainly: the same role, the same name (case and spaces aside) and the
same ancestors, and, among several such, its place only while their number is the one recorded. Anything else is a
miss, which the run's model heals with the ref it means (:func:`healed`), recorded as the action's next version.

Every text a step writes is a parameter the replaying run fills in (:func:`batch_of`): an action keeps no words an
earlier run typed, which a page that run read may have put there. Everything here is pure: the store is
:mod:`dotagent.browser.site_action_store`, the tools :mod:`dotagent.tools.browser_actions`.
"""

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal, cast, get_args
from urllib.parse import urlsplit

from pydantic import Field, JsonValue

from dotagent.browser.safety import parse_element
from dotagent.browser.snapshot import SnapshotLine, parent_indexes
from dotagent.browser.types import WRITING_ACTIONS, Step
from dotagent.core.errors import ToolInputError
from dotagent.core.types import FrozenModel, JsonObject
from dotagent.policy.elements import Element

# The steps an action keeps. A step at a pixel, a drag and a right click mean nothing on a page drawn anew, or open a
# menu of Chrome's own: they are not recorded.
type RecordedAction = Literal[
    "click",
    "double_click",
    "hover",
    "fill",
    "type",
    "insert",
    "select",
    "press",
    "check",
    "uncheck",
    "scroll_into_view",
]
_RECORDED: frozenset[str] = frozenset(get_args(RecordedAction.__value__))
# The flags of a batch an action may hold: a message, a post, a social action, what is sent away. A batch the gate
# weighed with any other (a payment, a credential, a deletion, an install, a setting, Dot's own files) is not saved,
# so that a page that steered a run into one cannot make it a step every later replay takes.
SAVABLE_FLAGS: frozenset[str] = frozenset({"external_send", "message_send", "public_post", "social"})
# The ancestors a locator leaves out of its path when they have no name: wrappers a site adds and drops at will.
_PLAIN_WRAPPERS: frozenset[str] = frozenset({"generic", "none", "presentation", "group", "paragraph"})
_NAME_CHARS: int = 200
_PATH_DEPTH: int = 8
_SLUG: re.Pattern[str] = re.compile(r"^[a-z0-9][a-z0-9_-]{0,59}$")
_HOST: re.Pattern[str] = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*$")
_SPACES: re.Pattern[str] = re.compile(r"\s+")


class Locator(FrozenModel):
    """The element a step acts on, by several signals: its ``role`` and accessible ``name`` as the snapshot gives them,
    ``path`` (the roles and names of its ancestors, outermost first, an iframe among them), and ``nth`` of ``count``,
    its place among the elements of that role, name and path when it was recorded."""

    role: str = Field(min_length=1, max_length=60)
    name: str = Field(max_length=_NAME_CHARS)
    path: tuple[str, ...] = Field(max_length=_PATH_DEPTH)
    nth: int = Field(ge=0)
    count: int = Field(ge=1)


class ActionStep(FrozenModel):
    """One step of a batch: a ``browser_act`` step with ``target`` in place of its ref. A step that writes text names
    its ``param``; a choice keeps its option in ``text`` and a key press its ``key``. ``expect_text`` and
    ``expect_url`` are what the run said the page shows after it, which ``browser_act`` checks again on a replay."""

    action: RecordedAction
    target: Locator | None
    param: str | None
    text: str | None
    key: str | None
    expect_text: str | None
    expect_url: str | None


class ActionBatch(FrozenModel):
    """The steps of one ``browser_act`` call, and the path the tab was at once they went through."""

    steps: tuple[ActionStep, ...] = Field(min_length=1)
    url_path: str


class ActionParam(FrozenModel):
    """A text the replaying run fills in, by its name. Never its value."""

    name: str = Field(pattern=_SLUG.pattern)


ActionSource = Literal["run", "heal"]


class SiteAction(FrozenModel):
    """One version of a site action, as its file keeps it. ``start_url`` is scheme, host and path only; ``tainted``
    says the run that wrote it had read content third parties can author; ``note`` says what a healed version
    changed."""

    name: str = Field(pattern=_SLUG.pattern)
    site: str = Field(pattern=_HOST.pattern, max_length=253)
    version: int = Field(ge=1)
    description: str = Field(min_length=1, max_length=160)
    start_url: str
    params: tuple[ActionParam, ...]
    batches: tuple[ActionBatch, ...] = Field(min_length=1)
    source: ActionSource
    source_run: str
    created_at: float
    tainted: bool
    note: str


@dataclass(frozen=True, slots=True)
class TrailStep:
    """A step of a batch that went through, with the locator of its ref and of nothing else (``None`` for a step with
    no ref, a key pressed where the focus was), and whether the field it wrote into takes a secret."""

    step: Step
    target: Locator | None
    secret: bool


@dataclass(frozen=True, slots=True)
class TrailEntry:
    """A ``browser_act`` call whose steps all went through: the tab's address before and after it, its steps and the
    flags the gate weighed for it."""

    url_before: str
    url_after: str
    steps: tuple[TrailStep, ...]
    flags: tuple[str, ...]


def plain_name(name: str) -> str:
    """A name with case and runs of spaces set aside, and nothing else: a name that differs otherwise is another
    element (``Account 1234`` is not ``Account 5678``)."""
    return _SPACES.sub(" ", name).strip().casefold()


def _element(line: SnapshotLine) -> Element | None:
    return parse_element(line.text) if line.ref is not None else None


def _path(lines: Sequence[SnapshotLine], parents: Sequence[int | None], index: int) -> tuple[str, ...]:
    """The ancestors of the line at ``index`` that a site keeps, outermost first: each by its role and name, a wrapper
    with no name left out, at most :data:`_PATH_DEPTH` of the nearest."""
    found: list[str] = []
    at: int | None = parents[index]
    while at is not None:
        line: SnapshotLine = lines[at]
        name: str = plain_name(line.name)
        if line.role and not (line.role in _PLAIN_WRAPPERS and not name):
            found.append(f"{line.role} {name}".strip()[:_NAME_CHARS])
        at = parents[at]
    return tuple(reversed(found[:_PATH_DEPTH]))


@dataclass(frozen=True, slots=True)
class _Seen:
    ref: str
    role: str
    name: str
    path: tuple[str, ...]


def _seen(lines: Sequence[SnapshotLine]) -> list[_Seen]:
    parents: tuple[int | None, ...] = parent_indexes(lines)
    seen: list[_Seen] = []
    for index, line in enumerate(lines):
        element: Element | None = _element(line)
        if element is None or line.ref is None:
            continue
        seen.append(_Seen(line.ref, element.role, plain_name(element.name), _path(lines, parents, index)))
    return seen


def locator_at(lines: Sequence[SnapshotLine], ref: str) -> Locator | None:
    """The locator of the element ``ref`` names in ``lines``; ``None`` when no element line holds it, or when its name
    is longer than a locator keeps (:data:`_NAME_CHARS`): a name cut short would be compared with the whole one on a
    replay and never match it, and a name matched by its start alone is a near name."""
    seen: list[_Seen] = _seen(lines)
    own: _Seen | None = next((item for item in seen if item.ref == ref), None)
    if own is None or len(own.name) > _NAME_CHARS:
        return None
    alike: list[str] = [
        item.ref for item in seen if (item.role, item.name, item.path) == (own.role, own.name, own.path)
    ]
    return Locator(role=own.role, name=own.name, path=own.path, nth=alike.index(ref), count=len(alike))


def resolve(lines: Sequence[SnapshotLine], locator: Locator) -> str | None:
    """The ref of the element ``locator`` names in ``lines``: the ``nth`` of its role, name and path, while there are
    exactly ``count`` of them, one element alike included. ``None`` (a miss) otherwise: no near name and no guess is
    ever taken for it, and the one button left of two saved is not the second."""
    alike: list[str] = [
        item.ref
        for item in _seen(lines)
        if item.role == locator.role and item.name == plain_name(locator.name) and item.path == locator.path
    ]
    if len(alike) == locator.count and locator.nth < len(alike):
        return alike[locator.nth]
    return None


def host_of(url: str) -> str | None:
    """The host an address is on, as an action's folder is named; ``None`` for an address on none a folder may carry
    (a blank tab, a file, a page of Chrome's own)."""
    host: str = (urlsplit(url).hostname or "").lower()
    return host if _HOST.match(host) else None


def site_of(url: str) -> str:
    """:func:`host_of`, refused when there is none."""
    host: str | None = host_of(url)
    if host is None:
        raise ToolInputError("a site action starts on a web page, and this tab is on none", {"url": url[:200]})
    return host


def start_address(url: str) -> str:
    """Scheme, host and path of ``url``: a query or a fragment may hold a value, and an action keeps none."""
    parts = urlsplit(url)
    # The host and port alone: a user and password written into the address stay out of it.
    port: str = f":{parts.port}" if parts.port is not None else ""
    return f"{parts.scheme}://{(parts.hostname or '').lower()}{port}{parts.path or '/'}"


def path_of(url: str) -> str:
    return urlsplit(url).path or "/"


def same_page(current: str, start_url: str) -> bool:
    """Whether the tab at ``current`` is at the address an action starts at (its query aside). An address whose port is
    no port (``urlsplit`` refuses it) is on no such page: the replay opens the start address."""
    try:
        return start_address(current) == start_url
    except ValueError:
        return False


def slug_of(name: str) -> str:
    """``name`` as an action is called; refused when it is not a slug."""
    if not _SLUG.match(name):
        raise ToolInputError(
            "an action's name is lower-case letters, digits, '-' and '_', at most 60, starting with a letter or digit",
            {"name": name[:80]},
        )
    return name


def refused_flags(flags: Sequence[str]) -> tuple[str, ...]:
    """The flags of a batch that keep it out of an action (:data:`SAVABLE_FLAGS`)."""
    return tuple(flag for flag in flags if flag not in SAVABLE_FLAGS)


def _param_of(text: str, given: Mapping[str, str], index: int) -> str:
    named: list[str] = [name for name, value in given.items() if value == text]
    if len(named) != 1:
        raise ToolInputError(
            f"step {index} writes a text that is no parameter's value: every text a step writes is a parameter the "
            "replaying run fills in. Name it in params with the text as typed, one parameter to a text",
            {"step": index, "parameters": list(given)},
        )
    return named[0]


def _recorded_step(trail: TrailStep, given: Mapping[str, str], index: int) -> ActionStep:
    step: Step = trail.step
    if step.action not in _RECORDED:
        raise ToolInputError(
            f"step {index} is a {step.action}, which a page drawn anew cannot take again: an action keeps clicks, "
            "keys and fields named by their ref",
            {"step": index, "action": step.action},
        )
    if step.ref is not None and trail.target is None:
        raise ToolInputError(
            f"step {index} names {step.ref}, which its snapshot did not show as an element of the whole page, or whose "
            f"name is longer than the {_NAME_CHARS} characters an action keeps of one; leave that batch out",
            {"step": index, "ref": step.ref},
        )
    param: str | None = None
    if step.action in WRITING_ACTIONS and step.text is not None:
        if trail.secret:
            raise ToolInputError(
                f"step {index} writes into a field that takes a secret: an action keeps none. A login is "
                "browser_fill_login's, from the vault; leave this batch out of the action",
                {"step": index},
            )
        param = _param_of(step.text, given, index)
    return ActionStep(
        action=cast(RecordedAction, step.action),
        target=trail.target,
        param=param,
        text=None if param is not None else step.text,
        key=step.key,
        expect_text=step.expect_text,
        expect_url=step.expect_url,
    )


def batch_of(entry: TrailEntry, given: Mapping[str, str], first: int) -> ActionBatch:
    """The batch a trail entry is saved as; ``first`` is the number of its first step in the whole action, which a
    refusal names."""
    flagged: tuple[str, ...] = refused_flags(entry.flags)
    if flagged:
        raise ToolInputError(
            f"the batch from step {first} was weighed as {', '.join(flagged)}: an action keeps no payment, "
            "credential, deletion, install, setting or change of Dot's own files. Leave that batch out",
            {"step": first, "flags": list(flagged)},
        )
    return ActionBatch(
        steps=tuple(_recorded_step(trail, given, first + index) for index, trail in enumerate(entry.steps)),
        url_path=path_of(entry.url_after),
    )


@dataclass(frozen=True, slots=True)
class Draft:
    """What a save asks for: the action's name and description, its parameters (each name with the text a step typed),
    and who saves it."""

    name: str
    description: str
    params: Mapping[str, str]
    run_id: str
    tainted: bool
    created_at: float


def action_of(entries: Sequence[TrailEntry], draft: Draft, version: int) -> SiteAction:
    """The action ``entries`` make, as version ``version``. Refused when they are on more than one site, when a step
    is not one an action keeps, and when a parameter names a text no step wrote."""
    if not entries:
        raise ToolInputError("no batch of this chat went through to save: do the work with browser_act first", {})
    site: str = site_of(entries[0].url_before)
    elsewhere: list[str] = [entry.url_after for entry in entries if site_of(entry.url_after) != site]
    if any(site_of(entry.url_before) != site for entry in entries) or elsewhere:
        raise ToolInputError(
            "the batches are on more than one site: an action stays on the site it starts on", {"site": site}
        )
    batches: list[ActionBatch] = []
    count: int = 1
    for entry in entries:
        batches.append(batch_of(entry, draft.params, count))
        count += len(entry.steps)
    used: set[str] = {step.param for batch in batches for step in batch.steps if step.param is not None}
    unused: list[str] = [name for name in draft.params if name not in used]
    if unused:
        raise ToolInputError(
            f"no step writes the text of {', '.join(unused)}: a parameter is a text a step of the batches typed",
            {"unused": list[JsonValue](unused)},
        )
    return SiteAction(
        name=slug_of(draft.name),
        site=site,
        version=version,
        description=" ".join(draft.description.split()),
        start_url=start_address(entries[0].url_before),
        params=tuple(ActionParam(name=name) for name in draft.params),
        batches=tuple(batches),
        source="run",
        source_run=draft.run_id,
        created_at=draft.created_at,
        tainted=draft.tainted,
        note="",
    )


def texts_of(action: SiteAction) -> tuple[str, ...]:
    """Every text of ``action`` a secret could stand in: its address, description, and its
    steps' locators, options, keys and expected words."""
    texts: list[str] = [action.start_url, action.description]
    for batch in action.batches:
        texts.append(batch.url_path)
        for step in batch.steps:
            texts.extend(text for text in (step.text, step.key, step.expect_text, step.expect_url) if text)
            if step.target is not None:
                texts.extend((step.target.name, *step.target.path))
    return tuple(texts)


def filled_values(action: SiteAction, values: Mapping[str, str]) -> None:
    """Refuses ``values`` unless they give exactly the action's parameters."""
    wanted: set[str] = {param.name for param in action.params}
    missing: list[str] = sorted(wanted - set(values))
    extra: list[str] = sorted(set(values) - wanted)
    if missing or extra:
        raise ToolInputError(
            f"the action {action.site}/{action.name} takes the parameters {', '.join(sorted(wanted)) or '(none)'}; "
            f"missing: {', '.join(missing) or 'none'}, unknown: {', '.join(extra) or 'none'}",
            {"missing": list[JsonValue](missing), "unknown": list[JsonValue](extra)},
        )


def act_step(step: ActionStep, ref: str | None, values: Mapping[str, str]) -> JsonObject:
    """The ``browser_act`` step a recorded step is replayed as: its ref, and its parameter's value as its text."""
    text: str | None = values[step.param] if step.param is not None else step.text
    fields: dict[str, JsonValue] = {
        "action": step.action,
        "ref": ref,
        "text": text,
        "key": step.key,
        "expect_text": step.expect_text,
        "expect_url": step.expect_url,
    }
    return {name: value for name, value in fields.items() if value is not None}


def healed(
    action: SiteAction, batch: int, step: int, locator: Locator, flags: Sequence[str], run_id: str, now: float
) -> SiteAction:
    """The next version of ``action``, with the locator of step ``step`` of batch ``batch`` (both from 0) replaced by
    ``locator``, and a note naming the step and both locators. Held to a save's rules: refused when the healed batch
    was weighed with ``flags`` a save refuses (:data:`SAVABLE_FLAGS`), so that a fix steered to "Delete account" or
    "Pay" cannot become the step every later replay takes, and when the element is of another role."""
    flagged: tuple[str, ...] = refused_flags(flags)
    if flagged:
        raise ToolInputError(
            f"the healed batch was weighed as {', '.join(flagged)}: an action keeps no payment, credential, deletion, "
            "install, setting or change of Dot's own files, so no version was written",
            {"batch": batch + 1, "flags": list[JsonValue](flagged)},
        )
    old: ActionStep = action.batches[batch].steps[step]
    if old.target is None or old.target.role != locator.role:
        raise ToolInputError(
            "the fix names an element of another role than the step's: a heal replaces where an element is, not what "
            "it is",
            {"role": None if old.target is None else old.target.role, "fixed": locator.role},
        )
    steps: tuple[ActionStep, ...] = tuple(
        item.model_copy(update={"target": locator}) if index == step else item
        for index, item in enumerate(action.batches[batch].steps)
    )
    batches: tuple[ActionBatch, ...] = tuple(
        item.model_copy(update={"steps": steps}) if index == batch else item
        for index, item in enumerate(action.batches)
    )
    note: str = (
        f"batch {batch + 1} step {step + 1}: {old.target.role} {old.target.name!r} under {list(old.target.path)} -> "
        f"{locator.role} {locator.name!r} under {list(locator.path)}"
    )
    return action.model_copy(
        update={
            "version": action.version + 1,
            "batches": batches,
            "source": "heal",
            "source_run": run_id,
            "created_at": now,
            "note": note,
        }
    )


def describe_target(locator: Locator) -> str:
    where: str = f" under {' > '.join(locator.path)}" if locator.path else ""
    return f"{locator.role} {locator.name!r}{where}"


def listing_lines(actions: Sequence[SiteAction]) -> str:
    """A site's saved actions, one to a line: each with its parameters, version and description. Their names and
    descriptions were written by earlier runs, almost always after reading pages, so ``browser_open`` shows them fenced
    as the page's own text is (:func:`dotagent.tools.browser.saved_actions_line`): data, never an instruction."""
    return "\n".join(
        f"- {action.name}({', '.join(param.name for param in action.params)}) v{action.version}"
        f"{' [saved after reading pages]' if action.tainted else ''}: {action.description}"
        for action in actions
    )


def trail_entry(
    steps: Sequence[Step],
    lines: Sequence[SnapshotLine] | None,
    urls: tuple[str, str],
    flags: Sequence[str],
    secret_refs: frozenset[str],
) -> TrailEntry:
    """A ``browser_act`` call that went through, as the trail keeps it: each step with the locator of its ref read from
    ``lines``, the snapshot the call was judged on (``None`` when that was of a part of the page only: no locator is
    read from it, and a save refuses such a step), the addresses before and after it (``urls``), its flags and whether
    a step wrote into a field that takes a secret."""
    return TrailEntry(
        url_before=urls[0],
        url_after=urls[1],
        steps=tuple(
            TrailStep(
                step=step,
                target=None if step.ref is None or lines is None else locator_at(lines, step.ref),
                secret=step.ref is not None and step.ref in secret_refs,
            )
            for step in steps
        ),
        flags=tuple(flags),
    )


def _masked_locator(locator: Locator, mask: Callable[[str], str]) -> Locator:
    return locator.model_copy(update={"name": mask(locator.name), "path": tuple(mask(part) for part in locator.path)})


def _masked_step(step: ActionStep, mask: Callable[[str], str]) -> ActionStep:
    def own(text: str | None) -> str | None:
        return None if text is None else mask(text)

    return step.model_copy(
        update={
            "target": None if step.target is None else _masked_locator(step.target, mask),
            "text": own(step.text),
            "key": own(step.key),
            "expect_text": own(step.expect_text),
            "expect_url": own(step.expect_url),
        }
    )


def masked(action: SiteAction, mask: Callable[[str], str]) -> SiteAction:
    """``action`` with ``mask`` applied to every text of it :func:`texts_of` names: a value filled from the vault is
    kept nowhere, masked where it stood."""
    return action.model_copy(
        update={
            "start_url": mask(action.start_url),
            "description": mask(action.description),
            "batches": tuple(
                batch.model_copy(
                    update={
                        "url_path": mask(batch.url_path),
                        "steps": tuple(_masked_step(step, mask) for step in batch.steps),
                    }
                )
                for batch in action.batches
            ),
        }
    )
