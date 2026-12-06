"""The shards of the whole browser suite (browser.yml): which test files each parallel macOS job runs, the recorded
times that balance them, and the failed tests the summary job names.

A file is the unit: the tests of a file share its module's daemon and Chrome, which a file split over two runners would
start twice. The files of ``.github/browser_times.json`` (seconds per file, from the JUnit files of a whole run) are
dealt longest first, each to the shard that has the least time so far, ties to the lower shard; so a file's shard
depends on that file alone and the same file goes to the same shard until the times are recorded again. A file the
times do not name (a new one) goes to the shard its path's CRC-32 names, which no other file moves.

- ``files SHARD SHARDS TIMES``: reads ``pytest --collect-only -q`` on stdin and prints the collected files of shard
  ``SHARD`` (from 1) of ``SHARDS``, one per line. A shard with no file is an error: pytest given no path would run
  the whole folder.
- ``times OUT JUNIT...``: writes the seconds of each file the JUnit files (``-o junit_family=xunit1``) name to
  ``OUT``, for a new ``.github/browser_times.json``, written when the shards' times in a run's log drift apart
  (from that run's ``browser-junit-*`` artifacts).
- ``failures JUNIT...``: prints each failed or errored test as ``file::name``, one per line.

Stdlib only, as the summary job installs nothing.
"""

import json
import sys
import xml.etree.ElementTree as ElementTree
import zlib
from pathlib import Path


def deal(times: dict[str, float], shards: int) -> dict[str, int]:
    """The shard (from 1) of each file of ``times``: longest first, each to the shard with the least time so far."""
    if shards < 1:
        raise ValueError(f"shards must be at least 1, not {shards}")
    loads: list[float] = [0.0] * shards
    dealt: dict[str, int] = {}
    for path, seconds in sorted(times.items(), key=lambda item: (-item[1], item[0])):
        lightest: int = min(range(shards), key=lambda index: (loads[index], index))
        loads[lightest] += seconds
        dealt[path] = lightest + 1
    return dealt


def shard_of_new_file(path: str, shards: int) -> int:
    """The shard (from 1) of a file the times do not name: by its path's CRC-32, the same on every runner."""
    return zlib.crc32(path.encode()) % shards + 1


def files_of_shard(times: dict[str, float], collected: list[str], shard: int, shards: int) -> list[str]:
    """The sorted files of ``collected`` that shard ``shard`` (from 1) of ``shards`` runs."""
    if not 1 <= shard <= shards:
        raise ValueError(f"shard {shard} is not one of 1 to {shards}")
    dealt: dict[str, int] = deal(times, shards)
    return sorted(path for path in set(collected) if dealt.get(path, shard_of_new_file(path, shards)) == shard)


def collected_files(collect_output: str) -> list[str]:
    """The test files ``pytest --collect-only -q`` lists, from its node ids (``file::test``)."""
    return sorted({line.split("::", 1)[0] for line in collect_output.splitlines() if "::" in line})


def _cases(junit_text: str) -> list[ElementTree.Element]:
    return list(ElementTree.fromstring(junit_text).iter("testcase"))


def _file_of(case: ElementTree.Element) -> str:
    path: str | None = case.get("file")
    if path is None:
        raise ValueError(f"the test case {case.get('name')!r} names no file: run pytest with -o junit_family=xunit1")
    return path


def times_of(junit_texts: list[str]) -> dict[str, float]:
    """The seconds each file's tests took, summed over every test case of ``junit_texts``, to a tenth."""
    seconds: dict[str, float] = {}
    for text in junit_texts:
        for case in _cases(text):
            path: str = _file_of(case)
            seconds[path] = seconds.get(path, 0.0) + float(case.get("time", "0"))
    return {path: round(value, 1) for path, value in sorted(seconds.items())}


def failures_of(junit_texts: list[str]) -> list[str]:
    """Each test of ``junit_texts`` that failed or errored, as ``file::name``."""
    return [
        f"{_file_of(case)}::{case.get('name')}"
        for text in junit_texts
        for case in _cases(text)
        if case.find("failure") is not None or case.find("error") is not None
    ]


def _read_times(path: Path) -> dict[str, float]:
    loaded: object = json.loads(path.read_text())
    if not isinstance(loaded, dict) or not all(
        isinstance(key, str) and isinstance(value, (int, float)) for key, value in loaded.items()
    ):
        raise ValueError(f"{path} is not a map of test files to seconds")
    return {str(key): float(value) for key, value in loaded.items()}


def main(arguments: list[str]) -> int:
    usage: str = (
        "usage: browser_shards.py files SHARD SHARDS TIMES < collected | times OUT JUNIT... | failures JUNIT..."
    )
    if not arguments:
        raise SystemExit(usage)
    command, rest = arguments[0], arguments[1:]
    if command == "files" and len(rest) == 3:
        shard, shards = int(rest[0]), int(rest[1])
        chosen: list[str] = files_of_shard(_read_times(Path(rest[2])), collected_files(sys.stdin.read()), shard, shards)
        if not chosen:
            raise SystemExit(f"shard {shard} of {shards} has no test file: deal the times again or use fewer shards")
        print("\n".join(chosen))
        return 0
    if command == "times" and len(rest) >= 2:
        Path(rest[0]).write_text(json.dumps(times_of([Path(p).read_text() for p in rest[1:]]), indent=1) + "\n")
        return 0
    if command == "failures":
        failed: list[str] = failures_of([Path(p).read_text() for p in rest])
        if failed:
            print("\n".join(failed))
        return 0
    raise SystemExit(usage)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
