"""scripts/browser_shards.py: the files each shard of browser.yml runs, the recorded times, and the failures named."""

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest

_ROOT: Path = Path(__file__).resolve().parents[2]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("browser_shards", _ROOT / "scripts" / "browser_shards.py")
    assert spec is not None and spec.loader is not None
    module: ModuleType = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


shards = _load()


def test_files_are_dealt_longest_first_to_the_lightest_shard() -> None:
    times: dict[str, float] = {"a.py": 10.0, "b.py": 6.0, "c.py": 5.0, "d.py": 4.0, "e.py": 1.0}
    assert shards.deal(times, 2) == {"a.py": 1, "b.py": 2, "c.py": 2, "d.py": 1, "e.py": 2}
    # The same times deal the same shards, in whatever order they are read.
    assert shards.deal(dict(reversed(list(times.items()))), 2) == shards.deal(times, 2)


def test_a_new_file_or_a_removed_one_moves_no_recorded_file() -> None:
    times: dict[str, float] = {"a.py": 10.0, "b.py": 6.0, "c.py": 5.0}
    before: list[list[str]] = [shards.files_of_shard(times, ["a.py", "b.py", "c.py"], k, 2) for k in (1, 2)]
    after: list[list[str]] = [shards.files_of_shard(times, ["a.py", "c.py", "new.py"], k, 2) for k in (1, 2)]
    for shard in (0, 1):
        assert [f for f in after[shard] if f != "new.py"] == [f for f in before[shard] if f != "b.py"]
    new_shard: int = shards.shard_of_new_file("new.py", 2)
    assert "new.py" in after[new_shard - 1]


def test_a_shard_out_of_range_is_refused() -> None:
    with pytest.raises(ValueError, match="not one of 1 to 4"):
        shards.files_of_shard({}, ["a.py"], 5, 4)


def test_the_collected_files_come_from_the_node_ids() -> None:
    said: str = (
        "tests/smoke/test_a.py::test_one\ntests/smoke/test_a.py::test_two[x]\ntests/smoke/test_b.py::T::t\n\n3 tests"
    )
    assert shards.collected_files(said) == ["tests/smoke/test_a.py", "tests/smoke/test_b.py"]


def test_the_times_and_failures_are_read_from_the_junit_files() -> None:
    first: str = (
        '<testsuites><testsuite name="pytest">'
        '<testcase file="tests/smoke/test_a.py" classname="tests.smoke.test_a" name="test_one" time="1.25"/>'
        '<testcase file="tests/smoke/test_a.py" classname="tests.smoke.test_a" name="test_two" time="2.0">'
        '<failure message="no">no</failure></testcase>'
        "</testsuite></testsuites>"
    )
    second: str = (
        '<testsuites><testsuite name="pytest">'
        '<testcase file="tests/smoke/test_b.py" classname="tests.smoke.test_b" name="test_three" time="4.04">'
        '<error message="setup">boom</error></testcase>'
        "</testsuite></testsuites>"
    )
    assert shards.times_of([first, second]) == {"tests/smoke/test_a.py": 3.2, "tests/smoke/test_b.py": 4.0}
    assert shards.failures_of([first, second]) == [
        "tests/smoke/test_a.py::test_two",
        "tests/smoke/test_b.py::test_three",
    ]
    with pytest.raises(ValueError, match="junit_family=xunit1"):
        shards.times_of(['<testsuite><testcase name="t" time="1"/></testsuite>'])


def test_the_recorded_times_give_four_shards_within_a_tenth_of_each_other() -> None:
    """browser.yml's four shards, from the committed times: none empty, the longest within a tenth of the shortest."""
    times: dict[str, float] = json.loads((_ROOT / ".github" / "browser_times.json").read_text())
    dealt: dict[str, int] = shards.deal(times, 4)
    loads: list[float] = [sum(times[f] for f, k in dealt.items() if k == shard) for shard in (1, 2, 3, 4)]
    assert min(loads) > 0
    assert max(loads) <= 1.1 * min(loads)
