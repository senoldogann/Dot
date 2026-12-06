"""The fast lane for a small fix of a red main (the owner's decision of 2026-12-06).

A fix of a red main used to wait for its own pull request's full checks (the `checks` job of gate.yml: format, lint,
types, the interface checks and every unit test on Linux) though its author had already run what it touches. A pull
request takes the fast lane, and the gate skips `checks` for it, when all of these hold:

- it comes from a branch of this repository, not a fork;
- its body has a line ``Fixes-main-red: <run id>`` (or the run's link) naming a run that is red on main now: the
  gate's (scripts/main_macos_green.py ``red_now``): only the gate holds merges, so only its red needs a fast lane;
- its body has a line ``Local-checks: <what ran>; <what ran>; ...`` listing, separated by ``;``, exactly what its author
  ran on the head: ``ruff format``, ``ruff check``, ``mypy`` and the unit tests (``tests/unit``), each by those words,
  and at least one more entry, the failing test itself (``tests/smoke/test_x.py::test_y``, ``ChatUITests/testZ``);
- it changes fewer than :data:`MAX_CHANGED_LINES` lines (added and removed together) in at most :data:`MAX_FILES`
  files;
- it changes no closed path (:func:`closed`), at either end of a rename: nothing under ``.github/`` or ``scripts/``
  (every script that decides a merge, a guard or a test run), nothing that loads or keeps the quarantine, and nothing
  REVIEW.md lists under "Always needs a human".

Everything else still runs and must pass: `prose`, `guards` (hook stamps, test changes, local files, review checks, item
records), `changes`, and what `changes` starts for the files (the desktop checks, zizmor); `ci` passes once those did.
The pre-push hook's review and the security reviews are unchanged. scripts/merge_pr.py asks again at the merge: a pull
request whose gate run skipped `checks` merges only while it is prose alone or still takes this lane (the run it names
still red, its body unchanged), so a lane taken at the push cannot outlive the red it fixed.

The body is read when the gate's run starts (a push or a reopen starts one; an edit of the body alone does not).

Usage: ``fast_lane.py decide <pr number> <REVIEW.md path>`` prints ``true`` or ``false`` (why, on stderr). The gate runs
main's copy of it, as it does its guards, so a branch cannot widen its own lane. Stdlib only.
"""

import fnmatch
import importlib.util
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

# A fast-lane change is smaller than this many lines, added and removed together.
MAX_CHANGED_LINES: int = 200
# A pull request of more files than this is no small fix (binary files count no lines).
MAX_FILES: int = 15
# What a Local-checks line must name, each by these words (case aside).
REQUIRED_CHECKS: tuple[str, ...] = ("ruff format", "ruff check", "mypy", "tests/unit")
# What a change keeps out of the lane whatever REVIEW.md says: everything that decides a merge, a guard or a test run
# (a lane pull request skips its own `checks`, but every later pull request is checked by what it left), the iPhone
# test scripts, and the files that load or hold the quarantine of flaky tests.
CLOSED_FOLDERS: tuple[str, ...] = (".github/", "scripts/", "ios/next/scripts/")
CLOSED_FILES: tuple[str, ...] = ("tests/conftest.py", "tests/quarantine.toml", "tests/quarantine_plugin.py")
_HUMAN_HEADING: str = "## Always needs a human"
_BACKTICKED: re.Pattern[str] = re.compile(r"`([^`\s]+)`")
_FIXES_MAIN_RED: re.Pattern[str] = re.compile(r"^Fixes-main-red:(.*)$", re.MULTILINE | re.IGNORECASE)
_RUN_NAMED: re.Pattern[str] = re.compile(r"(?:/actions/runs/|(?<![\w/]))(\d{5,})\b")
_LOCAL_CHECKS: re.Pattern[str] = re.compile(r"^Local-checks:(.*)$", re.MULTILINE | re.IGNORECASE)


@dataclass(frozen=True)
class PullRequest:
    """What the lane reads of a pull request: its body, its size, its files and whether it comes from a fork."""

    number: int
    body: str
    changed_lines: int
    files: tuple[str, ...]
    from_fork: bool


def declared_fixes(body: str) -> frozenset[int]:
    """The runs a pull request's ``body`` says it fixes: each ``Fixes-main-red:`` line's run ids or run links."""
    return frozenset(int(found) for line in _FIXES_MAIN_RED.findall(body) for found in _RUN_NAMED.findall(line))


def local_checks(body: str) -> tuple[str, ...]:
    """The entries of the ``Local-checks:`` lines of ``body``, split at ``;``, each stripped, empty ones dropped."""
    return tuple(entry.strip() for line in _LOCAL_CHECKS.findall(body) for entry in line.split(";") if entry.strip())


def human_paths(review: str) -> tuple[str, ...]:
    """The paths REVIEW.md (its text ``review``) lists under "Always needs a human", each as written between
    backticks; empty when there is no such heading, which :func:`refusal` takes as every path closed."""
    start: int = review.find(_HUMAN_HEADING)
    if start < 0:
        return ()
    body: str = review[start + len(_HUMAN_HEADING) :]
    end: int = body.find("\n## ")
    return tuple(dict.fromkeys(_BACKTICKED.findall(body if end < 0 else body[:end])))


def closed(path: str, human: tuple[str, ...]) -> bool:
    """Whether a change to ``path`` keeps a pull request out of the lane: under one of :data:`CLOSED_FOLDERS`, one of
    :data:`CLOSED_FILES`, or under REVIEW.md's ``human`` paths (a folder by its trailing ``/``, a file, a pattern; a
    ``**/<name>`` pattern matches ``<name>`` at the root too), case aside."""
    name: str = path.casefold()
    if name.startswith(CLOSED_FOLDERS) or name in CLOSED_FILES:
        return True
    for listed in (entry.casefold() for entry in human):
        if listed.endswith("/"):
            if name.startswith(listed):
                return True
        elif name == listed or fnmatch.fnmatchcase(name, listed) or name == listed.removeprefix("**/"):
            return True
    return False


def refusal(pr: PullRequest, red: frozenset[int], human: tuple[str, ...]) -> str | None:
    """Why ``pr`` may not take the fast lane, given the runs ``red`` on main now and REVIEW.md's ``human`` paths;
    ``None`` when it may (the module's docstring lists the rules)."""
    if pr.from_fork:
        return "it comes from a fork"
    declared: frozenset[int] = declared_fixes(pr.body)
    if not declared:
        return "its body has no `Fixes-main-red: <run id>` line"
    if not declared & red:
        named: str = ", ".join(str(run) for run in sorted(declared))
        now: str = ", ".join(str(run) for run in sorted(red)) or "none"
        return f"its Fixes-main-red line names {named}, and the runs red on main now are {now}"
    ran: tuple[str, ...] = local_checks(pr.body)
    missing: list[str] = [check for check in REQUIRED_CHECKS if not any(check in entry.casefold() for entry in ran)]
    if missing:
        return f"its `Local-checks:` line does not list {', '.join(missing)} (entries separated by `;`)"
    if not any(not any(check in entry.casefold() for check in REQUIRED_CHECKS) for entry in ran):
        return "its `Local-checks:` line names no test beyond ruff, mypy and the unit tests: name the failing test"
    if pr.changed_lines >= MAX_CHANGED_LINES:
        return f"it changes {pr.changed_lines} lines; the lane takes fewer than {MAX_CHANGED_LINES}"
    if len(set(pr.files)) > MAX_FILES:
        return f"it changes {len(set(pr.files))} files; the lane takes at most {MAX_FILES}"
    if not human:
        return "REVIEW.md lists no paths that always need a human, so every path is closed"
    shut: list[str] = [path for path in pr.files if closed(path, human)]
    if shut:
        return f"it changes paths the lane is closed to: {', '.join(shut[:10])}"
    return None


def _sibling(name: str) -> ModuleType:
    """The script ``name`` beside this one, loaded by its path."""
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"{name}.py"))
    if spec is None or spec.loader is None:
        raise ImportError(f"scripts/{name}.py cannot be loaded")
    module: ModuleType = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _gh(arguments: list[str]) -> str:
    done: subprocess.CompletedProcess[str] = subprocess.run(
        ["gh", *arguments], check=False, capture_output=True, text=True
    )
    if done.returncode != 0:
        raise RuntimeError(f"gh {' '.join(arguments)} failed ({done.returncode}): {done.stderr.strip()[:600]}")
    return done.stdout


def pull_request(number: int) -> PullRequest:
    """The pull request ``number`` from GitHub: its body, size and fork from `gh pr view`, every file from the REST
    API page by page, a renamed file by its old name too (a rename must not hide the path it came from)."""
    raw: str = _gh(["pr", "view", str(number), "--json", "body,additions,deletions,isCrossRepository"])
    view: object = json.loads(raw)
    if not isinstance(view, dict):
        raise RuntimeError(f"gh pr view gave no object: {raw[:400]}")
    files: list[str] = [
        line
        for line in _gh(
            [
                "api",
                "--paginate",
                f"repos/{{owner}}/{{repo}}/pulls/{number}/files",
                "--jq",
                ".[] | .filename, (.previous_filename // empty)",
            ]
        ).splitlines()
        if line
    ]
    body: object = view.get("body")
    return PullRequest(
        number=number,
        body=body if isinstance(body, str) else "",
        changed_lines=int(str(view.get("additions") or 0)) + int(str(view.get("deletions") or 0)),
        files=tuple(files),
        from_fork=view.get("isCrossRepository") is not False,
    )


def decide(number: int, review: str) -> str | None:
    """Why the pull request ``number`` may not take the lane now (``None`` when it may), REVIEW.md's text ``review``
    giving the closed paths; reads GitHub."""
    red: frozenset[int] = _sibling("main_macos_green").red_now()
    return refusal(pull_request(number), red, human_paths(review))


def main(argv: list[str]) -> int:
    if len(argv) != 3 or argv[0] != "decide" or not argv[1].isdigit():
        print(__doc__, file=sys.stderr)
        return 2
    try:
        why: str | None = decide(int(argv[1]), Path(argv[2]).read_text())
    except (RuntimeError, OSError, ValueError) as error:
        print(f"the fast lane could not be decided, so the full checks run: {error}", file=sys.stderr)
        print("false")
        return 0
    if why is not None:
        print(f"not the fast lane: {why}", file=sys.stderr)
    else:
        print("the fast lane: the full `checks` job is skipped", file=sys.stderr)
    print("true" if why is None else "false")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
