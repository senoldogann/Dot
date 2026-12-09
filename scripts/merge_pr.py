"""Merge a pull request whose checks passed, unless `main` moved under the same files since they ran (item 945).

`main` does not require a pull request to be up to date before its merge (item 944): a merge no longer sends every
other open one back to run its checks again. What that costs is two pull requests that each pass alone and break
`main` together. Most such breaks are in a file both changed; this script merges at once when `main` has moved since
the pull request's checks began under none of its files, and otherwise brings the branch up to `main`
(`gh pr update-branch`) and stops, so that the checks run again on what the merge would make. A pull request's checks
are its Linux jobs (item 1886), plus one iPhone compile on one macOS runner when it touches `ios/` (ios.yml, item 3013;
no merge waits for it): what only macOS shows, and a break across files that neither shares, shows after
the merge, in `main`'s own runs of the gate (Linux smoke, the unit tests and the macOS jobs the push's files can
affect; item 2714) and of ios.yml (`engine` and `build`); the browser and iPhone UI suites and the macOS smoke tests
run only at night (item 2723), and no merge waits for them. The issue "main is red on macOS" says so (item 1899).

Markdown no test reads does not count as a shared file (item 1863). Nearly every pull request writes
`roadmap/INDEX.md` and a page under `docs/`, so each merge sent every other pull request back to run its 20 to 30
minutes of checks again. `roadmap/INDEX.md` never counts: the gate's item-records check fails a stale one, and the rows
two pull requests add at the same place conflict, which makes the second unmergeable rather than wrong. Any other
Markdown file counts when a test names it: its file name, quoted, in a file under `tests/` of `main` or of the pull
request's head (`tests/unit/test_css_tokens.py` reads `docs/daemon.md` as `"daemon.md"`), so a test added tomorrow
counts without a list to keep. The items' records (`roadmap/<n>.md`, `changes/<n>.md`, which a test may name by number)
and every `SKILL.md` (Dot reads them) always count; neither is a file two pull requests share in practice. A file under
`docs/` that is not Markdown (a schema a test loads) is code. One check reads every file,
`tests/unit/test_own_words.py`, and its names are found within a line: two edits that merge cleanly cannot make a match
neither made but by splitting a name over the line between them, which `main`'s own run catches.

The checks' run is the latest of `gate.yml` for the pull request's head; the commits `main` took since are those its
log, first parent, dates from :data:`MARGIN` before that run was made (a merge's commit is dated when it is merged).
When it was made, not when it began: a run started again (`gh run rerun`) begins anew but checks the same merge of the
pull request into `main` that its first attempt made. And a margin before it: GitHub makes that merge when the push's
event fires and the run some time after, seconds or, with the runners all busy, minutes; a merge into `main` in
between was not checked. The margin errs one way only, toward bringing a branch up to `main` that did not need it.
A head that holds `main` as it is now was checked on all of it, the margin aside: it is merged (item 1078).

A pull request that changes only prose has a run of the gate to wait for too, since the gate starts for every pull
request and its `prose` job skips the heavy work and reports `ci` for a change that is prose alone: it is merged once
that run passed, as any other is.

The pull request has to be one this automation opened. Its opener is read from GitHub and must be the account `gh`
is signed in as. A pull request anyone else opened is left alone, one that only changes docs included: looking like
docs is not a reason to update its branch or to merge it.

Nothing is merged while main's gate is red (item 2100; only the gate blocks since the owner's decision of 2026-12-06):
a red `main` is fixed before anything else is merged. `main`'s state is read as `scripts/main_macos_green.py` reads it
(:func:`main_macos_green.red_now`): its newest commit's run of the gate, and while that is still to come the issue
"main is red on macOS". A red night (ios.yml, browser.yml, smoke-macos.yml) holds no merge, only the owner's deploy
(scripts/main_macos_green.py check); it keeps its own fix item. The one pull request that goes in over a red gate is the
one that says it fixes it, with a line of its body `Fixes-main-red: <run id>` (or the run's link) naming a run that is
red now; one that names an older red, or none, waits. A `main` whose state cannot be read is not merged over either.

A pull request whose gate run skipped its `checks` job (format, lint, types, the unit tests) merges only while it is
prose alone (scripts/prose_ci.py) or still takes the fast lane for a fix of a red main (scripts/fast_lane.py: a run it
names red now, its `Local-checks:` line, fewer than 200 lines, no closed path), both read again here: a lane the gate
granted at the push does not outlive the red it fixed.

The browser tests the pull request can break run on this Mac, right before the merge (item 3040, the owner's decision of
2026-12-09: night-only runs on GitHub let merges break `main` for days, and the Mac is faster). The pull request's head
is checked out in a worktree of this clone, kept beside its git directory so that its environment is made once
(`scripts/browser_local.py prepare` makes sure it has what the tests need: the interface tooling and Playwright's
browsers; one merge at a time), and the test files its changed files can reach run on workers sized to
this Mac, each with a throw-away `DOT_HOME`, `DOT_LOG_DIR` and `DOT_CHROME_DIR`, and `DOT_TAILSCALE` at a path that is
not there (`scripts/browser_affected.py` picks the files: the map of the last full local run says which test files ran
or read each changed file, and with no map a guess that errs toward more; what nothing places runs the whole suite).
The time it took is printed. A pull request whose files no browser test can see (prose, item records, the iPhone app)
skips it. A failing test refuses the merge: nothing is merged and the failed tests are named. The iPhone UI tests are
not part of this: they stay on GitHub, on a pull request that touches `ios/` (ios.yml). `main`'s whole browser suite is
`uv run python scripts/browser_local.py full`, at night.

Usage: uv run python scripts/merge_pr.py <number> <rebase|squash>
Exit 0: merged. Exit 2: brought up to main, run it again once its checks pass. Exit 1: it cannot be merged as it stands.
"""

import fcntl
import importlib.util
import json
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from types import ModuleType

_METHODS: tuple[str, ...] = ("rebase", "squash")
# How long before its run was made the merge a pull request's checks run on may have been made.
MARGIN: timedelta = timedelta(minutes=15)
# The gate's job a pull request that is prose alone, or takes the fast lane, skips.
CHECKS_JOB: str = "checks"
# The folder of the git directory that holds the worktree the browser tests run the pull request's head in.
WORKTREE: str = "browser-tests-worktree"


def _sibling(name: str) -> ModuleType:
    """The script ``name`` beside this one, loaded by its path, as this one is run by its path and tests load it so."""
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"{name}.py"))
    if spec is None or spec.loader is None:
        raise ImportError(f"scripts/{name}.py cannot be loaded")
    module: ModuleType = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


main_macos_green: ModuleType = _sibling("main_macos_green")
fast_lane: ModuleType = _sibling("fast_lane")
prose_ci: ModuleType = _sibling("prose_ci")
browser_local: ModuleType = _sibling("browser_local")


@dataclass(frozen=True)
class GateRun:
    """The latest run of the gate for a pull request's head: its id, when it was made (its first attempt), its status
    and conclusion."""

    run_id: int
    created_at: str
    status: str
    conclusion: str


class MergeRefused(Exception):
    """The pull request cannot be merged as it stands; the message says why and what to do."""


def shared_files(changed: list[str], moved: list[str]) -> list[str]:
    """The files the pull request changes that `main` changed too since its checks began, sorted."""
    return sorted(set(changed) & set(moved))


def asks_the_tests(path: str) -> bool:
    """Whether ``path`` counts only when a test names it: Markdown, but the roadmap's index (which never counts), an
    item's records and a skill (which always do)."""
    name: str = path.rsplit("/", 1)[-1]
    return (
        path.endswith(".md")
        and path != "roadmap/INDEX.md"
        and not path.startswith(("roadmap/", "changes/"))
        and name != "SKILL.md"
    )


def counts(path: str, named_by_a_test: bool) -> bool:
    """Whether ``main`` changing ``path`` under the pull request sends it back to run its checks on main: every file
    but `roadmap/INDEX.md` and Markdown no test names (``named_by_a_test``, read only for :func:`asks_the_tests`)."""
    if path == "roadmap/INDEX.md":
        return False
    return named_by_a_test if asks_the_tests(path) else True


def counted_since(created_at: str, margin: timedelta) -> str:
    """The moment from which `main`'s commits count as unchecked: ``margin`` before the run was made (ISO 8601)."""
    made: datetime = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    return (made - margin).isoformat()


def latest_gate_run(runs: list[GateRun], head: str) -> GateRun:
    """The newest of ``runs`` (newest first, as `gh run list` gives them); raises when there is none for ``head``."""
    if not runs:
        raise MergeRefused(f"no run of the gate for the head {head}: push it, or wait for its run to start")
    return runs[0]


def declared_fixes(body: str) -> frozenset[int]:
    """The runs a pull request's ``body`` says it fixes: each ``Fixes-main-red:`` line's run ids or run links."""
    return fast_lane.declared_fixes(body)


def red_main_refusal(red: frozenset[int], declared: frozenset[int]) -> str | None:
    """Why a pull request may not be merged over main's ``red`` runs, given the runs it ``declared`` it fixes; ``None``
    when main is not red or the pull request names one of the runs that make it red."""
    if not red or red & declared:
        return None
    runs: str = ", ".join(str(run) for run in sorted(red))
    named: str = (
        f" Its Fixes-main-red line names {', '.join(str(run) for run in sorted(declared))}, which is no red run now."
        if declared
        else ""
    )
    return (
        f"main's gate is red (runs {runs}): fix main first, and merge again once it is green.{named} A pull request "
        "that fixes it says so with a line `Fixes-main-red: <run id>` in its body, naming one of those runs"
    )


def skipped_checks_refusal(lane_refusal: str) -> str:
    """Why a pull request whose gate run skipped its `checks` job, and which is not prose alone, may not merge: it no
    longer takes the fast lane, ``lane_refusal`` saying why."""
    return (
        f"the gate's run skipped its `checks` job, and the pull request no longer takes the fast lane ({lane_refusal}) "
        "nor is it prose alone: push again without the `Local-checks:` line, or rerun the gate after the body changed, "
        "so that the full checks run"
    )


def _main_red() -> frozenset[int]:
    """The runs of the gate that make main red now (:func:`main_macos_green.red_now`); a state that cannot be read
    refuses the merge."""
    try:
        red: frozenset[int] = main_macos_green.red_now()
    except RuntimeError as unread:
        raise MergeRefused(f"whether main's gate is red cannot be read: {unread}") from unread
    return red


def _checks_skipped(run: GateRun) -> bool:
    """Whether the gate's ``run`` skipped its `checks` job (:data:`CHECKS_JOB`), read from GitHub."""
    raw: str = _run(["gh", "api", f"repos/{{owner}}/{{repo}}/actions/runs/{run.run_id}/jobs?per_page=100"])
    listed: object = json.loads(raw)
    if not isinstance(listed, dict) or not isinstance(listed.get("jobs"), list):
        raise MergeRefused(f"the jobs of the gate's run {run.run_id} came back as {raw[:400]}")
    found: list[object] = [
        job.get("conclusion") for job in listed["jobs"] if isinstance(job, dict) and job.get("name") == CHECKS_JOB
    ]
    if not found:
        raise MergeRefused(f"the gate's run {run.run_id} has no `{CHECKS_JOB}` job: {raw[:400]}")
    return found[0] == "skipped"


def _lane_refusal(number: int) -> str | None:
    """Why the pull request ``number`` does not take the fast lane now (scripts/fast_lane.py), REVIEW.md read as main
    holds it; GitHub's answer that cannot be read refuses the merge."""
    try:
        return fast_lane.decide(number, _run(["git", "show", "origin/main:REVIEW.md"]))
    except RuntimeError as unread:
        raise MergeRefused(f"whether pull request {number} takes the fast lane cannot be read: {unread}") from unread


def _run(argv: list[str]) -> str:
    done: subprocess.CompletedProcess[str] = subprocess.run(argv, capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise MergeRefused(f"{' '.join(argv)} failed ({done.returncode}): {done.stderr.strip()[:600]}")
    return done.stdout


def _holds(head: str, commit: str) -> bool:
    """Whether ``commit`` is ``head`` or one of its ancestors."""
    argv: list[str] = ["git", "merge-base", "--is-ancestor", commit, head]
    done: subprocess.CompletedProcess[str] = subprocess.run(argv, capture_output=True, text=True, check=False)
    if done.returncode not in (0, 1):
        raise MergeRefused(f"{' '.join(argv)} failed ({done.returncode}): {done.stderr.strip()[:600]}")
    return done.returncode == 0


def _moved_since(run: GateRun) -> list[str]:
    """The files `main`'s commits changed from :data:`MARGIN` before ``run`` was made."""
    argv: list[str] = [
        "git", "log", "--first-parent", f"--since={counted_since(run.created_at, MARGIN)}", "--name-only",
        "--no-renames", "--format=", "origin/main",
    ]  # fmt: skip
    return [line for line in _run(argv).splitlines() if line]


def _named_by_a_test(path: str, head: str) -> bool:
    """Whether a file under `tests/` of `main` or of ``head`` names ``path``'s file name in quotes."""
    name: str = path.rsplit("/", 1)[-1]
    argv: list[str] = [
        "git", "grep", "-q", "-F", "-e", f'"{name}"', "-e", f"'{name}'", "origin/main", head, "--", "tests",
    ]  # fmt: skip
    done: subprocess.CompletedProcess[str] = subprocess.run(argv, capture_output=True, text=True, check=False)
    if done.returncode not in (0, 1):
        raise MergeRefused(f"{' '.join(argv)} failed ({done.returncode}): {done.stderr.strip()[:600]}")
    return done.returncode == 0


def _gate_runs(head: str) -> list[GateRun]:
    raw: str = _run(
        [
            "gh", "run", "list", "--workflow", "gate.yml", "--commit", head, "--event", "pull_request",
            "--json", "databaseId,createdAt,status,conclusion", "--limit", "5",
        ]
    )  # fmt: skip
    loaded: object = json.loads(raw)
    if not isinstance(loaded, list):
        raise MergeRefused(f"gh run list gave no list: {raw[:400]}")
    runs: list[GateRun] = []
    for item in loaded:
        if not isinstance(item, dict) or not isinstance(item.get("databaseId"), int):
            raise MergeRefused(f"gh run list gave a run with no id: {raw[:400]}")
        created: object = item.get("createdAt")
        if not isinstance(created, str) or not created:
            raise MergeRefused(f"gh run list gave a run with no time it was made: {raw[:400]}")
        runs.append(
            GateRun(
                run_id=item["databaseId"],
                created_at=created,
                status=str(item.get("status", "")),
                conclusion=str(item.get("conclusion", "")),
            )
        )
    return runs


def opened_by_us(login: str, expected: str) -> bool:
    """Whether ``login`` is the account this automation acts as (``expected``, whoever `gh` is signed in as).

    An empty login, an empty account, or any other login is not. A pull request that only looks like docs is judged
    the same way: the opener is what matters."""
    return bool(expected) and login.casefold() == expected.casefold()


def _body(raw: str) -> str:
    """The body of a pull request, as `gh pr view --json body` says it; empty when it has none."""
    view: object = json.loads(raw)
    body: object = view.get("body") if isinstance(view, dict) else None
    return body if isinstance(body, str) else ""


def _state_head_author(raw: str) -> tuple[str, str, str]:
    """The state, the head and the opener's login of a pull request, as `gh pr view --json
    headRefOid,state,author` says them. A missing opener is an empty login, which :func:`opened_by_us` refuses."""
    view: object = json.loads(raw)
    if not isinstance(view, dict):
        raise MergeRefused(f"gh pr view gave no object: {raw[:400]}")
    state: object = view.get("state")
    head: object = view.get("headRefOid")
    if not isinstance(state, str) or not isinstance(head, str) or not head:
        raise MergeRefused(f"gh pr view gave no state or head: {raw[:400]}")
    author: object = view.get("author")
    login: object = author.get("login") if isinstance(author, dict) else ""
    return state, head, login if isinstance(login, str) else ""


def _actor() -> str:
    """The login `gh` is signed in as. Empty when it names none, which refuses every pull request."""
    return _run(["gh", "api", "user", "--jq", ".login"]).strip()


def _changed_files(number: int) -> list[str]:
    """Every file the pull request ``number`` changes, read page by page from GitHub's REST API (`gh pr view` gives
    100 at most)."""
    return [
        line
        for line in _run(
            ["gh", "api", "--paginate", f"repos/{{owner}}/{{repo}}/pulls/{number}/files", "--jq", ".[].filename"]
        ).splitlines()
        if line
    ]


def _checkout(head: str) -> Path:
    """The worktree of this clone, kept beside its git directory so that its `.venv` and `node_modules` are made once,
    at ``head`` (detached; whatever else is in it goes). The checkout the owner works in stays as it is."""
    common: Path = Path(_run(["git", "rev-parse", "--git-common-dir"]).strip()).resolve()
    path: Path = common / WORKTREE
    if path.is_dir():
        _run(["git", "-C", str(path), "checkout", "--quiet", "--force", "--detach", head])
        _run(["git", "-C", str(path), "clean", "--quiet", "-fd"])
    else:
        _run(["git", "worktree", "add", "--detach", "--quiet", str(path), head])
    return path


def _browser_check(head: str, changed: list[str]) -> None:
    """Run the browser tests ``changed`` can break, on this Mac, against the pull request's head (item 3040); a failure
    refuses the merge. Merges share the worktree, so each holds an exclusive lock on a file in the git directory from
    the checkout to the end of its tests: a second merge waits instead of swapping the files under the first's run."""
    common: Path = Path(_run(["git", "rev-parse", "--git-common-dir"]).strip()).resolve()
    with (common / f"{WORKTREE}.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            result = browser_local.run_selected(_checkout(head), changed)
        except (browser_local.StepFailed, RuntimeError) as failed:
            raise MergeRefused(f"the browser tests could not run: {failed}") from failed
    if result is None:
        return
    print(browser_local.summary(result))
    if not result.passed:
        raise MergeRefused(
            f"{len(result.failed)} browser tests failed on this Mac at {head[:12]}: " + ", ".join(result.failed[:10])
        )


def merge(number: int, method: str) -> int:
    """Merge the pull request ``number`` by ``method``, or bring it up to main; the script's exit code.

    A pull request opened by anyone but the account this automation acts as is left alone: no update of its branch
    and no merge."""
    view: str = _run(["gh", "pr", "view", str(number), "--json", "headRefOid,state,author,body"])
    state, head, login = _state_head_author(view)
    expected: str = _actor()
    if not opened_by_us(login, expected):
        who: str = login or "an unknown actor"
        account: str = f" ({expected})" if expected else ""
        raise MergeRefused(
            f"pull request {number} was opened by {who}, not by the account this automation acts as{account}: "
            "left alone"
        )
    changed: list[str] = _changed_files(number)
    if state != "OPEN":
        raise MergeRefused(f"pull request {number} is {state}, not open")
    if not changed:
        raise MergeRefused(f"pull request {number} changes no file")
    red: frozenset[int] = _main_red()
    refusal: str | None = red_main_refusal(red, declared_fixes(_body(view)))
    if refusal is not None:
        raise MergeRefused(refusal)
    if red:
        print(f"main's gate is red (runs {', '.join(str(run) for run in sorted(red))}); pull request {number} says "
              "it fixes it")  # fmt: skip
    run: GateRun = latest_gate_run(_gate_runs(head), head)
    if run.status != "completed" or run.conclusion != "success":
        raise MergeRefused(
            f"the gate's run {run.run_id} for {head} is {run.status}/{run.conclusion or 'none'}: merge once it passed"
        )
    _run(["git", "fetch", "--quiet", "origin", "main", head])
    # Prose alone, or a fast-lane fix of a red main, skips the gate's `checks`: either must still hold.
    if _checks_skipped(run) and not prose_ci.prose_only(changed):
        lane: str | None = _lane_refusal(number)
        if lane is not None:
            raise MergeRefused(skipped_checks_refusal(lane))
    # A head brought up to main since (item 1078): its checks ran on main as it is, every file of it.
    moved: list[str] = [] if _holds(head, "origin/main") else _moved_since(run)
    shared: list[str] = [
        path
        for path in shared_files(changed, moved)
        if counts(path, asks_the_tests(path) and _named_by_a_test(path, head))
    ]
    if shared:
        _run(["gh", "pr", "update-branch", str(number)])
        print(f"main changed {', '.join(shared)} since the checks of {head} began: brought up to main; merge again "
              "once its checks pass")  # fmt: skip
        return 2
    _browser_check(head, changed)
    _run(["gh", "pr", "merge", str(number), f"--{method}", "--delete-branch", "--match-head-commit", head])
    print(f"merged pull request {number} at {head} ({method})")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) != 2 or not argv[0].isdigit() or argv[1] not in _METHODS:
        print(__doc__, file=sys.stderr)
        return 1
    try:
        return merge(int(argv[0]), argv[1])
    except MergeRefused as refused:
        print(f"not merged: {refused}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
