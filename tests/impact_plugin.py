"""What each test file runs and reads, recorded for the gate's test selection (scripts/test_impact.py).

tests/conftest.py registers :class:`ImpactRecorder` when ``DOT_IMPACT_OUT`` names a folder: the gate's full run on
main does so, and the pull requests' runs read the map it leaves to run only the test files a change can reach. For
each test file, from the setup of its first test to the start of the next file's, it records:

- ``code``: the repository's Python files whose code started (``sys.monitoring``'s PY_START: a function, a generator,
  a class body or a module imported then), in any thread of the process, so the served daemon's threads count;
- ``reads``: the repository's files opened (the ``open`` audit event: the web UI's files, fixtures, schemas, records);
- ``lists``: the repository's folders listed (``os.listdir``, ``os.scandir``, ``glob.glob``), so a file added to one
  reaches the tests that read the folder;
- ``children``: whether it started a Python process or ``dotx`` (whose code this process cannot see), and whether it
  started ``git`` in the repository (which reads files no audit event names);
- ``seconds``: the time its tests took, to deal the selected files to shards.

A file read outside every test (a module's import, a session's fixture, the collection) goes to the run's own
``global_reads``: a change to one runs every test. Code that started outside every test is the modules' imports and is
not recorded: the selection adds a changed module's static importers for that (scripts/test_impact.py).

Each process (each xdist worker) writes its own JSON file into the folder at the end of the session, one that ran no
test too, so that a shard's missing record means a shard that broke; the gate merges them (``scripts/test_impact.py
merge``). Nothing is recorded, and nothing is slowed, when ``DOT_IMPACT_OUT`` is unset.
"""

import json
import os
import sys
import time
from collections.abc import Generator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import CodeType

import pytest

# sys.monitoring's tool ids 0-2 and 5 are named (debugger, coverage, profiler, optimizer); 3 is free.
_TOOL_ID: int = 3
_LIST_EVENTS: frozenset[str] = frozenset({"os.listdir", "os.scandir", "glob.glob", "glob.glob/2"})


@dataclass
class FileRecord:
    """What one test file ran and read, as repository paths."""

    code: set[str] = field(default_factory=set)
    reads: set[str] = field(default_factory=set)
    lists: set[str] = field(default_factory=set)
    python_child: bool = False
    git_child: bool = False
    seconds: float = 0.0


class ImpactRecorder:
    """The pytest plugin that records :class:`FileRecord` per test file and writes them at the session's end."""

    def __init__(self, root: Path, out: Path) -> None:
        self._root: str = str(root.resolve())
        self._prefix: str = self._root + os.sep
        self._skipped: tuple[str, ...] = tuple(
            self._prefix + name + os.sep for name in (".venv", ".git", ".ci", "node_modules", ".mypy_cache")
        )
        self._out: Path = out
        self._records: dict[str, FileRecord] = {}
        self._global_reads: set[str] = set()
        self._current: FileRecord | None = None
        self._current_file: str | None = None
        self._relative: dict[str, str | None] = {}
        sys.monitoring.use_tool_id(_TOOL_ID, "dot-impact")
        sys.monitoring.register_callback(_TOOL_ID, sys.monitoring.events.PY_START, self._started)
        sys.monitoring.set_events(_TOOL_ID, sys.monitoring.events.PY_START)
        sys.addaudithook(self._audit)

    def _repo_path(self, path: str) -> str | None:
        """``path`` relative to the repository, or None outside it (or under a folder no test's change can be)."""
        if path in self._relative:
            return self._relative[path]
        absolute: str = path if os.path.isabs(path) else os.path.abspath(path)
        found: str | None = None
        if (
            absolute.startswith(self._prefix)
            and not absolute.startswith(self._skipped)
            and f"{os.sep}__pycache__{os.sep}" not in absolute
        ):
            found = absolute[len(self._prefix) :]
        self._relative[path] = found
        return found

    def _started(self, code: CodeType, _offset: int) -> object:
        record: FileRecord | None = self._current
        # A frozen module's or a compiled string's code is named ``<frozen os>``, ``<string>``: never a file.
        if record is not None and code.co_filename.startswith(os.sep):
            found: str | None = self._repo_path(code.co_filename)
            if found is not None:
                record.code.add(found)
        return sys.monitoring.DISABLE

    def _audit(self, event: str, args: tuple[object, ...]) -> None:
        if event == "open":
            self._opened(args[0])
        elif event in _LIST_EVENTS:
            self._listed(args[0])
        elif event == "subprocess.Popen":
            self._spawned(args[0], args[1], args[2])

    def _text_path(self, raw: object) -> str | None:
        if isinstance(raw, str):
            return raw
        if isinstance(raw, bytes):
            return raw.decode(errors="replace")
        if isinstance(raw, os.PathLike):
            spelled: object = raw.__fspath__()
            if isinstance(spelled, bytes):
                return spelled.decode(errors="replace")
            return spelled if isinstance(spelled, str) else None
        return None

    def _opened(self, raw: object) -> None:
        text: str | None = self._text_path(raw)
        if text is None:
            return
        found: str | None = self._repo_path(text)
        if found is None:
            return
        if self._current is None:
            self._global_reads.add(found)
        else:
            self._current.reads.add(found)

    def _listed(self, raw: object) -> None:
        record: FileRecord | None = self._current
        text: str | None = self._text_path(raw) if raw is not None else "."
        if record is None or text is None:
            return
        if any(mark in text for mark in "*?["):
            text = os.path.dirname(text.split("*", 1)[0].split("?", 1)[0].split("[", 1)[0]) or "."
        found: str | None = self._repo_path(text.rstrip(os.sep) or os.sep)
        if found is not None:
            record.lists.add(found)
        elif os.path.abspath(text) == self._root:
            record.lists.add(".")

    def _spawned(self, executable: object, argv: object, cwd: object) -> None:
        record: FileRecord | None = self._current
        if record is None:
            return
        words: list[str] = []
        if isinstance(argv, Sequence) and not isinstance(argv, (str, bytes)):
            words = [w for w in (self._text_path(item) for item in argv) if w is not None]
        elif (one := self._text_path(argv)) is not None:
            words = one.split()
        program: str = os.path.basename(self._text_path(executable) or (words[0] if words else ""))
        if program.startswith("python") or program == "dotx" or os.path.realpath(program) == sys.executable:
            record.python_child = True
        if words and os.path.basename(words[0]).startswith("python"):
            record.python_child = True
        if program == "git" or (words and os.path.basename(words[0]) == "git"):
            directory: str = self._text_path(cwd) or os.getcwd()
            if os.path.abspath(directory) == self._root or self._repo_path(directory) is not None:
                record.git_child = True

    @pytest.hookimpl(wrapper=True)
    def pytest_runtest_protocol(self, item: pytest.Item, nextitem: pytest.Item | None) -> Generator[None, object]:
        file: str = item.nodeid.split("::", 1)[0]
        if file != self._current_file:
            self._current_file = file
            self._current = self._records.setdefault(file, FileRecord())
            sys.monitoring.restart_events()
        record: FileRecord = self._records[file]
        started: float = time.monotonic()
        try:
            return (yield)
        finally:
            record.seconds += time.monotonic() - started

    def pytest_sessionfinish(self, session: pytest.Session) -> None:
        sys.monitoring.set_events(_TOOL_ID, 0)
        self._current = None
        worker: str = os.environ.get("PYTEST_XDIST_WORKER", "main")
        payload: dict[str, object] = {
            "global_reads": sorted(self._global_reads),
            "tests": {
                name: {
                    "code": sorted(record.code),
                    "reads": sorted(record.reads),
                    "lists": sorted(record.lists),
                    "python_child": record.python_child,
                    "git_child": record.git_child,
                    "seconds": round(record.seconds, 3),
                }
                for name, record in sorted(self._records.items())
            },
        }
        self._out.mkdir(parents=True, exist_ok=True)
        target: Path = self._out / f"{worker}-{os.getpid()}.json"
        target.write_text(json.dumps(payload, indent=None, separators=(",", ":")), encoding="utf-8")
