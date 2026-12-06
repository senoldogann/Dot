"""scripts/ios_chat_shards.py: the chat UI tests' shards cover every test of the class, its extensions and no other
(item 2680), and the names a shard lists are the tests that exist."""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path
from types import ModuleType

import pytest
import yaml

_ROOT: Path = Path(__file__).resolve().parents[2]
_SCRIPTS: Path = _ROOT / "scripts"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("ios_chat_shards", _SCRIPTS / "ios_chat_shards.py")
    assert spec is not None and spec.loader is not None
    module: ModuleType = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


shards = _load()


def _test_file(folder: Path, name: str, declaration: str, tests: list[str]) -> None:
    """A Swift test file with ``declaration`` and its tests, as the check reads them."""
    lines: list[str] = [declaration, *[f"    func {test}() {{}}" for test in tests], "}", ""]
    (folder / name).write_text("\n".join(lines), encoding="utf-8")


@pytest.fixture
def tests_folder(tmp_path: Path) -> Path:
    folder: Path = tmp_path / "ios" / "Next" / "UITests"
    folder.mkdir(parents=True)
    _test_file(folder, "ChatUITests.swift", "final class ChatUITests: XCTestCase {", ["testOne", "testTwo"])
    _test_file(folder, "ChatOwnerReportUITests.swift", "extension ChatUITests {", ["testThree"])
    return tmp_path


def test_the_class_and_every_extension_of_it_are_read(tests_folder: Path) -> None:
    assert shards.chat_tests(tests_folder) == {"testOne", "testTwo", "testThree"}


def test_a_test_with_a_modifier_attribute_or_other_indentation_is_read(tests_folder: Path) -> None:
    source: Path = tests_folder / "ios" / "Next" / "UITests" / "FilePreviewUITests.swift"
    source.write_text(
        "@MainActor internal class ChatUITests: XCTestCase {\n"
        "  @MainActor func testFour() {}\n"
        "\tfunc testFive() {}\n"
        "  nonisolated func testSix() {}\n"
        "  final func testSeven() {}\n"
        "  internal func testEight() {}\n"
        "  public func testNine() {}\n"
        "}\n",
        encoding="utf-8",
    )

    assert shards.chat_tests(tests_folder) == {
        "testOne",
        "testTwo",
        "testThree",
        "testFour",
        "testFive",
        "testSix",
        "testSeven",
        "testEight",
        "testNine",
    }


def test_a_test_in_no_shard_is_named(tests_folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shards, "SHARDS", {"chat1": ("testOne",), "chat2": ("testTwo",), "chat3": ()})

    assert shards.check(tests_folder) == [
        "ChatUITests.testThree is in no shard: add it to one in scripts/ios_chat_shards.py"
    ]


def test_a_test_in_two_shards_is_named_with_them(tests_folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        shards, "SHARDS", {"chat1": ("testOne", "testTwo"), "chat2": ("testTwo", "testThree"), "chat3": ()}
    )

    assert shards.check(tests_folder) == ["ChatUITests.testTwo is in more than one shard: chat1, chat2"]


def test_a_shard_name_with_no_test_is_named(tests_folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        shards, "SHARDS", {"chat1": ("testOne", "testTwo", "testThree", "testGone"), "chat2": (), "chat3": ()}
    )

    assert shards.check(tests_folder) == [
        "scripts/ios_chat_shards.py names ChatUITests.testGone, which no test file declares"
    ]


def test_only_prints_the_shards_test_arguments() -> None:
    one: str = shards.only("chat1")

    assert one == " ".join(f"-only-testing:DotNextUITests/ChatUITests/{test}" for test in shards.SHARDS["chat1"])
    assert one.count("-only-testing:") == len(shards.SHARDS["chat1"])


def test_an_unknown_shard_is_an_error() -> None:
    with pytest.raises(SystemExit, match="no chat shard named chat4"):
        shards.only("chat4")


def test_a_shard_with_no_tests_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shards, "SHARDS", {"chat1": (), "chat2": (), "chat3": ()})

    with pytest.raises(SystemExit, match="has no tests"):
        shards.only("chat1")


def test_the_workflow_runs_every_shard_on_push_and_in_a_full_run() -> None:
    loaded = yaml.safe_load((_ROOT / ".github" / "workflows" / "ios.yml").read_text(encoding="utf-8"))
    part = str(loaded["jobs"]["tests"]["strategy"]["matrix"]["part"])
    matrices = [json.loads(one) for one in re.findall(r"'(\[[^\]]*\])'", part)]

    assert len(matrices) == 2, part
    push = next(one for one in matrices if "controls" not in one)
    full = next(one for one in matrices if "controls" in one)
    assert set(shards.SHARDS) <= set(push), "a shard the push to main does not run"
    assert set(shards.SHARDS) <= set(full), "a shard the night does not run"
    assert push[0] == "settings", "settings is the longest part and starts first"
    assert set(push) == {"settings", *shards.SHARDS}
    assert set(full) == {"controls", "rows", "settings", *shards.SHARDS}


def test_the_repository_s_own_shards_cover_every_chat_test() -> None:
    assert shards.check(_ROOT) == []


def test_a_pull_request_that_changes_the_app_runs_the_push_s_parts() -> None:
    """The owner's decision of 2026-12-06: a chat UI test that ran only on main's push turned main red on 2026-12-05.
    A pull request runs `engine` and the push's test parts too, and starts for the same files as main's push."""
    loaded = yaml.safe_load((_ROOT / ".github" / "workflows" / "ios.yml").read_text(encoding="utf-8"))
    jobs = loaded["jobs"]
    for job in ("engine", "build", "tests"):
        assert "pull_request" not in str(jobs[job].get("if", "")), job
    triggers = loaded[True]
    assert triggers["pull_request"]["paths"] == triggers["push"]["paths"]
    assert {"ios/**", "docs/schemas/thread-sync.schema.json", "scripts/ios_chat_shards.py"} <= set(
        triggers["pull_request"]["paths"]
    )
    assert "pull_request" not in str(jobs["ios"]["steps"][0]["run"])
