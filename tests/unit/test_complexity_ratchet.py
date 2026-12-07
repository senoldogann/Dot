import importlib.util
import shutil
import subprocess
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / ".github" / "check_complexity.py"
_SPEC = importlib.util.spec_from_file_location("check_complexity", _SCRIPT)
assert _SPEC is not None and _SPEC.loader is not None
check = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(check)

KEY = "src/example.py::Working.run"


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


def test_measured_functions_have_qualified_names_not_line_numbers(tmp_path: Path) -> None:
    _git(tmp_path, "init")
    source = tmp_path / "src"
    source.mkdir()
    module = source / "example.py"
    ruff = shutil.which("ruff")
    assert ruff is not None
    branches = "        if flag:\n            pass\n" * 10
    contents = (
        "class Working:\n"
        "    async def run(self, flag):  # noqa: C901\n" + branches + "\n"
        "class Done:\n"
        "    def run(self, flag):\n" + branches
    )
    module.write_text(contents, encoding="utf-8")
    _git(tmp_path, "add", "src")
    (tmp_path / "ruff.toml").write_text("exclude = ['src']\n", encoding="utf-8")
    scores = {"src/example.py::Done.run": 11, KEY: 11}
    assert check.measure(tmp_path, ruff) == scores
    module.write_text("\n\n" + contents, encoding="utf-8")
    assert check.measure(tmp_path, ruff) == scores


def test_only_tracked_python_is_measured_even_in_ruff_excluded_directories(tmp_path: Path) -> None:
    _git(tmp_path, "init")
    source = tmp_path / "src"
    dist = source / "dist"
    dist.mkdir(parents=True)
    branches = "    if flag:\n        pass\n" * 10
    contents = "def run(flag):\n" + branches
    for name in ("tracked.py", "included.pyi"):
        (dist / name).write_text(contents, encoding="utf-8")
    (source / "notes.ipynb").write_text("not a notebook", encoding="utf-8")
    _git(tmp_path, "add", "src")
    (source / "untracked.py").write_text(contents, encoding="utf-8")
    ruff = shutil.which("ruff")
    assert ruff is not None
    assert check.measure(tmp_path, ruff) == {"src/dist/included.pyi::run": 11, "src/dist/tracked.py::run": 11}


def test_new_or_renamed_function_cannot_add_an_entry() -> None:
    before = {KEY: 12}
    renamed = {"src/example.py::Working.other": 12}
    problems = check.violations(renamed, renamed, before)
    assert any("new C901 offender" in problem for problem in problems)
    assert any("cannot add an entry" in problem for problem in problems)


def test_an_existing_score_cannot_grow() -> None:
    before, after = {KEY: 12}, {KEY: 13}
    problems = check.violations(after, after, before)
    assert any("increased from 12 to 13" in problem for problem in problems)
    assert any("cannot add an entry or raise a score" in problem for problem in problems)


def test_improvements_must_lower_or_remove_the_entry() -> None:
    before, improved = {KEY: 12}, {KEY: 11}
    assert check.violations(improved, before, before) == [
        f"{KEY}: record its current C901 score of 11 in {check.BASELINE}"
    ]
    assert not check.violations(improved, improved, before)
    assert check.violations({}, before, before) == [f"{KEY}: remove the stale entry from {check.BASELINE}"]
    assert not check.violations({}, {}, before)


def test_baseline_is_sorted_unique_and_above_the_limit() -> None:
    for bad in (f"{KEY}\t10\n", f"{KEY}\t12\n{KEY}\t12\n", f"{KEY}\t12"):
        with pytest.raises(ValueError, match="sorted unique"):
            check.read_baseline(bad)


def test_bootstrap_can_seed_the_baseline_but_not_change_source(tmp_path: Path) -> None:
    _git(tmp_path, "init")
    source = tmp_path / "src"
    source.mkdir()
    path = source / "example.py"
    path.write_text("pass\n", encoding="utf-8")
    _git(tmp_path, "add", "src")
    _git(tmp_path, "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-m", "Original source")
    baseline = tmp_path / check.BASELINE
    baseline.parent.mkdir()
    baseline.write_text(check.baseline_text({KEY: 11}), encoding="utf-8")
    _git(tmp_path, "add", str(check.BASELINE))
    assert check.previous_baseline(tmp_path, "HEAD") == {KEY: 11}
    path.write_text("raise RuntimeError\n", encoding="utf-8")
    with pytest.raises(subprocess.CalledProcessError):
        check.previous_baseline(tmp_path, "HEAD")
    _git(tmp_path, "add", str(check.BASELINE))
    _git(tmp_path, "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-m", "Initial baseline")
    baseline.write_text(check.baseline_text({KEY: 12}), encoding="utf-8")
    assert check.previous_baseline(tmp_path, "HEAD") == {KEY: 11}


def test_a_symlink_cannot_replace_the_tracked_baseline(tmp_path: Path) -> None:
    _git(tmp_path, "init")
    baseline = tmp_path / check.BASELINE
    baseline.parent.mkdir()
    content = check.baseline_text({KEY: 11})
    baseline.write_text(content, encoding="utf-8")
    _git(tmp_path, "add", str(check.BASELINE))
    assert check.worktree_baseline(tmp_path) == {KEY: 11}
    target = tmp_path / "other.tsv"
    target.write_text(content, encoding="utf-8")
    baseline.unlink()
    baseline.symlink_to(target)
    with pytest.raises(ValueError, match="tracked regular file"):
        check.worktree_baseline(tmp_path)
    _git(tmp_path, "add", str(check.BASELINE))
    with pytest.raises(ValueError, match="tracked regular file"):
        check.worktree_baseline(tmp_path)
