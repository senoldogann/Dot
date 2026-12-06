"""scripts/browser_ci.py: which files of a pull request or a push run the browser parts of the gate and the rest parts
of a pull request, and that those parts still cover every file they covered before the split. The import walk is what
fails the day a module the parts are told to ignore becomes one the daemon imports."""

import ast
import importlib.util
import json
from pathlib import Path
from types import ModuleType

import yaml

_ROOT: Path = Path(__file__).resolve().parents[2]
_SCRIPT: Path = _ROOT / "scripts" / "browser_ci.py"
_SMOKE: Path = _ROOT / "tests" / "smoke"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("browser_ci", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module: ModuleType = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


browser_ci = _load()


def test_a_page_a_test_and_a_lock_run_the_browser_parts_and_a_unit_test_does_not() -> None:
    assert browser_ci.affects_browser_tests("src/dotagent/server/static/js/views/chat.js")
    assert browser_ci.affects_browser_tests("src/dotagent/server/app.py")
    assert browser_ci.affects_browser_tests("src/dotagent/browser/session.py")
    assert browser_ci.affects_browser_tests("src/dotagent/agent/loop.py")
    assert browser_ci.affects_browser_tests("src/dotagent/runtime.py")
    assert browser_ci.affects_browser_tests("tests/smoke/test_phone_all_pages.py")
    assert browser_ci.affects_browser_tests("tests/smoke/test_browser.py")
    assert browser_ci.affects_browser_tests("tests/smoke/test_browser_attach.py")
    assert browser_ci.affects_browser_tests("tests/smoke/test_secret_fields.py")
    assert browser_ci.affects_browser_tests("tests/smoke/form_dialogs.py")
    assert browser_ci.affects_browser_tests("tests/conftest.py")
    assert browser_ci.affects_browser_tests("tests/smoke/conftest.py")
    assert browser_ci.affects_browser_tests("pyproject.toml")
    assert browser_ci.affects_browser_tests("uv.lock")
    assert browser_ci.affects_browser_tests(".github/workflows/gate.yml")
    assert browser_ci.affects_browser_tests(".github/actions/prepare/action.yml")
    assert browser_ci.affects_browser_tests("scripts/browser_ci.py")
    assert not browser_ci.affects_browser_tests("tests/unit/test_loop.py")
    assert not browser_ci.affects_browser_tests("tests/smoke/test_scheduler.py")
    assert not browser_ci.affects_browser_tests("src/dotagent/cli_run.py")
    assert not browser_ci.affects_browser_tests("src/dotagent/cli.py")
    assert not browser_ci.affects_browser_tests("src/dotagent/watchdog.py")
    assert not browser_ci.affects_browser_tests("src/dotagent/evals/scoring.py")
    assert not browser_ci.affects_browser_tests("desktop/src-tauri/src/main.rs")
    assert not browser_ci.affects_browser_tests("docs/development.md")
    assert not browser_ci.affects_browser_tests(".github/workflows/zizmor.yml")
    assert not browser_ci.affects_browser_tests("scripts/merge_pr.py")
    assert browser_ci.runs_browser_tests(["tests/unit/test_loop.py", "src/dotagent/server/app.py"])
    assert not browser_ci.runs_browser_tests(["tests/unit/test_loop.py", "src/dotagent/cli_run.py", "roadmap/1.md"])
    assert not browser_ci.runs_browser_tests([])


def test_the_whole_suite_is_mended_by_any_smoke_test_and_by_what_deals_its_shards() -> None:
    """gate.yml's `browser-suite`: a red night's failures are in smoke files of any name (test_activity.py), which the
    gate's parts do not run; the shards' dealer and its times decide what browser.yml runs."""
    assert browser_ci.affects_browser_suite("tests/smoke/test_activity.py")
    assert browser_ci.affects_browser_suite("src/dotagent/server/app.py")
    assert browser_ci.affects_browser_suite("scripts/browser_shards.py")
    assert browser_ci.affects_browser_suite(".github/browser_times.json")
    assert not browser_ci.affects_browser_tests("scripts/browser_shards.py")
    assert not browser_ci.affects_browser_tests(".github/browser_times.json")
    assert not browser_ci.affects_browser_suite("tests/unit/test_loop.py")
    assert not browser_ci.affects_browser_suite("docs/development.md")
    assert browser_ci.runs_browser_suite(["docs/development.md", "tests/smoke/test_tour.py"])
    assert not browser_ci.runs_browser_tests(["docs/development.md", "tests/smoke/test_tour.py"])


def test_the_desktop_shell_and_ios_do_not_run_the_browser_parts() -> None:
    assert not browser_ci.runs_browser_tests(["desktop/src-tauri/Cargo.toml", "ios/project.yml"])


def _modules() -> dict[str, Path]:
    """Every module of the package, by the name it is imported under."""
    found: dict[str, Path] = {}
    for path in (_ROOT / "src" / "dotagent").rglob("*.py"):
        relative = path.relative_to(_ROOT / "src").with_suffix("")
        parts = list(relative.parts)
        if parts[-1] == "__init__":
            parts = parts[:-1]
        found[".".join(parts)] = path
    return found


def _imported(path: Path, module: str) -> list[str]:
    """The modules ``path`` imports, relative imports resolved from ``module``."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    package = module if path.name == "__init__.py" else ".".join(module.split(".")[:-1])
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0:
                base = node.module or ""
            else:
                base_parts = package.split(".") if package else []
                up = node.level - 1
                if up:
                    base_parts = base_parts[:-up] if up <= len(base_parts) else []
                if node.module:
                    base_parts.extend(node.module.split("."))
                base = ".".join(base_parts)
            if not node.names or any(alias.name == "*" for alias in node.names):
                found.append(base)
            else:
                found.extend(f"{base}.{alias.name}" if base else alias.name for alias in node.names)
    return found


def _resolve(name: str, modules: dict[str, Path]) -> str | None:
    parts = name.split(".")
    while parts:
        candidate = ".".join(parts)
        if candidate in modules:
            return candidate
        parts.pop()
    return None


def _daemon_imports() -> set[str]:
    """The modules the daemon and the browser parts' tests import, as paths from the repository root.

    Importing a module runs its package's ``__init__`` too, so those are walked with it."""
    modules = _modules()
    seeds: list[str] = ["dotagent.runtime", "dotagent.server.app", "dotagent.server.daemon"]
    for path in list(_SMOKE.glob("test_browser*.py")) + list(_SMOKE.glob("test_phone*.py")):
        seeds.extend(name for name in _imported(path, "") if name.startswith("dotagent"))
    for name in ("test_secret_fields.py", "test_page_guards.py", "test_face.py"):
        seeds.extend(name for name in _imported(_SMOKE / name, "") if name.startswith("dotagent"))
    seen: set[str] = set()
    stack: list[str] = list(seeds)
    while stack:
        resolved = _resolve(stack.pop(), modules)
        if resolved is None or resolved in seen:
            continue
        seen.add(resolved)
        stack.extend(name for name in _imported(modules[resolved], resolved) if name.startswith("dotagent"))
        parts = resolved.split(".")
        for index in range(1, len(parts)):
            stack.append(".".join(parts[:index]))
    paths: set[str] = set()
    for name in seen:
        relative = modules[name].relative_to(_ROOT).as_posix()
        paths.add(relative)
    return paths


def test_nothing_the_daemon_imports_is_left_out_of_the_browser_parts() -> None:
    """A module the running daemon imports can break a browser part at startup, so a change to it runs the parts."""
    left_out = sorted(path for path in _daemon_imports() if not browser_ci.affects_browser_tests(path))
    assert left_out == []


def _part_files() -> dict[str, set[str]]:
    """The test files each browser part runs, globs expanded and whole-file deselects removed."""
    loaded = yaml.safe_load((_ROOT / ".github" / "workflows" / "gate.yml").read_text(encoding="utf-8"))
    parts = loaded["jobs"]["browser"]["strategy"]["matrix"]["part"]
    found: dict[str, set[str]] = {}
    for part in parts:
        tokens: list[str] = str(part["tests"]).split()
        selected: list[str] = []
        dropped: set[str] = set()
        index = 0
        while index < len(tokens):
            if tokens[index] == "--deselect":
                node = tokens[index + 1]
                if "::" not in node:
                    dropped.add(node)
                index += 2
            else:
                selected.append(tokens[index])
                index += 1
        files: set[str] = set()
        for pattern in selected:
            matches = [path for path in _ROOT.glob(pattern) if path.is_file()]
            assert matches, pattern
            files.update(path.relative_to(_ROOT).as_posix() for path in matches)
        files -= dropped
        found[str(part["name"])] = files
    return found


def test_the_three_parts_cover_the_browser_files_once() -> None:
    parts = _part_files()
    assert set(parts) == {"pages", "phone 1", "phone 2"}
    covered: set[str] = set()
    for files in parts.values():
        assert covered.isdisjoint(files)
        covered |= files
    expected = {
        path.relative_to(_ROOT).as_posix()
        for path in (
            list(_SMOKE.glob("test_browser_*.py"))
            + list(_SMOKE.glob("test_phone_*.py"))
            + [_SMOKE / "test_secret_fields.py", _SMOKE / "test_page_guards.py", _SMOKE / "test_face.py"]
        )
    }
    assert covered == expected
    phone_2 = str(
        yaml.safe_load((_ROOT / ".github" / "workflows" / "gate.yml").read_text(encoding="utf-8"))["jobs"]["browser"][
            "strategy"
        ]["matrix"]["part"][2]["tests"]
    )
    assert "test_a_phone_back_from_the_background_keeps_its_chat_still_while_the_network_wakes" in phone_2


def test_each_browser_file_of_the_gate_is_in_the_part_gate_yml_gives_it() -> None:
    """scripts/browser_ci.py names the part a changed test file of the gate runs in; gate.yml's matrix is what runs."""
    parts = _part_files()
    for part, files in parts.items():
        for path in files:
            assert browser_ci.gate_part_of(path) == part, path
    in_parts = set().union(*parts.values())
    for path in _SMOKE.glob("test_*.py"):
        relative = path.relative_to(_ROOT).as_posix()
        if relative not in in_parts:
            assert browser_ci.gate_part_of(relative) is None, relative


def _times() -> dict[str, float]:
    return browser_ci.browser_shards.read_times(_ROOT / ".github" / "browser_times.json")


def _rest_tests() -> dict[str, str]:
    """Each browser test file of the repository no gate part runs, by its text, as the `changes` job reads them."""
    texts = {path.relative_to(_ROOT).as_posix(): path.read_text(encoding="utf-8") for path in _SMOKE.glob("test_*.py")}
    return {
        path: text
        for path, text in texts.items()
        if browser_ci.BROWSER_MARK in text and browser_ci.gate_part_of(path) is None
    }


def test_a_pull_request_runs_the_parts_its_files_can_affect() -> None:
    """The owner's decision of 2026-12-06: a pull request runs the gate's browser parts its own files can affect. The
    rest parts run only for the rest tests a change is traced to (the lead's trim of 2026-12-06: every rest part on
    every change to the package was 56 % of the cost)."""
    times = _times()
    rest = _rest_tests()
    for reaches_all in (
        "src/dotagent/server/app.py",
        "uv.lock",
        ".github/workflows/gate.yml",
        "scripts/browser_ci.py",
        "tests/conftest.py",
        "tests/smoke/link_state.py",
        "tests/smoke/test_browser.py",
    ):
        assert browser_ci.chosen_gate_parts([reaches_all]) == ["pages", "phone 1", "phone 2"], reaches_all
    for gate_only in ("src/dotagent/server/app.py", "uv.lock", ".github/workflows/gate.yml", "tests/conftest.py"):
        assert browser_ci.chosen_rest_shards([gate_only], rest, times) == [], gate_only
    for nothing in ("docs/development.md", "ios/project.yml", "tests/unit/test_loop.py", "src/dotagent/cli_run.py"):
        assert browser_ci.chosen_gate_parts([nothing]) == [], nothing
        assert browser_ci.chosen_rest_shards([nothing], rest, times) == [], nothing
    assert browser_ci.chosen_gate_parts(["tests/smoke/test_phone_return.py"]) == ["phone 2"]
    assert browser_ci.chosen_gate_parts(["tests/smoke/test_browser_data.py", "tests/smoke/test_face.py"]) == [
        "pages",
        "phone 1",
    ]
    assert browser_ci.chosen_rest_shards(["tests/smoke/test_phone_return.py"], rest, times) == []
    reconnect = "tests/smoke/test_reconnect.py"
    assert browser_ci.chosen_gate_parts([reconnect]) == []
    assert browser_ci.chosen_rest_shards([reconnect], rest, times) == [browser_ci.rest_shard_of(reconnect, times)]
    # A smoke test with no browser test starts no part, nor do the files that deal the rest parts.
    assert browser_ci.chosen_rest_shards(["tests/smoke/test_scheduler.py"], rest, times) == []
    assert browser_ci.chosen_rest_shards([".github/browser_times.json"], rest, times) == []
    assert browser_ci.chosen_gate_parts([".github/browser_times.json", "scripts/browser_shards.py"]) == []


def test_a_file_of_the_web_ui_runs_the_rest_tests_that_name_it() -> None:
    texts = {
        "tests/smoke/test_a.py": "# the reads of static/js/sidebar.js",
        "tests/smoke/test_b.py": "# en-sidebar.js and sidebar.jsx are other files",
        "tests/smoke/test_c.py": "# app.css",
    }
    assert browser_ci.covered_rest_tests("src/dotagent/server/static/js/sidebar.js", texts) == {"tests/smoke/test_a.py"}
    assert browser_ci.covered_rest_tests("src/dotagent/server/static/css/app.css", texts) == {"tests/smoke/test_c.py"}
    assert browser_ci.covered_rest_tests("src/dotagent/server/static/js/views/chat.js", texts) == frozenset()
    # A module of the package is no file of the web UI: a test naming it is not traced to it.
    assert browser_ci.covered_rest_tests("src/dotagent/sidebar.js.py", texts) == frozenset()
    assert browser_ci.covered_rest_tests("tests/smoke/test_b.py", texts) == {"tests/smoke/test_b.py"}


def test_the_reds_of_2026_12_05_would_have_run_on_their_pull_requests() -> None:
    """#1803 changed the sidebar and broke test_reconnect.py, which ran only at night; #1774 broke
    test_phone_return.py, which ran only on main's push. Their files now run the parts holding those tests, the
    sidebar's whether or not the test names sidebar.js (its name came with the fix, #1829)."""
    times = _times()
    rest = _rest_tests()
    reconnect = "tests/smoke/test_reconnect.py"
    reconnect_shard = browser_ci.rest_shard_of(reconnect, times)
    sidebar = ["src/dotagent/server/static/js/sidebar.js", "tests/smoke/test_agent_templates.py", "docs/dot-ui.md"]
    assert reconnect_shard in browser_ci.chosen_rest_shards(sidebar, rest, times)
    unnamed = {**rest, reconnect: "nothing named"}
    for path in ("src/dotagent/server/static/js/sidebar.js", "src/dotagent/server/static/js/state.js"):
        assert browser_ci.chosen_rest_shards([path], unnamed, times) == [reconnect_shard], path
    talk = ["src/dotagent/server/routes_talk.py", "tests/smoke/test_talk.py", "pyproject.toml"]
    assert "phone 2" in browser_ci.chosen_gate_parts(talk)


def _browser_files() -> list[str]:
    """Every smoke test file with a browser test, as browser_ci.py tells them."""
    return sorted(
        path.relative_to(_ROOT).as_posix()
        for path in _SMOKE.glob("test_*.py")
        if browser_ci.BROWSER_MARK in path.read_text(encoding="utf-8")
    )


def test_the_rest_parts_hold_every_browser_file_no_gate_part_runs_once() -> None:
    times = _times()
    files = _browser_files()
    held: list[str] = []
    for shard in range(1, browser_ci.REST_SHARDS + 1):
        chosen = browser_ci.rest_files(times, files, shard)
        assert chosen, shard
        assert all(browser_ci.rest_shard_of(path, times) == shard for path in chosen)
        held.extend(chosen)
    assert sorted(held) == [path for path in files if browser_ci.gate_part_of(path) is None]
    assert "tests/smoke/test_reconnect.py" in held
    assert len(held) == len(set(held))


def test_the_workflow_runs_the_parts_browser_ci_names() -> None:
    """gate.yml's fallback lists, for an answer that cannot be read, and its rest matrix are browser_ci.py's."""
    loaded = yaml.safe_load((_ROOT / ".github" / "workflows" / "gate.yml").read_text(encoding="utf-8"))
    jobs = loaded["jobs"]
    every_rest = list(range(1, browser_ci.REST_SHARDS + 1))
    assert jobs["browser-rest"]["strategy"]["matrix"]["shard"] == every_rest
    decide = "\n".join(str(step.get("run", "")) for step in jobs["changes"]["steps"])
    assert f"ALL_GATE_PARTS='{json.dumps(list(browser_ci.GATE_PARTS))}'" in decide
    assert f"ALL_REST_SHARDS='{json.dumps(every_rest)}'" in decide
    assert "browser_ci.py parts .github/browser_times.json" in decide
    assert [part["name"] for part in jobs["browser"]["strategy"]["matrix"]["part"]] == list(browser_ci.GATE_PARTS)
    assert "github.event_name == 'pull_request'" in str(jobs["browser-rest"]["if"])
    for job in ("browser", "browser-rest"):
        assert "needs.prose.outputs.prose_only != 'true'" in str(jobs[job]["if"]), job
        assert "needs.changes.result != 'success'" in str(jobs[job]["if"]), job
