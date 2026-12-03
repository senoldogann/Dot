"""A check made from a review leaves the list only with a reason (item 2594).

`tests/review_checks.md` names, line by line, the test that keeps a finding the review made more than once from coming
back (REVIEW.md, "Checks made from reviews"); `tests/unit/test_review_rules.py` holds each line to a test that exists.
That test cannot see a line removed, one pointed at another test that exists, nor one whose finding was reworded, and
GitHub asks no code owner while branch protection does not require one: so a branch that drops a guard's line, then
the guard, would pass. This fails a branch whose list, where it leaves the base, held an entry (its test and its words)
that the list at its head no longer holds as it was, unless a line of one of its commits' messages answers for that
test: `Review-check-change: <path>::<test>: <why>`, three words of why at least, the same way a `Test-change:` line
answers for a weakened test (scripts/weakened_tests.py). An entry added is no change to answer for.

Before item 2594 the list was REVIEW.md's own section; a revision without `tests/review_checks.md` is read there.

Stdlib only. Usage: ``review_checks.py check --base <rev> --head <rev>``: the branch is read from where it leaves
``--base`` (their merge base). Exit 0: no entry changed unanswered; 1: those that did, listed; 2: git failed, a tree
lookup among them (a failed lookup is never read as a file that is not there).
"""

import argparse
import re
import subprocess
import sys

LIST = "tests/review_checks.md"
GUIDE = "REVIEW.md"
SECTION = "## Checks made from reviews"
# An entry: "- `tests/unit/test_x.py::test_y` — the finding it keeps fixed", continued on lines indented by two.
_ENTRY = re.compile(r"^- `(?P<key>tests/[^`]+?::test_[A-Za-z0-9_]+)` — (?P<words>.*)$")
# The line that answers for one: "Review-check-change: tests/unit/test_x.py::test_y: why it left".
_ANSWER = re.compile(r"^Review-check-change:\s*(?P<key>tests/\S+?::test_[A-Za-z0-9_]+):\s*(?P<why>.+)$", re.MULTILINE)
_REASON_WORDS = 3


def _git(arguments: list[str]) -> str:
    return subprocess.run(["git", *arguments], check=True, capture_output=True, text=True).stdout


def entries(text: str) -> dict[str, str]:
    """The entries a list holds: each `path::test` key with its words, continuation lines joined by a space."""
    found: dict[str, str] = {}
    key = ""
    for line in text.splitlines():
        match = _ENTRY.match(line)
        if match is not None:
            key = match["key"]
            found[key] = match["words"].strip()
        elif key != "" and line.startswith("  ") and line.strip() != "":
            found[key] = f"{found[key]} {line.strip()}"
        else:
            key = ""
    return found


def section(guide: str) -> str:
    """REVIEW.md's "Checks made from reviews", where the list stood before it had a file of its own."""
    start = guide.find(SECTION)
    return "" if start < 0 else guide[start + len(SECTION) :].split("\n## ", 1)[0]


def answered(messages: str) -> set[str]:
    """The keys the `Review-check-change:` lines of ``messages`` answer for, each with a reason of three words."""
    return {match["key"] for match in _ANSWER.finditer(messages) if len(match["why"].split()) >= _REASON_WORDS}


def unanswered(before: dict[str, str], after: dict[str, str], answers: set[str]) -> list[str]:
    """The keys of the entries the list held before and does not hold as they were (gone, or their words changed), with
    no line that answers for them."""
    return sorted(key for key, words in before.items() if after.get(key) != words and key not in answers)


def holds(revision: str, path: str) -> bool:
    """Whether ``revision``'s tree holds ``path``. A lookup that fails (no such revision, a broken repository) raises
    `subprocess.CalledProcessError`: it is never read as a tree without the file."""
    return _git(["ls-tree", "--name-only", revision, "--", path]).strip() == path


def listed_at(revision: str) -> dict[str, str]:
    """The keys the list names at ``revision``: its file, or REVIEW.md's section where there is no file yet. A revision
    with neither names none (a repository with no review guide); a branch that deletes both still has a base that
    named its checks, so each of them must be answered for."""
    if holds(revision, LIST):
        return entries(_git(["show", f"{revision}:{LIST}"]))
    if holds(revision, GUIDE):
        return entries(section(_git(["show", f"{revision}:{GUIDE}"])))
    return {}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="fail for a check that left the list with no reason")
    check.add_argument("--base", required=True, help="the branch the commits leave, e.g. origin/main")
    check.add_argument("--head", required=True, help="the branch's tip")
    args = parser.parse_args(argv)
    try:
        fork = _git(["merge-base", args.base, args.head]).strip()
        missing = unanswered(
            listed_at(fork), listed_at(args.head), answered(_git(["log", "--format=%B", f"{fork}..{args.head}"]))
        )
    except subprocess.CalledProcessError as error:
        print(f"review_checks: git failed: {error.cmd} answered {error.returncode}: {error.stderr}", file=sys.stderr)
        return 2
    for key in missing:
        print(f"review_checks: {LIST} no longer holds the entry of {key} as it was", file=sys.stderr)
    if missing:
        print(
            "review_checks: a check made from a review left the list or changed; say why in a commit message line"
            " `Review-check-change: <path>::<test>: <why>`, or put it back",
            file=sys.stderr,
        )
        return 1
    print("review_checks: every check made from a review is listed as it was, or its change is answered")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
