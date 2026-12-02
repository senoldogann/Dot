"""Where on a pull request a finding can stand (item 2428): GitHub takes an inline comment on a line of the head's side
of a hunk only, and a comment on a file as a whole (``subject_type: file``) on a file of the pull request's diff only.
Pure."""

import re
from collections.abc import Collection, Mapping

from dotagent.pr_review.model import Anchor, Finding

_FILE: re.Pattern[str] = re.compile(r"^\+\+\+ b/(.+)$")
_HUNK: re.Pattern[str] = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


def commentable_lines(diff: str) -> dict[str, frozenset[int]]:
    """The head-side line numbers of each file's hunks in a unified ``diff`` (``git diff``): its added lines and the
    context around them. A deleted file has none."""
    lines: dict[str, set[int]] = {}
    path: str | None = None
    at: int = 0
    for raw in diff.splitlines():
        if raw.startswith("+++ "):
            match: re.Match[str] | None = _FILE.match(raw)
            path = None if match is None else match.group(1)
            continue
        if raw.startswith("--- ") or raw.startswith("diff --git"):
            continue
        hunk: re.Match[str] | None = _HUNK.match(raw)
        if hunk is not None:
            at = int(hunk.group(1))
            continue
        if path is None or raw.startswith("\\"):
            continue
        if raw.startswith("-"):
            continue
        if raw.startswith(("+", " ")):
            lines.setdefault(path, set()).add(at)
            at += 1
    return {name: frozenset(numbers) for name, numbers in lines.items()}


def anchor_of(finding: Finding, lines: Mapping[str, frozenset[int]], files: Collection[str]) -> Anchor:
    """Where ``finding`` is posted: on its line when that line is one of ``lines`` (:func:`commentable_lines`), on its
    file as a whole when the file is one of the diff's ``files``, and in the review's text otherwise."""
    if finding.line in lines.get(finding.path, frozenset()):
        return "line"
    return "file" if finding.path in files else "review"
