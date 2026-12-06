"""Which files run the browser parts of the gate (gate.yml), on a pull request and on the push to main that merges one.

A release and a run by hand run every browser part, and browser.yml runs every browser test each night. The push to
main that merges a pull request runs the gate's three parts when a file changed since main's last green gate can affect
what they do, and skips them otherwise: the account has five macOS runners, and a part that cannot see the change would
hold one for nothing. The daemon those tests start imports almost all of the package, so a change under
``src/dotagent`` runs them, except the command line and the modules the tests never import. A unit test, a smoke test
that is not one of theirs, the desktop shell and prose do not.

A pull request runs, besides, only the parts its own files can affect (the owner's decision of 2026-12-06: three reds
of main on 2026-12-05 came from browser tests no pull request ran): the gate's three parts, and the browser files that
otherwise ran only at night, dealt to :data:`REST_SHARDS` parts of their own (``rest 1`` ...) by the seconds
``.github/browser_times.json`` records, as browser.yml deals its shards (scripts/browser_shards.py). A file every
browser test reaches (the package, the locks, a helper of the smoke tests, the workflows) runs the gate's three parts,
and a changed test file of one of them its part. A rest part runs only for the tests it holds that a change can be
traced to (:func:`covered_rest_tests`): a changed test file of its own, or a file of the web UI such a test names
(``sidebar.js``, ``app.css``) or that :data:`_COVERS` ties to it; the night's run of the whole suite tests the rest
(the lead's trim of 2026-12-06: every rest part on every change to the package was about 56 % of the cost, about
1,700 macOS minutes over the 30 pull requests merged on 2026-12-05).

The whole suite (browser.yml) runs every smoke test marked browser, whatever its file's name: ``suite`` as the
argument asks whether the paths can affect it (gate.yml's ``browser-suite`` starts it again on main when its last run
there failed).

- no argument: reads the changed paths on stdin, one per line, and prints ``true`` or ``false``: whether a push to main
  runs the gate's three parts.
- ``suite``: the same for the whole suite.
- ``parts TIMES``: reads a pull request's changed paths and prints two lines for ``$GITHUB_OUTPUT``,
  ``gate_parts=<JSON list of part names>`` and ``rest_shards=<JSON list of shard numbers>``.
- ``rest SHARD TIMES``: reads ``pytest --collect-only -q`` on stdin and prints the files of the part ``rest SHARD``.

It is stdlib only, so the job that asks it needs no ``uv sync``.
"""

import importlib.util
import json
import re
import sys
from pathlib import Path
from types import ModuleType

# The locks and the workflows that decide what the browser parts install and run. A change to the path check itself
# runs the parts too, so the run of that change still shows them.
_ALWAYS: frozenset[str] = frozenset(
    {
        "pyproject.toml",
        "uv.lock",
        "package.json",
        "package-lock.json",
        ".github/workflows/gate.yml",
        ".github/workflows/browser.yml",
        ".github/workflows/release.yml",
        "scripts/browser_ci.py",
    }
)

# Modules the daemon and the browser tests do not import. tests/unit/test_browser_ci.py fails the day one of them
# joins that import path, and a new module is not listed here, so it runs the parts.
_NOT_IMPORTED: frozenset[str] = frozenset(
    {
        "src/dotagent/__main__.py",
        "src/dotagent/core/heap.py",
        "src/dotagent/daemon_failure.py",
        "src/dotagent/restart_when_idle.py",
        "src/dotagent/watchdog.py",
        "src/dotagent/evals/audit.py",
        "src/dotagent/evals/drafts.py",
        "src/dotagent/evals/scoring.py",
        "src/dotagent/evals/speed.py",
        "src/dotagent/evals/tool_cases.py",
        "src/dotagent/evals/toolcalls.py",
        "src/dotagent/evals/toolcalls_play.py",
    }
)

# What deals the whole suite's files to browser.yml's shards, which the gate's parts never read: a fix of it starts the
# suite again on main, not the parts.
_SUITE_ONLY: frozenset[str] = frozenset({"scripts/browser_shards.py", ".github/browser_times.json"})

# The files the parts run besides the globs, and the one they import (test_browser.py) without running it whole.
_NAMED_TESTS: frozenset[str] = frozenset(
    {
        "tests/smoke/test_secret_fields.py",
        "tests/smoke/test_page_guards.py",
        "tests/smoke/test_face.py",
    }
)

_BROWSER_TEST: re.Pattern[str] = re.compile(r"tests/smoke/test_browser(_.*)?\.py\Z")
_PHONE_TEST: re.Pattern[str] = re.compile(r"tests/smoke/test_phone(_.*)?\.py\Z")


def _command_line(path: str) -> bool:
    """Whether ``path`` is the command line, which the pages do not import: the daemon serves them."""
    name: str = path.removeprefix("src/dotagent/")
    return name == "cli.py" or (name.startswith("cli_") and "/" not in name and name.endswith(".py"))


def affects_browser_tests(path: str) -> bool:
    """Whether a change to ``path`` can change what a browser part of the gate runs or what it sees."""
    if path in _ALWAYS or path.startswith(".github/actions/"):
        return True
    if path == "tests/conftest.py":
        return True
    if path.startswith("src/dotagent/"):
        return path not in _NOT_IMPORTED and not _command_line(path)
    if path.startswith("tests/smoke/"):
        name: str = path.rsplit("/", 1)[-1]
        # A helper beside the tests has no mark of its own; a new one would be missed by a list.
        if not name.startswith("test_"):
            return True
        return (
            path in _NAMED_TESTS or _BROWSER_TEST.fullmatch(path) is not None or _PHONE_TEST.fullmatch(path) is not None
        )
    return False


def runs_browser_tests(paths: list[str]) -> bool:
    """Whether a pull request changing ``paths`` runs the browser parts: when one of them can affect those tests."""
    return any(affects_browser_tests(path) for path in paths)


def affects_browser_suite(path: str) -> bool:
    """Whether a change to ``path`` can change what the whole browser suite runs or sees: what affects the gate's parts,
    any file of the smoke tests, as a test of any name there may be marked browser, and what deals the shards."""
    return affects_browser_tests(path) or path.startswith("tests/smoke/") or path in _SUITE_ONLY


def runs_browser_suite(paths: list[str]) -> bool:
    """Whether a push changing ``paths`` can mend a failed run of the whole suite: when one of them can affect it."""
    return any(affects_browser_suite(path) for path in paths)


def _sibling(name: str) -> ModuleType:
    """The script ``name`` beside this one, loaded by its path, as this one is run by its path and tests load it so."""
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"{name}.py"))
    if spec is None or spec.loader is None:
        raise ImportError(f"scripts/{name}.py cannot be loaded")
    module: ModuleType = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


browser_shards: ModuleType = _sibling("browser_shards")

# The gate's browser parts, in gate.yml's order; tests/unit/test_browser_ci.py holds :func:`gate_part_of` to the files
# gate.yml's matrix gives each.
GATE_PARTS: tuple[str, ...] = ("pages", "phone 1", "phone 2")
# The parts a pull request deals the browser files the gate's parts do not hold to (``rest 1`` ...): 4,448 seconds of
# tests in .github/browser_times.json of 2026-12-06, about 25 minutes a part.
REST_SHARDS: int = 3
_PHONE_1: frozenset[str] = frozenset(
    {
        "tests/smoke/test_phone_all_pages.py",
        "tests/smoke/test_phone_screens.py",
        "tests/smoke/test_phone_reach.py",
        "tests/smoke/test_phone_rows.py",
        "tests/smoke/test_phone_lists.py",
        "tests/smoke/test_phone_pages.py",
        "tests/smoke/test_browser_data.py",
        "tests/smoke/test_phone_type.py",
        "tests/smoke/test_phone_fit.py",
        "tests/smoke/test_phone_back.py",
    }
)
_PHONE_2: frozenset[str] = frozenset({"tests/smoke/test_browser_attach.py", "tests/smoke/test_secret_fields.py"})
_PAGES: frozenset[str] = frozenset({"tests/smoke/test_page_guards.py", "tests/smoke/test_face.py"})
_GATE_BROWSER_FILE: re.Pattern[str] = re.compile(r"tests/smoke/test_browser_[^/]*\.py\Z")
_GATE_PHONE_FILE: re.Pattern[str] = re.compile(r"tests/smoke/test_phone_[^/]*\.py\Z")
# What a smoke test file holds when some of its tests are browser tests, as a mark of the module or of a test.
BROWSER_MARK: str = "pytest.mark.browser"
# The web UI: a rest test that names one of its files by its name is traced to a change of that file.
_WEB_UI: str = "src/dotagent/server/static/"
# Ties a test's text does not show: a source file and the rest tests a change to it broke. #1803 changed the sidebar's
# reads (sidebar.js; state.js keeps what they read) and broke two tests of test_reconnect.py, which only the night ran.
_COVERS: dict[str, frozenset[str]] = {
    "src/dotagent/server/static/js/sidebar.js": frozenset({"tests/smoke/test_reconnect.py"}),
    "src/dotagent/server/static/js/state.js": frozenset({"tests/smoke/test_reconnect.py"}),
}


def gate_part_of(path: str) -> str | None:
    """The gate's browser part that runs the test file ``path``, or ``None`` when no part of the gate runs it."""
    if path in _PHONE_1:
        return "phone 1"
    if path in _PHONE_2 or _GATE_PHONE_FILE.fullmatch(path) is not None:
        return "phone 2"
    if path in _PAGES or _GATE_BROWSER_FILE.fullmatch(path) is not None:
        return "pages"
    return None


def _reaches_every_part(path: str) -> bool:
    """Whether ``path`` can change what every browser part runs or sees: what affects the gate's parts but is no test
    file of one of them (the package, the locks, the workflows, a helper, test_browser.py the parts import)."""
    return affects_browser_tests(path) and gate_part_of(path) is None


def chosen_gate_parts(paths: list[str]) -> list[str]:
    """The gate's parts a pull request changing ``paths`` runs: every part when a path reaches them all, else the parts
    holding a changed test file of theirs, in gate.yml's order."""
    if any(_reaches_every_part(path) for path in paths):
        return list(GATE_PARTS)
    held: set[str | None] = {gate_part_of(path) for path in paths}
    return [part for part in GATE_PARTS if part in held]


def rest_times(times: dict[str, float]) -> dict[str, float]:
    """The recorded seconds of the browser files no part of the gate runs."""
    return {path: seconds for path, seconds in times.items() if gate_part_of(path) is None}


def rest_shard_of(path: str, times: dict[str, float]) -> int:
    """The rest part (from 1) that runs the browser file ``path``, dealt as scripts/browser_shards.py deals."""
    remaining: dict[str, float] = rest_times(times)
    dealt: dict[str, int] = browser_shards.deal(remaining, REST_SHARDS)
    shard: int = dealt.get(path, browser_shards.shard_of_new_file(path, REST_SHARDS))
    return shard


def chosen_rest_shards(paths: list[str], rest_tests: dict[str, str], times: dict[str, float]) -> list[int]:
    """The rest parts a pull request changing ``paths`` runs: those holding a test of ``rest_tests`` (each browser test
    file no gate part runs, by its text) that a changed path is traced to (:func:`covered_rest_tests`)."""
    held: set[int] = {rest_shard_of(test, times) for path in paths for test in covered_rest_tests(path, rest_tests)}
    return sorted(held)


def covered_rest_tests(path: str, rest_tests: dict[str, str]) -> frozenset[str]:
    """The tests of ``rest_tests`` (each browser test file no gate part runs, by its text) a change to ``path`` is
    traced to: the file itself, those that name a file of the web UI by its name (``sidebar.js``, not
    ``en-sidebar.js``), and those :data:`_COVERS` ties to it. A change to the package, a lock, a helper or a workflow
    is traced to none here: the gate's parts and the night's whole suite test it."""
    if path in rest_tests:
        return frozenset({path})
    tied: frozenset[str] = _COVERS.get(path, frozenset()) & frozenset(rest_tests)
    if not path.startswith(_WEB_UI):
        return tied
    name: re.Pattern[str] = re.compile(rf"(?<![\w.-]){re.escape(path.rsplit('/', 1)[-1])}\b")
    named: frozenset[str] = frozenset(test for test, text in rest_tests.items() if name.search(text) is not None)
    return tied | named


def rest_files(times: dict[str, float], collected: list[str], shard: int) -> list[str]:
    """The sorted files of ``collected`` (browser test files) that the rest part ``shard`` runs."""
    remaining: list[str] = [path for path in collected if gate_part_of(path) is None]
    chosen: list[str] = browser_shards.files_of_shard(rest_times(times), remaining, shard, REST_SHARDS)
    return chosen


def _rest_tests() -> dict[str, str]:
    """Each smoke test file of the checkout with a browser test that no gate part runs, by its text."""
    texts: dict[str, str] = {
        path.as_posix(): path.read_text(encoding="utf-8") for path in Path("tests/smoke").glob("test_*.py")
    }
    return {path: text for path, text in texts.items() if BROWSER_MARK in text and gate_part_of(path) is None}


def _changed_paths() -> list[str]:
    return [line for line in sys.stdin.read().splitlines() if line.strip()]


def main(arguments: list[str]) -> None:
    usage: str = (
        "usage: browser_ci.py [suite] < changed-paths | parts TIMES < changed-paths | rest SHARD TIMES < collected"
    )
    if len(arguments) == 2 and arguments[0] == "parts":
        paths: list[str] = _changed_paths()
        times: dict[str, float] = browser_shards.read_times(Path(arguments[1]))
        gate: list[str] = chosen_gate_parts(paths)
        rest: list[int] = chosen_rest_shards(paths, _rest_tests(), times)
        print(f"{len(paths)} files, browser parts: {gate}, rest parts: {rest}", file=sys.stderr)
        sys.stdout.write(f"gate_parts={json.dumps(gate)}\nrest_shards={json.dumps(rest)}\n")
        return
    if len(arguments) == 3 and arguments[0] == "rest":
        shard: int = int(arguments[1])
        collected: list[str] = browser_shards.collected_files(sys.stdin.read())
        chosen: list[str] = rest_files(browser_shards.read_times(Path(arguments[2])), collected, shard)
        if not chosen:
            raise SystemExit(f"rest part {shard} of {REST_SHARDS} has no test file: deal the times again")
        sys.stdout.write("\n".join(chosen) + "\n")
        return
    if arguments not in ([], ["suite"]):
        raise SystemExit(usage)
    changed: list[str] = _changed_paths()
    run: bool = runs_browser_suite(changed) if arguments else runs_browser_tests(changed)
    print(
        f"{len(changed)} files, browser {'suite' if arguments else 'parts'}: {'yes' if run else 'no'}", file=sys.stderr
    )
    sys.stdout.write("true\n" if run else "false\n")


if __name__ == "__main__":
    main(sys.argv[1:])
