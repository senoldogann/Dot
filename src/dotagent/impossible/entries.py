"""The entries of IMPOSSIBLE.md (item 2484), read from its Markdown: a ``### <id>`` heading under ``## Entries``, then
six ``- **Label:** text`` lines, each of which may go on over lines indented by two spaces. The file's head says what
each line holds. An entry that lacks a line, or whose re-run names another entry, is refused with the entry and the
line named."""

import re
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, ValidationError

from dotagent.core.errors import DotError
from dotagent.core.types import FrozenModel

_ENTRIES_HEADING: str = "## Entries"
_ENTRY: re.Pattern[str] = re.compile(r"^### (\S+)\s*$")
_LINE: re.Pattern[str] = re.compile(r"^- \*\*([^*]+):\*\* (.*)$")
_CODE: re.Pattern[str] = re.compile(r"^`([^`]+)`$")
_LABELS: dict[str, str] = {
    "Asked": "asked",
    "Evidence": "evidence",
    "Why it failed": "why",
    "Would make it possible": "would_make_possible",
    "Re-run": "rerun",
    "Check": "check",
}


class ImpossibleError(DotError):
    """IMPOSSIBLE.md does not read as its head says (an entry lacks a line, names another, or has a check no command
    runs), has no entry of the id asked for, or a check went where it never goes."""


class McpSignInCheck(FrozenModel):
    """Dot's own sign-in client opens the MCP server at ``url`` and follows its sign-in by GET up to the registration,
    which it does not send (:mod:`dotagent.impossible.probe`)."""

    kind: Literal["mcp-sign-in"]
    url: Annotated[str, Field(pattern=r"^https://\S+$")]


class SkipCheck(FrozenModel):
    """A check that needs a model, the owner or a sign-in in a browser: not run, and ``reason`` says why."""

    kind: Literal["skip"]
    reason: Annotated[str, Field(min_length=1)]


type EntryCheck = Annotated[McpSignInCheck | SkipCheck, Field(discriminator="kind")]


class ImpossibleEntry(FrozenModel):
    """One task Dot could not do, as IMPOSSIBLE.md writes it."""

    id: Annotated[str, Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]
    asked: Annotated[str, Field(min_length=1)]
    evidence: Annotated[str, Field(min_length=1)]
    why: Annotated[str, Field(min_length=1)]
    would_make_possible: Annotated[str, Field(min_length=1)]
    rerun: Annotated[str, Field(min_length=1)]
    check: EntryCheck


def entries_path() -> Path:
    """IMPOSSIBLE.md at the root of the checkout Dot runs from (``src/dotagent/impossible/`` is three folders below)."""
    return Path(__file__).resolve().parents[3] / "IMPOSSIBLE.md"


def _check(entry_id: str, text: str) -> dict[str, str]:
    code: re.Match[str] | None = _CODE.match(text)
    if code is None:
        raise ImpossibleError("an entry's Check is not one span of code", {"entry": entry_id, "check": text})
    kind, _, rest = code.group(1).partition(" ")
    if kind == "mcp-sign-in":
        return {"kind": kind, "url": rest.strip()}
    if kind == "skip":
        return {"kind": kind, "reason": rest.strip()}
    raise ImpossibleError(
        "an entry's Check is neither `mcp-sign-in <address>` nor `skip <reason>`", {"entry": entry_id, "check": text}
    )


def _entry(entry_id: str, lines: dict[str, str]) -> ImpossibleEntry:
    missing: list[str] = [label for label in _LABELS if label not in lines]
    if missing:
        raise ImpossibleError("an entry lacks a line", {"entry": entry_id, "missing": ", ".join(missing)})
    rerun_code: re.Match[str] | None = _CODE.match(lines["Re-run"])
    rerun: str = rerun_code.group(1) if rerun_code else lines["Re-run"]
    if rerun != f"dotx impossible check --id {entry_id}":
        raise ImpossibleError(
            "an entry's Re-run is not `dotx impossible check --id <its id>`", {"entry": entry_id, "rerun": rerun}
        )
    fields: dict[str, str | dict[str, str]] = {_LABELS[label]: text for label, text in lines.items()}
    fields["rerun"] = rerun
    fields["check"] = _check(entry_id, lines["Check"])
    try:
        return ImpossibleEntry.model_validate({"id": entry_id, **fields})
    except ValidationError as exc:
        # An address that is not https, or an id that is not lower-case words joined by hyphens.
        raise ImpossibleError("an entry does not validate", {"entry": entry_id, "errors": str(exc)}) from exc


def parse_entries(text: str) -> tuple[ImpossibleEntry, ...]:
    """The entries of IMPOSSIBLE.md's ``text``, in their order."""
    head, found, body = text.partition(f"\n{_ENTRIES_HEADING}\n")
    if not found:
        raise ImpossibleError(f"IMPOSSIBLE.md has no {_ENTRIES_HEADING!r} heading", {"start": head[:80]})
    entries: list[ImpossibleEntry] = []
    entry_id: str | None = None
    lines: dict[str, str] = {}
    label: str | None = None
    for raw in body.splitlines():
        heading: re.Match[str] | None = _ENTRY.match(raw)
        line: re.Match[str] | None = _LINE.match(raw)
        if heading is not None:
            if entry_id is not None:
                entries.append(_entry(entry_id, lines))
            entry_id, lines, label = heading.group(1), {}, None
        elif line is not None and entry_id is not None:
            label = line.group(1)
            if label not in _LABELS or label in lines:
                raise ImpossibleError("an entry has an unknown or repeated line", {"entry": entry_id, "line": raw})
            lines[label] = line.group(2).strip()
        elif raw.startswith("  ") and label is not None and entry_id is not None:
            lines[label] = f"{lines[label]} {raw.strip()}"
        elif raw.strip():
            raise ImpossibleError("a line under Entries is no part of an entry", {"entry": entry_id, "line": raw})
        else:
            label = None
    if entry_id is not None:
        entries.append(_entry(entry_id, lines))
    ids: list[str] = [entry.id for entry in entries]
    twice: list[str] = sorted({one for one in ids if ids.count(one) > 1})
    if twice:
        raise ImpossibleError("an id is used twice", {"ids": ", ".join(twice)})
    return tuple(entries)
