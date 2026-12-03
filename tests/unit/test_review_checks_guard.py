"""A check made from a review leaves the list only with a reason (item 2594, scripts/review_checks.py)."""

from __future__ import annotations

import importlib.util
import os
import subprocess
from pathlib import Path
from types import ModuleType

import pytest

_SCRIPT: Path = Path(__file__).resolve().parents[2] / "scripts" / "review_checks.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("review_checks", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module: ModuleType = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


checks = _load()

_ONE = "- `tests/unit/test_a.py::test_one` — the first finding came back twice (item 1).\n"
_TWO = "- `tests/unit/test_a.py::test_two` — the second finding came back\n  over two lines (item 2).\n"


def test_reads_the_keys_of_a_list() -> None:
    assert checks.entries("# Checks\n\n" + _ONE + _TWO) == {
        "tests/unit/test_a.py::test_one",
        "tests/unit/test_a.py::test_two",
    }


def test_reads_the_list_from_reviews_section_before_it_had_a_file() -> None:
    guide = "# Review guide\n\n## Checks made from reviews\n\nWhy.\n\n" + _ONE + "\n## Test changes\n\n" + _TWO
    assert checks.entries(checks.section(guide)) == {"tests/unit/test_a.py::test_one"}


def test_a_line_with_a_reason_answers_and_one_without_does_not() -> None:
    messages = (
        "Item 9: a fix\n\nReview-check-change: tests/unit/test_a.py::test_one: the module it guarded was removed\n"
        "Review-check-change: tests/unit/test_a.py::test_two: gone\n"
    )
    assert checks.answered(messages) == {"tests/unit/test_a.py::test_one"}


def test_a_check_that_left_unanswered_is_found() -> None:
    before = {"tests/unit/test_a.py::test_one", "tests/unit/test_a.py::test_two"}
    assert checks.unanswered(before, {"tests/unit/test_a.py::test_one"}, set()) == ["tests/unit/test_a.py::test_two"]
    assert checks.unanswered(before, {"tests/unit/test_a.py::test_one"}, {"tests/unit/test_a.py::test_two"}) == []
    assert checks.unanswered(before, before | {"tests/unit/test_b.py::test_new"}, set()) == []


def test_a_branch_that_drops_or_repoints_a_check_fails_until_it_says_why(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # main keeps the list in REVIEW.md; the branch moves it to its file, keeping both, then re-points one.
    environment = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}

    def run(*arguments: str) -> None:
        subprocess.run(["git", *arguments], cwd=tmp_path, check=True, capture_output=True, env=environment)

    run("init", "-q", "-b", "main")
    run("config", "user.email", "dot@example.com")
    run("config", "user.name", "Dot")
    (tmp_path / "REVIEW.md").write_text("# Review guide\n\n## Checks made from reviews\n\n" + _ONE + _TWO)
    run("add", "-A")
    run("commit", "-q", "-m", "A start")
    run("checkout", "-q", "-b", "feature")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "review_checks.md").write_text("# Checks made from reviews\n\n" + _ONE + _TWO)
    (tmp_path / "REVIEW.md").write_text("# Review guide\n\n## Checks made from reviews\n\nSee the file.\n")
    run("add", "-A")
    run("commit", "-q", "-m", "Item 1: the list in a file of its own")
    monkeypatch.chdir(tmp_path)
    assert checks.main(["check", "--base", "main", "--head", "HEAD"]) == 0

    (tmp_path / "tests" / "review_checks.md").write_text(
        "# Checks made from reviews\n\n" + _ONE + _TWO.replace("test_two", "test_one_again")
    )
    run("commit", "-q", "-am", "Item 1: point the second check elsewhere")
    assert checks.main(["check", "--base", "main", "--head", "HEAD"]) == 1

    run(
        "commit",
        "-q",
        "--allow-empty",
        "-m",
        "Item 1: why",
        "-m",
        "Review-check-change: tests/unit/test_a.py::test_two: merged into test_one_again with its case",
    )
    assert checks.main(["check", "--base", "main", "--head", "HEAD"]) == 0
