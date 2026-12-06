"""The quarantine of flaky tests (tests/quarantine.toml, the owner's decision of 2026-12-06).

A quarantined test still runs and its result is still reported, but its failure does not turn its job red: the pytest
suites mark it ``xfail(strict=False)`` (tests/conftest.py), so a failure is an xfail and a pass an xpass; the iPhone
app's test step runs it and leaves its failure out of the job's outcome (``xcresult``, .github/workflows/ios.yml).
Each run lists the quarantined tests that failed, as a summary line and a GitHub warning.

The rules, which this script enforces:

- A test enters only with proof that it is flaky (``add``): a run of a workflow where it failed and a run, or another
  attempt of the same run, at the same commit where it passed. ``add`` reads both from GitHub: the same commit, the
  test named failed in the first, and in the second the job that failed it passed (or, for XCTest, its log says the
  test passed). An XCTest that failed and passed on its retry within one attempt (``-retry-tests-on-failure``) is its
  own proof: both references then name that attempt.
- A test leaves only once it is fixed and passed 20 times in a row (``remove``): the note says where (run ids, or the
  local loop that ran it), and the commit that removes it carries the line ``remove`` prints.
- ``check`` holds the file to its shape (tests/unit/test_quarantine.py runs it on every pull request).

Fixing a quarantined test at its root stays a top item of the lead's TODO: the quarantine keeps main moving, it does
not make the test right.

Usage::

    scripts/quarantine.py check
    scripts/quarantine.py add --kind pytest|xctest --id ID --failed RUN[/ATTEMPT] --passed RUN[/ATTEMPT] --reason TEXT
    scripts/quarantine.py remove --id ID --note "20/20 ... where the passes were seen"
    scripts/quarantine.py xcresult PATH.xcresult

Stdlib only: the iPhone app's test job runs ``xcresult`` with the runner's Python.
"""

import argparse
import importlib.util
import json
import re
import subprocess
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Literal, Protocol

ROOT: Path = Path(__file__).resolve().parents[1]
LIST: Path = ROOT / "tests" / "quarantine.toml"
KINDS: tuple[str, ...] = ("pytest", "xctest")
# The passes in a row a quarantined test needs before it leaves the list.
PASSES_TO_LEAVE: int = 20
_PASSES_NOTE: re.Pattern[str] = re.compile(rf"\b{PASSES_TO_LEAVE}/{PASSES_TO_LEAVE}\b")
_RUN_REF: re.Pattern[str] = re.compile(r"^(\d{5,})(?:/(\d+))?$")
_SHA: re.Pattern[str] = re.compile(r"^[0-9a-f]{40}$")
# A pytest id: a file under tests/ and the test in it, parameters optional. An XCTest id: its class and its method.
_PYTEST_ID: re.Pattern[str] = re.compile(r"^tests/\S+\.py::\S.*$")
_XCTEST_ID: re.Pattern[str] = re.compile(r"^[A-Za-z_]\w*/test\w+$")
# What a log says of a test: pytest's summary lines, and XCTest's "Test Case '-[Bundle.Class testName]' failed".
_PYTEST_FAILED: re.Pattern[str] = re.compile(r"\b(?:FAILED|ERROR) (tests/[^\s\[]+(?:\[[^\]\n]*\])?)(?= - |\s*$)", re.M)
_XCTEST_CASE: re.Pattern[str] = re.compile(r"Test Case '-\[(?:\w+\.)?(\w+) (test\w+)\]' (passed|failed)")
_ESCAPE: re.Pattern[str] = re.compile(r"\x1b\[[0-9;]*m")

Kind = Literal["pytest", "xctest"]


class QuarantineError(Exception):
    """The list or a command's input breaks a rule; the message says which and how to fix it."""


@dataclass(frozen=True)
class Entry:
    """One quarantined test: its id, its kind, why it is flaky, the commit both runs tested, and the run (with its
    attempt when not the first) where it failed and where it passed."""

    id: str
    kind: Kind
    reason: str
    sha: str
    failed_in: str
    passed_in: str


@dataclass(frozen=True)
class RunRef:
    """A run of a workflow and one of its attempts."""

    run_id: int
    attempt: int


def run_ref(text: str) -> RunRef:
    """``RUN`` or ``RUN/ATTEMPT`` as a :class:`RunRef` (the first attempt when none is named)."""
    found: re.Match[str] | None = _RUN_REF.match(text)
    if found is None:
        raise QuarantineError(f"{text!r} is no run reference: write RUN or RUN/ATTEMPT, as 47589211503/2")
    return RunRef(run_id=int(found.group(1)), attempt=int(found.group(2) or 1))


def _kind(value: object, where: str) -> Kind:
    if value == "pytest":
        return "pytest"
    if value == "xctest":
        return "xctest"
    raise QuarantineError(f"{where}: kind is {value!r}, not one of {', '.join(KINDS)}")


def _text(table: dict[str, object], key: str, where: str) -> str:
    value: object = table.get(key)
    if not isinstance(value, str) or not value.strip():
        raise QuarantineError(f"{where}: {key} is missing or empty")
    return value.strip()


def load(text: str) -> tuple[Entry, ...]:
    """The entries of a quarantine list's TOML ``text`` (its ``[[test]]`` tables). Raises :class:`QuarantineError` on a
    table that misses a field, as such an entry cannot be checked."""
    try:
        parsed: dict[str, object] = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise QuarantineError(f"tests/quarantine.toml does not parse: {error}") from error
    tables: object = parsed.get("test", [])
    if not isinstance(tables, list):
        raise QuarantineError("tests/quarantine.toml: `test` must be an array of tables ([[test]])")
    entries: list[Entry] = []
    for number, table in enumerate(tables, 1):
        where: str = f"tests/quarantine.toml, entry {number}"
        if not isinstance(table, dict):
            raise QuarantineError(f"{where}: not a table")
        entries.append(
            Entry(
                id=_text(table, "id", where),
                kind=_kind(table.get("kind"), where),
                reason=_text(table, "reason", where),
                sha=_text(table, "sha", where),
                failed_in=_text(table, "failed_in", where),
                passed_in=_text(table, "passed_in", where),
            )
        )
    return tuple(entries)


def problems(entries: tuple[Entry, ...]) -> list[str]:
    """Each way ``entries`` break the list's rules: an id of the wrong form for its kind, a commit that is no full sha,
    a run reference that does not read, the failure and the pass in the same attempt of a test that is not an XCTest
    (whose retry within one attempt is proof), and an id listed twice."""
    found: list[str] = []
    seen: set[str] = set()
    for entry in entries:
        pattern: re.Pattern[str] = _PYTEST_ID if entry.kind == "pytest" else _XCTEST_ID
        if not pattern.match(entry.id):
            form: str = "tests/<file>.py::<test>" if entry.kind == "pytest" else "<Class>/<testMethod>"
            found.append(f"{entry.id}: a {entry.kind} id is written {form}")
        if not _SHA.match(entry.sha):
            found.append(f"{entry.id}: sha {entry.sha!r} is not a full commit sha")
        try:
            failed: RunRef = run_ref(entry.failed_in)
            passed: RunRef = run_ref(entry.passed_in)
        except QuarantineError as error:
            found.append(f"{entry.id}: {error}")
        else:
            if failed == passed and entry.kind != "xctest":
                found.append(f"{entry.id}: failed_in and passed_in name the same attempt; a pytest test needs a rerun")
        if entry.id in seen:
            found.append(f"{entry.id}: listed twice")
        seen.add(entry.id)
    return found


def pytest_entry(entries: tuple[Entry, ...], nodeid: str) -> Entry | None:
    """The pytest entry that quarantines the test ``nodeid``: its own id, or the id of all its parameters."""
    for entry in entries:
        if entry.kind == "pytest" and entry.id in (nodeid, nodeid.split("[", 1)[0]):
            return entry
    return None


def xctest_id(identifier: str) -> str:
    """An XCTest node's identifier as the list writes it, ``Class/testMethod``: ``DotNextUITests/ChatUITests/
    testX()``, ``ChatUITests/testX()`` and ``ChatUITests.testX`` all give ``ChatUITests/testX``."""
    bare: str = identifier.strip().removesuffix("()")
    parts: list[str] = [part for part in re.split(r"[/.]", bare) if part]
    return "/".join(parts[-2:])


def pytest_failures(log: str) -> frozenset[str]:
    """The tests a pytest log names failed or errored (its summary lines), colours removed."""
    return frozenset(_PYTEST_FAILED.findall(_ESCAPE.sub("", log)))


def xctest_outcomes(log: str) -> dict[str, str]:
    """Each XCTest a log names and how it ended last (``passed`` or ``failed``): a test that failed and passed on its
    retry ends ``passed``."""
    ended: dict[str, str] = {}
    for found in _XCTEST_CASE.finditer(_ESCAPE.sub("", log)):
        ended[f"{found.group(1)}/{found.group(2)}"] = found.group(3)
    return ended


def xctest_failures(log: str) -> frozenset[str]:
    """The XCTests a log names whose last try failed: what failed the job."""
    return frozenset(test for test, ended in xctest_outcomes(log).items() if ended == "failed")


def named_failed(kind: Kind, test_id: str, log: str) -> bool:
    """Whether ``log`` names the test ``test_id`` failed: a pytest id (or one of its parameters), or an XCTest that
    failed in any try."""
    if kind == "pytest":
        return any(found in (test_id,) or found.split("[", 1)[0] == test_id for found in pytest_failures(log))
    return any(
        f"{found.group(1)}/{found.group(2)}" == test_id and found.group(3) == "failed"
        for found in _XCTEST_CASE.finditer(_ESCAPE.sub("", log))
    )


def split_failures(failed: frozenset[str], entries: tuple[Entry, ...]) -> tuple[list[str], list[str]]:
    """``failed`` XCTests (``Class/testMethod``) split into the quarantined ones and the others, each sorted."""
    listed: frozenset[str] = frozenset(entry.id for entry in entries if entry.kind == "xctest")
    return sorted(failed & listed), sorted(failed - listed)


def entry_toml(entry: Entry) -> str:
    """``entry`` as a ``[[test]]`` table to append to the list."""
    return (
        f"\n[[test]]\nid = {json.dumps(entry.id)}\nkind = {json.dumps(entry.kind)}\n"
        f"reason = {json.dumps(entry.reason)}\nsha = {json.dumps(entry.sha)}\n"
        f"failed_in = {json.dumps(entry.failed_in)}\npassed_in = {json.dumps(entry.passed_in)}\n"
    )


def without_entry(text: str, test_id: str) -> str:
    """The list's ``text`` without the ``[[test]]`` table whose id is ``test_id`` (its comment lines above it go too);
    raises when no table has that id."""
    blocks: list[str] = re.split(r"(?m)^(?=(?:#[^\n]*\n)*\[\[test\]\]\s*$)", text)
    kept: list[str] = [
        block for block in blocks if not re.search(rf"(?m)^id = {re.escape(json.dumps(test_id))}$", block)
    ]
    if len(kept) == len(blocks):
        raise QuarantineError(f"{test_id} is not in tests/quarantine.toml")
    return "".join(kept).rstrip("\n") + "\n"


def removal_line(test_id: str, note: str) -> str:
    """The line the commit that takes ``test_id`` out of the quarantine carries; raises unless ``note`` says the test
    passed :data:`PASSES_TO_LEAVE` times in a row (``20/20``) and where."""
    if not _PASSES_NOTE.search(note) or len(note.split()) < 3:
        raise QuarantineError(
            f"a test leaves the quarantine after it is fixed and passes {PASSES_TO_LEAVE} times in a row: the note "
            f"says {PASSES_TO_LEAVE}/{PASSES_TO_LEAVE} and where (run ids, or the local loop), e.g. "
            f'"{PASSES_TO_LEAVE}/{PASSES_TO_LEAVE} in a local loop of pytest --count {PASSES_TO_LEAVE}, after #1850"'
        )
    return f"Quarantine-removed: {test_id}, {note.strip()}"


@dataclass(frozen=True)
class Attempt:
    """One attempt of a run: its commit and each job's name, conclusion and log (read only for the jobs asked)."""

    sha: str
    conclusions: dict[str, str]
    logs: dict[str, str]


def proof_problem(kind: Kind, test_id: str, failed: Attempt, passed: Attempt, same_attempt: bool) -> str | None:
    """Why ``failed`` and ``passed`` do not prove ``test_id`` flaky (``None`` when they do): both attempts tested one
    commit; a job of ``failed`` names the test failed; and in ``passed`` that job passed, or (an XCTest) its log ends
    the test ``passed``. ``same_attempt`` (an XCTest's retry within one attempt) needs the log to show both."""
    if failed.sha != passed.sha:
        return f"the runs tested different commits ({failed.sha[:12]} and {passed.sha[:12]}): rerun the same commit"
    jobs: list[str] = [job for job, log in failed.logs.items() if named_failed(kind, test_id, log)]
    if not jobs:
        return f"no failed job of the first run names {test_id} failed"
    for job in jobs:
        if kind == "xctest" and xctest_outcomes(passed.logs.get(job, "")).get(test_id) == "passed":
            return None
        if not same_attempt and passed.conclusions.get(job) == "success":
            return None
    return f"{test_id} is not seen passing in the second run: its job ({', '.join(jobs)}) did not pass there"


def _gh(arguments: list[str]) -> str:
    done: subprocess.CompletedProcess[str] = subprocess.run(
        ["gh", *arguments], check=False, capture_output=True, text=True
    )
    if done.returncode != 0:
        raise QuarantineError(f"gh {' '.join(arguments)} failed ({done.returncode}): {done.stderr.strip()[:600]}")
    return done.stdout


def _attempt(ref: RunRef, read_logs: Literal["failed", "all"]) -> Attempt:
    """The attempt ``ref`` from GitHub, with the logs of its failed jobs (``failed``) or of every job that ended
    (``all``)."""
    run: object = json.loads(_gh(["api", f"repos/{{owner}}/{{repo}}/actions/runs/{ref.run_id}"]))
    listed: object = json.loads(
        _gh(["api", f"repos/{{owner}}/{{repo}}/actions/runs/{ref.run_id}/attempts/{ref.attempt}/jobs?per_page=100"])
    )
    if not isinstance(run, dict) or not isinstance(listed, dict) or not isinstance(listed.get("jobs"), list):
        raise QuarantineError(f"run {ref.run_id} attempt {ref.attempt} came back in no form this reads")
    conclusions: dict[str, str] = {}
    logs: dict[str, str] = {}
    for job in listed["jobs"]:
        if not isinstance(job, dict):
            continue
        name: str = str(job.get("name"))
        conclusion: str = str(job.get("conclusion") or "")
        conclusions[name] = conclusion
        if conclusion == "failure" or (read_logs == "all" and conclusion == "success"):
            logs[name] = _gh(
                ["api", "--allow-escape-sequences", f"repos/{{owner}}/{{repo}}/actions/jobs/{job['id']}/logs"]
            )
    return Attempt(sha=str(run.get("head_sha", "")), conclusions=conclusions, logs=logs)


def add(kind: Kind, test_id: str, failed_in: str, passed_in: str, reason: str) -> Entry:
    """Prove ``test_id`` flaky from GitHub (:func:`proof_problem`) and append it to the list; the entry added."""
    entries: tuple[Entry, ...] = load(LIST.read_text())
    if any(entry.id == test_id for entry in entries):
        raise QuarantineError(f"{test_id} is already quarantined")
    failed_ref: RunRef = run_ref(failed_in)
    passed_ref: RunRef = run_ref(passed_in)
    same: bool = failed_ref == passed_ref
    if same and kind != "xctest":
        raise QuarantineError("a pytest test needs a rerun: name the attempt or run where it passed")
    failed: Attempt = _attempt(failed_ref, "failed")
    passed: Attempt = failed if same else _attempt(passed_ref, "all" if kind == "xctest" else "failed")
    problem: str | None = proof_problem(kind, test_id, failed, passed, same)
    if problem is not None:
        raise QuarantineError(f"{test_id} is not proven flaky: {problem}")
    entry: Entry = Entry(test_id, kind, reason, failed.sha, failed_in, passed_in)
    found: list[str] = problems((*entries, entry))
    if found:
        raise QuarantineError("; ".join(found))
    with LIST.open("a") as listing:
        listing.write(entry_toml(entry))
    return entry


def _xcresult_failures(path: str) -> tuple[frozenset[str], bool]:
    """The test cases a result bundle says failed (``Class/testMethod``), and whether something failed that no failed
    test case explains (the runner broke before or between tests), read with ``xcresulttool``."""
    spec = importlib.util.spec_from_file_location(
        "passed_on_retry", ROOT / "ios" / "Next" / "scripts" / "passed_on_retry.py"
    )
    if spec is None or spec.loader is None:
        raise QuarantineError("ios/Next/scripts/passed_on_retry.py cannot be loaded")
    tree: ModuleType = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tree)
    out: str = subprocess.run(
        ["xcrun", "xcresulttool", "get", "test-results", "tests", "--path", path],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    nodes: list[object] = json.loads(out)["testNodes"]
    failed: set[str] = set()
    unexplained: bool = False
    for raw in nodes:
        if not isinstance(raw, dict):
            continue
        cases, broken = failed_cases(tree.parse(raw))
        failed |= cases
        unexplained = unexplained or broken
    return frozenset(failed), unexplained


class Node(Protocol):
    """What :func:`failed_cases` reads of a node of ``xcresulttool get test-results tests``
    (ios/Next/scripts/passed_on_retry.py's ``TestNode``)."""

    node_type: str
    result: str
    identifier: str
    children: "tuple[Node, ...]"


def failed_cases(node: "Node") -> tuple[frozenset[str], bool]:
    """The failed test cases under ``node`` (``Class/testMethod``), and whether a failed node above the test cases
    (a plan, a bundle, a suite) holds no failed test case: a failure no quarantined test can explain."""
    if node.node_type == "Test Case":
        return (frozenset({xctest_id(node.identifier)}) if node.result == "Failed" else frozenset()), False
    cases: set[str] = set()
    broken: bool = False
    for child in node.children:
        if child.node_type in ("Repetition", "Failure Message", "Source Code Reference", "Attachment"):
            continue
        found, child_broken = failed_cases(child)
        cases |= found
        broken = broken or child_broken
    if node.result == "Failed" and not cases:
        broken = True
    return frozenset(cases), broken


def xcresult(path: str) -> int:
    """The outcome of an iPhone test step whose xcodebuild failed: 0 when every failed test is quarantined (each named
    in a warning and the step's summary), 1 when a test that is not failed, or something failed that no test case
    explains (each named)."""
    failed, broken = _xcresult_failures(path)
    quarantined, others = split_failures(failed, load(LIST.read_text()))
    for test in quarantined:
        print(
            f"::warning title=quarantined::{test} failed; it is quarantined (tests/quarantine.toml), so the job passes"
        )
    for test in others:
        print(f"failed: {test} (not quarantined)")
    if broken:
        print("a failure no test case explains (the test runner broke): the job fails")
    if not failed and not broken:
        print("xcodebuild failed but the result names no failed test: the job fails")
    return 0 if failed and not others and not broken else 1


def main(argv: list[str]) -> int:
    parser: argparse.ArgumentParser = argparse.ArgumentParser(prog="quarantine.py", description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check")
    adding = commands.add_parser("add")
    adding.add_argument("--kind", required=True, choices=KINDS)
    adding.add_argument("--id", required=True)
    adding.add_argument("--failed", required=True)
    adding.add_argument("--passed", required=True)
    adding.add_argument("--reason", required=True)
    removing = commands.add_parser("remove")
    removing.add_argument("--id", required=True)
    removing.add_argument("--note", required=True)
    reading = commands.add_parser("xcresult")
    reading.add_argument("path")
    args: argparse.Namespace = parser.parse_args(argv)
    try:
        if args.command == "check":
            found: list[str] = problems(load(LIST.read_text()))
            for problem in found:
                print(problem, file=sys.stderr)
            return 1 if found else 0
        if args.command == "add":
            entry: Entry = add(_kind(args.kind, "--kind"), args.id, args.failed, args.passed, args.reason)
            print(f"quarantined {entry.id} (failed in {entry.failed_in}, passed in {entry.passed_in} at {entry.sha})")
            return 0
        if args.command == "remove":
            line: str = removal_line(args.id, args.note)
            LIST.write_text(without_entry(LIST.read_text(), args.id))
            print(f"removed {args.id}; put this line in the commit's body:\n{line}")
            return 0
        return xcresult(args.path)
    except QuarantineError as error:
        print(f"quarantine: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
