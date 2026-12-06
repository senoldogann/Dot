"""scripts/quarantine.py and tests/quarantine_plugin.py: the quarantine of flaky tests (the owner's decision of
2026-12-06). A listed test still runs and is reported, its failure does not fail its job, it enters only with proof
that it failed and passed at one commit, and it leaves only after 20 passes in a row."""

import importlib.util
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

_ROOT: Path = Path(__file__).resolve().parents[2]


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module: ModuleType = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


quarantine = _load("quarantine", _ROOT / "scripts" / "quarantine.py")
tree = _load("passed_on_retry", _ROOT / "ios" / "Next" / "scripts" / "passed_on_retry.py")

SHA: str = "c8ba2f9234968c53804abddb7e8b372b75585781"


def _entry(test_id: str, kind: str, failed_in: str, passed_in: str) -> object:
    return quarantine.Entry(test_id, kind, "flips on the runner", SHA, failed_in, passed_in)


def test_the_checked_in_list_keeps_its_rules() -> None:
    entries: tuple[object, ...] = quarantine.load(quarantine.LIST.read_text())
    assert quarantine.problems(entries) == []


def test_an_entry_of_the_wrong_form_is_named() -> None:
    good: object = _entry(
        "ChatUITests/testTheBigChatOpensWithItsNewestBlocks", "xctest", "47589211503/1", "47589211503/2"
    )
    assert quarantine.problems((good,)) == []
    # An XCTest's retry within one attempt is its own proof; a pytest test needs a rerun.
    retried: object = _entry("ChatUITests/testA", "xctest", "47589211503", "47589211503/1")
    assert quarantine.problems((retried,)) == []
    found: list[str] = quarantine.problems(
        (
            _entry("test_a.py::test_one", "pytest", "47589211503/1", "47589211503/2"),
            _entry("tests/smoke/test_a.py::test_two", "pytest", "47589211503", "47589211503/1"),
            _entry("ChatUITests.testA", "xctest", "run 4", "47589211503/2"),
            quarantine.Entry("ChatUITests/testB", "xctest", "why", "abc", "47589211503/1", "47589211503/2"),
            good,
            good,
        )
    )
    assert any("tests/<file>.py::<test>" in line for line in found)
    assert any("needs a rerun" in line for line in found)
    assert any("<Class>/<testMethod>" in line for line in found) and any("no run reference" in line for line in found)
    assert any("not a full commit sha" in line for line in found)
    assert any("listed twice" in line for line in found)
    with pytest.raises(quarantine.QuarantineError, match="reason is missing"):
        quarantine.load('[[test]]\nid = "x"\nkind = "pytest"\n')
    with pytest.raises(quarantine.QuarantineError, match="not one of"):
        quarantine.load('[[test]]\nid = "x"\nkind = "jest"\n')


def test_an_appended_entry_reads_back_and_a_removed_one_leaves_the_rest() -> None:
    first: object = _entry("tests/smoke/test_a.py::test_one", "pytest", "47589211503/1", "47589211503/2")
    second: object = _entry("ChatUITests/testA", "xctest", "47589211503", "47589211503")
    text: str = "# the rules\n" + quarantine.entry_toml(first) + quarantine.entry_toml(second)
    assert quarantine.load(text) == (first, second)
    left: str = quarantine.without_entry(text, "tests/smoke/test_a.py::test_one")
    assert quarantine.load(left) == (second,) and left.startswith("# the rules")
    with pytest.raises(quarantine.QuarantineError, match=r"not in tests/quarantine\.toml"):
        quarantine.without_entry(text, "tests/smoke/test_b.py::test_two")


def test_a_test_leaves_only_with_a_note_of_twenty_passes_in_a_row() -> None:
    line: str = quarantine.removal_line("ChatUITests/testA", "20/20 in runs 1..20 of ios.yml after #1850")
    assert line == "Quarantine-removed: ChatUITests/testA, 20/20 in runs 1..20 of ios.yml after #1850"
    for note in ("fixed", "19/20 locally after the fix", "20/20"):
        with pytest.raises(quarantine.QuarantineError, match="20 times in a row"):
            quarantine.removal_line("ChatUITests/testA", note)


def test_a_pytest_entry_quarantines_its_test_and_every_parameter_when_it_names_none() -> None:
    entries: tuple[object, ...] = (
        _entry("tests/smoke/test_a.py::test_one", "pytest", "1234567/1", "1234567/2"),
        _entry("tests/smoke/test_b.py::test_two[webkit]", "pytest", "1234567/1", "1234567/2"),
        _entry("Chat/testOne", "xctest", "1234567", "1234567"),
    )
    assert quarantine.pytest_entry(entries, "tests/smoke/test_a.py::test_one") is entries[0]
    assert quarantine.pytest_entry(entries, "tests/smoke/test_a.py::test_one[chromium]") is entries[0]
    assert quarantine.pytest_entry(entries, "tests/smoke/test_b.py::test_two[webkit]") is entries[1]
    assert quarantine.pytest_entry(entries, "tests/smoke/test_b.py::test_two[chromium]") is None
    assert quarantine.pytest_entry(entries, "tests/smoke/test_a.py::test_ones") is None


_XCODE_LOG: str = (
    "2026-12-06T01:00:00Z Test Case '-[DotNextUITests.ChatUITests testA]' started.\n"
    "2026-12-06T01:00:09Z Test Case '-[DotNextUITests.ChatUITests testA]' failed (9.1 seconds).\n"
    "2026-12-06T01:00:10Z Test Case '-[DotNextUITests.ChatUITests testA]' passed (8.0 seconds).\n"
    "2026-12-06T01:00:20Z Test Case '-[DotNextUITests.ChatUITests testB]' failed (10.0 seconds).\n"
    "2026-12-06T01:00:30Z \x1b[31mTest Case '-[DotNextUITests.ChatUITests testB]' failed (10.0 seconds).\x1b[0m\n"
)


def test_an_xctest_that_passed_on_its_retry_did_not_fail_the_job() -> None:
    assert quarantine.xctest_outcomes(_XCODE_LOG) == {"ChatUITests/testA": "passed", "ChatUITests/testB": "failed"}
    assert quarantine.xctest_failures(_XCODE_LOG) == frozenset({"ChatUITests/testB"})
    assert quarantine.named_failed("xctest", "ChatUITests/testA", _XCODE_LOG)
    assert not quarantine.named_failed("xctest", "ChatUITests/testC", _XCODE_LOG)
    for identifier in ("DotNextUITests/ChatUITests/testA()", "ChatUITests/testA()", "ChatUITests.testA"):
        assert quarantine.xctest_id(identifier) == "ChatUITests/testA"


def _attempt(sha: str, conclusions: dict[str, str], logs: dict[str, str]) -> object:
    return quarantine.Attempt(sha=sha, conclusions=conclusions, logs=logs)


def test_a_test_is_proven_flaky_only_by_a_failure_and_a_pass_at_one_commit() -> None:
    test: str = "tests/smoke/test_phone_return.py::test_back"
    failed_log: str = f"2026-12-06T01:00:00Z FAILED {test} - AssertionError: no\n"
    failed = _attempt(SHA, {"browser (phone 2)": "failure"}, {"browser (phone 2)": failed_log})
    passed = _attempt(SHA, {"browser (phone 2)": "success"}, {})
    assert quarantine.proof_problem("pytest", test, failed, passed, False) is None
    elsewhere = _attempt("0" * 40, {"browser (phone 2)": "success"}, {})
    assert "different commits" in str(quarantine.proof_problem("pytest", test, failed, elsewhere, False))
    again = _attempt(SHA, {"browser (phone 2)": "failure"}, {"browser (phone 2)": failed_log})
    assert "not seen passing" in str(quarantine.proof_problem("pytest", test, failed, again, False))
    other = _attempt(SHA, {"browser (phone 2)": "failure"}, {"browser (phone 2)": "FAILED tests/smoke/x.py::y\n"})
    assert "names" in str(quarantine.proof_problem("pytest", test, other, passed, False))
    # An XCTest's retry within one attempt: the log shows it failed and then passed.
    retried = _attempt(SHA, {"tests (chat2)": "failure"}, {"tests (chat2)": _XCODE_LOG})
    assert quarantine.proof_problem("xctest", "ChatUITests/testA", retried, retried, True) is None
    assert quarantine.proof_problem("xctest", "ChatUITests/testB", retried, retried, True) is not None


def _node(node_type: str, result: str, name: str, *children: object) -> object:
    return tree.TestNode(node_type=node_type, result=result, identifier=name, children=tuple(children))


def test_a_failed_part_passes_only_when_every_failed_test_is_quarantined_and_nothing_else_broke() -> None:
    retry = _node("Repetition", "Failed", "Retry 1")
    bundle = _node(
        "Unit test bundle",
        "Failed",
        "DotNextUITests",
        _node(
            "Test Suite",
            "Failed",
            "ChatUITests",
            _node("Test Case", "Failed", "ChatUITests/testTheBigChatOpensWithItsNewestBlocks()", retry, retry),
            _node("Test Case", "Passed", "ChatUITests/testA()", retry),
        ),
    )
    failed, broken = quarantine.failed_cases(bundle)
    assert failed == frozenset({"ChatUITests/testTheBigChatOpensWithItsNewestBlocks"}) and not broken
    entries = (_entry("ChatUITests/testTheBigChatOpensWithItsNewestBlocks", "xctest", "1234567", "1234567"),)
    assert quarantine.split_failures(failed, entries) == (["ChatUITests/testTheBigChatOpensWithItsNewestBlocks"], [])
    assert quarantine.split_failures(failed | {"ChatUITests/testB"}, entries)[1] == ["ChatUITests/testB"]
    # The test runner broke before any test: a failed bundle with no failed test case.
    crashed = _node("Unit test bundle", "Failed", "DotNextUITests", _node("Test Suite", "Passed", "ChatUITests"))
    assert quarantine.failed_cases(crashed) == (frozenset(), True)


def test_a_quarantined_pytest_test_runs_and_is_reported_but_does_not_fail_the_run(tmp_path: Path) -> None:
    """A fake failing test in quarantine: the run passes, its failure and the quarantined pass are named in the
    summary and as a GitHub warning; a failing test that is not quarantined still fails the run."""
    (tmp_path / "tests").mkdir()
    (tmp_path / "pytest.ini").write_text("[pytest]\n")
    listed: str = quarantine.entry_toml(
        _entry("tests/test_fake.py::test_flaky", "pytest", "1234567/1", "1234567/2")
    ) + quarantine.entry_toml(_entry("tests/test_fake.py::test_fine", "pytest", "1234567/1", "1234567/2"))
    (tmp_path / "quarantine.toml").write_text(listed)
    plugin: str = str(_ROOT / "tests" / "quarantine_plugin.py")
    (tmp_path / "tests" / "conftest.py").write_text(
        "import importlib.util\nfrom pathlib import Path\n\n"
        f"spec = importlib.util.spec_from_file_location('quarantine_plugin', {plugin!r})\n"
        "plugin = importlib.util.module_from_spec(spec)\nspec.loader.exec_module(plugin)\n\n\n"
        "def pytest_configure(config):\n"
        "    listed = (Path(__file__).parents[1] / 'quarantine.toml').read_text()\n"
        "    config.pluginmanager.register(plugin.QuarantinePlugin(plugin.quarantine.load(listed)), 'q')\n"
    )
    (tmp_path / "tests" / "test_fake.py").write_text(
        "def test_flaky():\n    assert 1 == 2\n\n\ndef test_fine():\n    assert True\n"
    )

    def run() -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "no:xdist", "-c", "pytest.ini"],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            check=False,
            env={"PATH": "/usr/bin:/bin", "GITHUB_ACTIONS": "true"},
        )

    done: subprocess.CompletedProcess[str] = run()
    assert done.returncode == 0, done.stdout + done.stderr
    assert "1 xfailed, 1 xpassed" in done.stdout
    assert "quarantined, failed (does not fail the run): tests/test_fake.py::test_flaky" in done.stdout
    assert "quarantined, passed: tests/test_fake.py::test_fine" in done.stdout
    assert "::warning title=quarantined::tests/test_fake.py::test_flaky failed" in done.stdout
    (tmp_path / "tests" / "test_fake.py").write_text(
        "def test_flaky():\n    assert 1 == 2\n\n\ndef test_other():\n    assert 1 == 2\n"
    )
    assert run().returncode == 1
