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


_A1 = "tests/unit/test_a.py::test_one"
_A2 = "tests/unit/test_a.py::test_two"


def test_reads_each_entry_with_its_words() -> None:
    assert checks.entries("# Checks\n\n" + _ONE + _TWO + "\nA paragraph after.\n") == {
        _A1: "the first finding came back twice (item 1).",
        _A2: "the second finding came back over two lines (item 2).",
    }


def test_reads_the_list_from_reviews_section_before_it_had_a_file() -> None:
    guide = "# Review guide\n\n## Checks made from reviews\n\nWhy.\n\n" + _ONE + "\n## Test changes\n\n" + _TWO
    assert list(checks.entries(checks.section(guide))) == [_A1]


def test_a_line_with_a_reason_answers_and_one_without_does_not() -> None:
    messages = (
        "Item 9: a fix\n\nReview-check-change: tests/unit/test_a.py::test_one: the module it guarded was removed\n"
        "Review-check-change: tests/unit/test_a.py::test_two: gone\n"
    )
    assert checks.answered(messages) == {"tests/unit/test_a.py::test_one"}


def test_an_entry_gone_or_reworded_unanswered_is_found() -> None:
    before = {_A1: "one", _A2: "two"}
    assert checks.unanswered(before, {_A1: "one"}, set()) == [_A2]
    assert checks.unanswered(before, {_A1: "one"}, {_A2}) == []
    assert checks.unanswered(before, {_A1: "one", _A2: "two, said more loosely"}, set()) == [_A2]
    assert checks.unanswered(before, {_A1: "one", _A2: "two, said more loosely"}, {_A2}) == []
    assert checks.unanswered(before, {**before, "tests/unit/test_b.py::test_new": "new"}, set()) == []


def test_a_lookup_that_fails_is_no_missing_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    environment = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=tmp_path, check=True, capture_output=True, env=environment)
    subprocess.run(
        ["git", "-c", "user.email=dot@example.com", "-c", "user.name=Dot", "commit", "-q", "--allow-empty", "-m", "s"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        env=environment,
    )
    monkeypatch.chdir(tmp_path)
    assert checks.holds("HEAD", checks.LIST) is False
    with pytest.raises(subprocess.CalledProcessError):
        checks.holds("no-such-revision", checks.LIST)
    assert checks.main(["check", "--base", "no-such-revision", "--head", "HEAD"]) == 2


def test_a_branch_that_rewords_or_repoints_a_check_fails_until_it_says_why(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # main keeps the list in REVIEW.md; the branch moves it to its file as it was, rewords one, then re-points another.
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
        "# Checks made from reviews\n\n" + _ONE.replace("came back twice", "was seen") + _TWO
    )
    run("commit", "-q", "-am", "Item 1: say the first check more loosely")
    assert checks.main(["check", "--base", "main", "--head", "HEAD"]) == 1
    run(
        "commit",
        "-q",
        "--allow-empty",
        "-m",
        "Item 1: why the words changed",
        "-m",
        "Review-check-change: tests/unit/test_a.py::test_one: the finding was seen once more, not twice",
    )
    assert checks.main(["check", "--base", "main", "--head", "HEAD"]) == 0

    (tmp_path / "tests" / "review_checks.md").write_text(
        "# Checks made from reviews\n\n"
        + _ONE.replace("came back twice", "was seen")
        + _TWO.replace("test_two", "test_one_again")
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
