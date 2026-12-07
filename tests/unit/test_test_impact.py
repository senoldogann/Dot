"""scripts/test_impact.py: the test files a pull request runs, read from the map of main's full run (item 2740)."""

import importlib.util
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType

_SCRIPT: Path = Path(__file__).resolve().parents[2] / "scripts" / "test_impact.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("test_impact", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module: ModuleType = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


impact = _load()

_NOW: datetime = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
_SOURCES: dict[str, str] = {
    "src/dotagent/core/models.py": "class Row:\n    size: int = 1\n",
    "src/dotagent/core/__init__.py": "from dotagent.core.models import Row\nfrom dotagent.core.kinds import Kind\n",
    "src/dotagent/core/kinds.py": "class Kind:\n    pass\n",
    "src/dotagent/server/kinds_view.py": "from dotagent.core import Kind\n\ndef view() -> Kind:\n    return Kind()\n",
    "src/dotagent/server/routes.py": "from dotagent.core import Row\n\ndef rows() -> list[Row]:\n    return []\n",
    "src/dotagent/tools/shell.py": "from . import helpers\n\ndef run() -> None:\n    helpers.go()\n",
    "src/dotagent/tools/helpers.py": "def go() -> None:\n    pass\n",
    "tests/smoke/phone_stand_ins.py": "MAC = {}\n",
    "tests/smoke/test_phone.py": "from phone_stand_ins import MAC\n",
    "tests/unit/test_routes.py": "from dotagent.server.routes import rows\n",
    "tests/unit/test_shell.py": "from dotagent.tools.shell import run\n",
    "tests/unit/test_records.py": "ROADMAP = 'roadmap'\n",
    "tests/unit/test_fixture.py": "NAME = 'models_response.json'\n",
    "tests/unit/test_kinds_view.py": "from dotagent.server.kinds_view import view\n",
}
_TREE: frozenset[str] = frozenset(
    [*_SOURCES, "ios/App/Chat.swift", "roadmap/1.md", "tests/fixtures/models_response.json", "uv.lock"]
)


def _record(code: list[str], reads: list[str], lists: list[str], seconds: float) -> object:
    return impact.TestRecord(
        code=frozenset(code),
        reads=frozenset(reads),
        lists=frozenset(lists),
        python_child=False,
        git_child=False,
        seconds=seconds,
    )


def _map(made_at: datetime) -> object:
    return impact.ImpactMap(
        commit="a" * 40,
        made_at=made_at,
        tree=_TREE,
        global_reads=frozenset({"src/dotagent/defaults.toml", "tests/unit/test_routes.py"}),
        tests={
            "tests/unit/test_routes.py": _record(["src/dotagent/server/routes.py"], [], [], 2.0),
            "tests/unit/test_shell.py": _record(["src/dotagent/tools/shell.py"], [], [], 2.0),
            "tests/unit/test_records.py": _record([], ["roadmap/1.md"], ["roadmap"], 1.0),
            "tests/unit/test_fixture.py": _record([], [], [], 1.0),
            "tests/smoke/test_phone.py": _record(["src/dotagent/server/routes.py"], [], [], 9.0),
            "tests/unit/test_kinds_view.py": _record(["src/dotagent/server/kinds_view.py"], [], [], 1.0),
        },
    )


def _select(changed: list[str], tree: frozenset[str] = _TREE, made_at: datetime = _NOW) -> object:
    return impact.select_tests(_map(made_at), _NOW, changed, tree, _SOURCES, frozenset())


def test_no_map_an_old_map_and_what_every_test_sees_run_everything() -> None:
    assert impact.select_tests(None, _NOW, ["src/dotagent/tools/shell.py"], _TREE, _SOURCES, frozenset()).full
    # The owner accepted a map up to three days old (item 2740); an older one runs everything, and says so.
    assert timedelta(days=3) == impact.MAX_AGE
    assert _select(["src/dotagent/tools/shell.py"], made_at=_NOW - timedelta(days=4)).full
    old = _select(["src/dotagent/tools/shell.py"], made_at=_NOW - timedelta(days=3, seconds=1))
    assert old.full and "more than 3 days" in old.reason
    assert not _select(["src/dotagent/tools/shell.py"], made_at=_NOW - timedelta(days=3)).full
    for path in ("uv.lock", "tests/smoke/conftest.py", "src/dotagent/defaults.toml", ".github/workflows/gate.yml"):
        assert _select([path]).full, path
    # A test file pytest read at its collection is not global: a change to it runs it alone.
    assert _select(["tests/unit/test_routes.py"]).files == {"tests/unit/test_routes.py"}


def test_a_module_runs_the_tests_that_ran_it_and_its_importers_through_a_packages_init() -> None:
    # models.py's class body ran only at import: routes.py takes Row through dotagent.core's __init__.py; kinds_view.py
    # takes only Kind from the package, and is not reached.
    assert _select(["src/dotagent/core/models.py"]).files == {"tests/unit/test_routes.py", "tests/smoke/test_phone.py"}
    # A relative import counts: helpers.py's importer shell.py ran in test_shell.py.
    assert _select(["src/dotagent/tools/helpers.py"]).files == {"tests/unit/test_shell.py"}
    # An alias, a backslash-continued list and a second statement after a semicolon are read too.
    taken = impact.imports_of(
        "src/dotagent/core/__init__.py", "from .models import Row as R, \\\n    Col\nimport os; import json\n"
    )
    assert taken["dotagent.core.models"] == {"Row", "R", "Col"} and {"os", "json"} <= taken.keys()


def test_a_change_inside_functions_alone_runs_the_tests_that_ran_the_module_not_its_importers() -> None:
    source: str = "LIMIT = 3\n\n\nclass Box:\n    size: int = 1\n\n    def grow(self) -> int:\n        return 2\n"
    assert impact.inside_functions(source, frozenset({8}))
    assert not impact.inside_functions(source, frozenset({1}))  # a constant
    assert not impact.inside_functions(source, frozenset({5, 8}))  # a field too
    assert not impact.inside_functions(source, frozenset({7}))  # the signature
    assert not impact.inside_functions("def broken(:\n", frozenset({1}))
    assert impact.changed_lines("@@ -3,2 +3,4 @@\n+a\n@@ -10 +12,0 @@\n-b\n") == {3, 4, 5, 6, 12, 13}
    helpers: str = "src/dotagent/tools/helpers.py"
    chosen = impact.select_tests(_map(_NOW), _NOW, [helpers], _TREE, _SOURCES, frozenset({helpers}))
    assert chosen.files == frozenset()


def test_a_stand_in_a_fixture_and_a_record_run_the_tests_that_name_or_read_them() -> None:
    assert _select(["tests/smoke/phone_stand_ins.py"]).files == {"tests/smoke/test_phone.py"}
    assert _select(["tests/fixtures/models_response.json"]).files == {"tests/unit/test_fixture.py"}
    # A new record lands in a folder a test lists.
    assert _select(["roadmap/2.md"], tree=_TREE | {"roadmap/2.md"}).files == {"tests/unit/test_records.py"}


def test_a_file_no_test_reads_runs_none_and_a_new_file_no_test_can_find_runs_everything() -> None:
    chosen = _select(["ios/App/Chat.swift", "roadmap/1.md"])
    assert not chosen.full and chosen.files == {"tests/unit/test_records.py"}
    assert _select(["ios/App/New.swift"], tree=_TREE | {"ios/App/New.swift"}).files == frozenset()
    assert _select(["src/dotagent/server/static/new.js"], tree=_TREE | {"src/dotagent/server/static/new.js"}).full
    # A new module with no importer cannot be reached by any record.
    assert _select(["src/dotagent/lonely.py"], tree=_TREE | {"src/dotagent/lonely.py"}).full


def test_a_test_file_the_map_does_not_know_always_runs_and_a_changed_one_runs_whatever_its_record() -> None:
    added: str = "tests/unit/test_new.py"
    assert _select(["ios/App/Chat.swift"], tree=_TREE | {added}).files == {added}
    # A file the map's tree holds with no record (it failed to collect on main, or needs macOS) still runs when changed:
    # a fix of it is checked; one that only needs macOS collects nothing here, which tests/conftest.py lets pass.
    broken: str = "tests/unit/test_qr.py"
    chosen = impact.select_tests(
        impact.ImpactMap(
            commit="a" * 40,
            made_at=_NOW,
            tree=_TREE | {broken},
            global_reads=frozenset(),
            tests=_map(_NOW).tests,
        ),
        _NOW,
        [broken],
        _TREE | {broken},
        _SOURCES,
        frozenset(),
    )
    assert chosen.files == {broken}


def test_the_shards_are_dealt_by_time_one_suite_each_and_capped() -> None:
    files: frozenset[str] = frozenset({f"tests/unit/test_{n}.py" for n in range(10)} | {"tests/smoke/test_a.py"})
    seconds: dict[str, float] = {f"tests/unit/test_{n}.py": 100.0 for n in range(10)}
    shards = impact.plan_shards(files, seconds, 4, 4)
    assert [shard.suite for shard in shards] == ["smoke", "unit", "unit", "unit"]
    assert sorted(len(shard.files) for shard in shards if shard.suite == "unit") == [3, 3, 4]
    assert shards[0].workers == 1 and shards[0].seconds == impact.UNKNOWN_SECONDS
    assert impact.plan_shards(frozenset(), seconds, 4, 4) == []


def test_the_workers_records_fold_into_one_of_the_tracked_files_alone() -> None:
    worker = {
        "global_reads": ["src/dotagent/defaults.toml", ".hypothesis/constants/x"],
        "tests": {"tests/unit/test_shell.py": {"code": ["src/dotagent/tools/shell.py"], "reads": [], "seconds": 1.0}},
    }
    other = {
        "global_reads": [],
        "tests": {"tests/unit/test_shell.py": {"code": [], "reads": ["roadmap/1.md", "tmp/made.txt"], "seconds": 2.0}},
    }
    global_reads, tests = impact.merge_parts([worker, other], _TREE | {"src/dotagent/defaults.toml"})
    assert global_reads == {"src/dotagent/defaults.toml"}
    shell = tests["tests/unit/test_shell.py"]
    assert (shell.code, shell.reads, shell.seconds) == ({"src/dotagent/tools/shell.py"}, {"roadmap/1.md"}, 3.0)


def test_every_folder_of_tests_that_holds_test_files_is_one_the_selection_knows() -> None:
    """A folder of tests/ with test files that TEST_FOLDERS does not map would never run on a pull request."""
    tests: Path = _SCRIPT.parents[1] / "tests"
    holding: set[str] = {
        f"{path.parent.relative_to(tests.parent).as_posix()}/" for path in tests.rglob("test_*.py") if path.is_file()
    }
    assert holding, "no test file was found under tests/"
    assert holding <= set(impact.TEST_FOLDERS), (
        f"unmapped folders of tests: {sorted(holding - set(impact.TEST_FOLDERS))}"
    )
