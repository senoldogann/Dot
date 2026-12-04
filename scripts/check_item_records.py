"""A commit writes its own item's records and no other's (item 1265).

An item's `changes/<n>.md` and `roadmap/<n>.md` are the words that item stands on: another item's commit that writes
one of them erases what that item did, and the roadmaps then disagree with the code. It happened twice while the
numbers of parallel work raced: a branch renumbered to the number main had just taken, and its records landed on the
item that took it. This reads each `Item N:` commit of a branch and fails when it writes `changes/<m>.md` or
`roadmap/<m>.md` for an m it does not name.

It also fails when an item a commit names has no `roadmap/<n>.md` at the head (item 2589): a new item's number is
taken by adding its file, so a branch whose `Item N:` commits never wrote it left the item without its record.

It also fails when an item adds `changes/<n>.md`, which a change in what Dot does writes, while no commit of that item
touches a page under `docs/` that the branch, as a whole, still changes, or says why none describes it in a trailer
`Docs: none (<why>)`, read as git reads trailers (item 2590): a changelog entry says what Dot does changed, so it is
where a page that describes the old behaviour goes stale.

It also fails when any commit of the branch adds a `roadmap/<n>.md` that the base already holds, whatever the commit's
title (item 2595): the number was taken by other work since the branch chose it, and merging would put two items under
one number. Each commit's own changes are read, so a branch that has merged main since still shows the file it added.
An item that goes on from main, whose file the base already holds, modifies it rather than adding it. The fix is a free
number from `uv run python scripts/next_item.py`.

It also fails when a `roadmap/<n>.md` file has no `### <n>. <title>` line of its own number, which the index
(`scripts/roadmap_index.py`, written on demand and not kept in git, item 2570) could not read into a row. It reads the
files as `--head` holds them, from git (item 2596).
"""

from __future__ import annotations

import argparse
import importlib.util
import re
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import NamedTuple

# A commit's subject: "Item 1265: ...", or "Items 1262, 1263 and 1264: ...".
_ITEM = re.compile(r"^Items?\b[^:]*")
_NUMBER = re.compile(r"\d+")
# An item's records: `changes/1265.md` and `roadmap/1265.md`.
_RECORD = re.compile(r"^(?:changes|roadmap)/(\d+)\.md$")
# The value of a commit's `Docs:` trailer when no page under `docs/` describes its change: "none (<why>)".
_NO_DOCS = re.compile(r"^none \((?=[^)]*[^\s)]).+\)$")
# What separates one commit's block from the next in `git log`'s output, and its subject from its body and files.
_SEPARATOR = "\x1e"
_FIELD = "\x1f"


class GitReadError(Exception):
    """Git answered something this script cannot read: no finding about the branch, so the run exits 2."""


class Commit(NamedTuple):
    """A commit of the branch: its subject, its message's trailers as git reads them (`git interpret-trailers --parse`),
    and the files it touched with git's status letter."""

    subject: str
    trailers: tuple[tuple[str, str], ...]
    changes: tuple[tuple[str, str], ...]

    @property
    def files(self) -> tuple[str, ...]:
        return tuple(path for _, path in self.changes)


def item_numbers(subject: str) -> set[int]:
    """The items a commit subject names, empty for a commit that is no item's."""
    if not _ITEM.match(subject):
        return set()
    return {int(number) for number in _NUMBER.findall(subject.split(":", 1)[0])}


def offences(commits: list[tuple[str, list[str]]]) -> list[str]:
    """One line for each record a commit of one item wrote that belongs to another."""
    found: list[str] = []
    for subject, files in commits:
        items = item_numbers(subject)
        if not items:
            continue
        for path in files:
            record = _RECORD.match(path)
            if record is not None and int(record.group(1)) not in items:
                found.append(f"{subject}\n writes {path}, which is item {record.group(1)}'s")
    return found


def missing_roadmaps(commits: list[Commit], tracked: set[str]) -> list[str]:
    """One line for each item a commit names whose `roadmap/<n>.md` the head does not hold (item 2589)."""
    named: dict[int, str] = {}
    for commit in commits:
        for number in sorted(item_numbers(commit.subject)):
            named.setdefault(number, commit.subject)
    return [
        f"{subject}\n names item {number}, and the branch holds no roadmap/{number}.md"
        for number, subject in sorted(named.items())
        if f"roadmap/{number}.md" not in tracked
    ]


def taken_numbers(commits: list[Commit], held: set[str], base: str) -> list[str]:
    """One line for each `roadmap/<n>.md` a commit of the branch adds, whatever its title, while the base ``base``
    already holds it, its `roadmap/` files being ``held`` (item 2595)."""
    found: list[str] = []
    for commit in commits:
        for status, path in commit.changes:
            if status == "A" and path.startswith("roadmap/") and _RECORD.match(path) is not None and path in held:
                found.append(
                    f"{commit.subject}\n adds {path}, which {base} already holds: its item number is taken; take a"
                    " free number with `uv run python scripts/next_item.py`"
                )
    return found


def says_no_docs(commit: Commit) -> bool:
    """Whether a trailer of the commit is `Docs: none (<why>)`, with a why."""
    return any(key.lower() == "docs" and _NO_DOCS.match(value.strip()) for key, value in commit.trailers)


def undocumented(commits: list[Commit], net: tuple[tuple[str, str], ...]) -> list[str]:
    """One line for each item whose `changes/<n>.md` the branch adds, as its net diff ``net`` from where it leaves the
    base shows, while no commit of the item touches a page under `docs/` that the net diff still changes, and none
    carries a `Docs: none (<why>)` trailer (item 2590). A page one commit changes and a later one puts back counts for
    nothing."""
    changed: set[str] = {path for _, path in net}
    added: set[int] = set()
    for status, path in net:
        record = _RECORD.match(path)
        if status == "A" and path.startswith("changes/") and record is not None:
            added.add(int(record.group(1)))
    documented: set[int] = set()
    for commit in commits:
        if says_no_docs(commit) or any(path.startswith("docs/") and path in changed for path in commit.files):
            documented |= item_numbers(commit.subject)
    return [
        f"item {number} adds changes/{number}.md, and no commit of it changes a page under docs/ that the pull request"
        " still changes, or says 'Docs: none (<why>)' in a trailer"
        for number in sorted(added - documented)
    ]


def _git(arguments: list[str], cwd: str | None, given: str) -> str:
    return subprocess.run(["git", *arguments], input=given, check=True, capture_output=True, text=True, cwd=cwd).stdout


def trailers(message: str, cwd: str | None) -> tuple[tuple[str, str], ...]:
    """A commit message's trailers, as git reads them (`git interpret-trailers --parse`): the last paragraph's
    `Key: value` lines alone, never a line of the body that only looks like one."""
    out = _git(["interpret-trailers", "--parse"], cwd, message)
    rows = [line.split(":", 1) for line in out.splitlines() if ":" in line]
    return tuple((key.strip(), value.strip()) for key, value in rows)


def net_changes(base: str, head: str, cwd: str | None) -> tuple[tuple[str, str], ...]:
    """What the branch changes, as a whole, from where it leaves `base`: each path with git's status letter."""
    fork = _git(["merge-base", base, head], cwd, "").strip()
    out = _git(["diff", "--no-renames", "--name-status", fork, head], cwd, "")
    rows = [line.split("\t", 1) for line in out.splitlines() if "\t" in line]
    return tuple((status, path) for status, path in rows)


def history(base: str, head: str, cwd: str | None) -> list[Commit]:
    """Every commit between `base` and `head`, oldest last, with its trailers and the files it touched."""
    out = subprocess.run(
        [
            "git",
            "log",
            "--no-renames",
            f"--format={_SEPARATOR}%s{_FIELD}%B{_FIELD}",
            "--name-status",
            f"{base}..{head}",
        ],
        check=True,
        capture_output=True,
        text=True,
        cwd=cwd,
    ).stdout
    found: list[Commit] = []
    for block in out.split(_SEPARATOR):
        if block.strip() == "":
            continue
        subject, message, listing = block.split(_FIELD)
        rows = [line.split("\t", 1) for line in listing.splitlines() if "\t" in line]
        found.append(Commit(subject, trailers(message, cwd), tuple((status, path) for status, path in rows)))
    return found


def commits(base: str, head: str, cwd: str | None = None) -> list[tuple[str, list[str]]]:
    """The commits between `base` and `head`, each with the files it touched."""
    return [(commit.subject, list(commit.files)) for commit in history(base, head, cwd)]


def tracked_roadmaps(head: str, cwd: str | None) -> set[str]:
    """The `roadmap/` files the commit ``head`` holds."""
    out = subprocess.run(
        ["git", "ls-tree", "-r", "--name-only", head, "--", "roadmap"],
        check=True,
        capture_output=True,
        text=True,
        cwd=cwd,
    ).stdout
    return set(out.splitlines())


def blobs(revision: str, paths: list[str], cwd: str | None) -> list[str]:
    """The text of each of ``paths`` as the commit ``revision`` holds it, in their order, read in one
    `git cat-file --batch`."""
    asked = "".join(f"{revision}:{path}\n" for path in paths).encode("utf-8")
    out = subprocess.run(["git", "cat-file", "--batch"], input=asked, check=True, capture_output=True, cwd=cwd).stdout
    texts: list[str] = []
    offset = 0
    for path in paths:
        end = out.index(b"\n", offset)
        header = out[offset:end].split()
        if len(header) != 3 or header[1] != b"blob":
            raise GitReadError(f"git cat-file answered {out[offset:end]!r} for {revision}:{path}")
        size = int(header[2])
        texts.append(out[end + 1 : end + 1 + size].decode("utf-8"))
        offset = end + 1 + size + 1
    return texts


def index_errors(head: str, cwd: str | None) -> list[str]:
    """Why item files of the commit ``head`` cannot be read into the index's rows (`scripts/roadmap_index.py`'s
    `entry`). They are read from git, not from a folder: the pre-push hook runs this script from the owner's checkout,
    whose files are not the branch pushed (item 2596)."""
    path = Path(__file__).resolve().parent / "roadmap_index.py"
    spec = importlib.util.spec_from_file_location("roadmap_index", path)
    assert spec is not None and spec.loader is not None
    module: ModuleType = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    numbered: list[tuple[int, str]] = []
    for name in sorted(tracked_roadmaps(head, cwd)):
        record = _RECORD.match(name)
        if record is not None and name.startswith("roadmap/"):
            numbered.append((int(record.group(1)), name))
    found: list[str] = []
    for (number, _), text in zip(numbered, blobs(head, [name for _, name in numbered], cwd), strict=True):
        try:
            module.entry(number, text)
        except ValueError as unread:
            found.append(str(unread))
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="origin/main", help="the branch the commit sits on")
    parser.add_argument("--head", default="HEAD", help="the commit to read back from")
    args = parser.parse_args(argv)
    branch = history(args.base, args.head, None)
    found = offences([(commit.subject, list(commit.files)) for commit in branch])
    for line in found:
        print(f"error: item records mixed: {line}", file=sys.stderr)
    unrecorded = missing_roadmaps(branch, tracked_roadmaps(args.head, None))
    for line in unrecorded:
        print(f"error: item without its record: {line}", file=sys.stderr)
    taken = taken_numbers(branch, tracked_roadmaps(args.base, None), args.base)
    for line in taken:
        print(f"error: item number already taken: {line}", file=sys.stderr)
    undocumented_items = undocumented(branch, net_changes(args.base, args.head, None))
    for line in undocumented_items:
        print(f"error: change without its docs: {line}", file=sys.stderr)
    unread = index_errors(args.head, None)
    for line in unread:
        print(f"error: {line}", file=sys.stderr)
    return 1 if found or unrecorded or taken or undocumented_items or unread else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except subprocess.CalledProcessError as failed:
        # Exit 2, not 1: git could not be read, which is no finding about the branch (the pre-push hook says so).
        print(f"error: {failed.cmd} exited {failed.returncode}: {failed.stderr}", file=sys.stderr)
        raise SystemExit(2) from failed
    except GitReadError as unreadable:
        print(f"error: {unreadable}", file=sys.stderr)
        raise SystemExit(2) from unreadable
