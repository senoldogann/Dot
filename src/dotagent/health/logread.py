"""What the nightly health report reads of the daemon's log (item 2486): the errors of a window by their event, the runs
the watchdog found stuck (``run_stuck_told``, the daemon's line when it told the owner) and the daemon's restarts the
watchdog made (``watchdog_restarted``). The log is JSON lines (:mod:`dotagent.core.logs`), stamped in local time, as
:func:`dotagent.repair.problems.log_sightings` reads it; a line that is no JSON object with a stamp is no fact of it."""

import contextlib
import json
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from datetime import datetime
from pathlib import Path

from pydantic import Field

from dotagent.core.types import FrozenModel
from dotagent.store.health import TOP, Counted

STUCK_EVENT: str = "run_stuck_told"
WATCHDOG_RESTART_EVENT: str = "watchdog_restarted"
_ERROR_LEVELS: frozenset[str] = frozenset({"error", "critical"})


class LogFacts(FrozenModel):
    """What the log said in one window: its errors, the most frequent of their events, the stuck runs told and the
    watchdog's restarts."""

    errors: int = Field(ge=0)
    top_errors: tuple[Counted, ...]
    stuck: int = Field(ge=0)
    watchdog_restarts: int = Field(ge=0)


def _entry(line: str) -> tuple[float, str, str] | None:
    """The stamp, event and level of a line of the log, or ``None`` for a line that has none."""
    try:
        entry: object = json.loads(line)
    except json.JSONDecodeError:
        return None
    if not isinstance(entry, dict):
        return None
    stamp: object = entry.get("timestamp")
    event: object = entry.get("event")
    level: object = entry.get("level")
    if not isinstance(stamp, str) or not isinstance(event, str) or not isinstance(level, str):
        return None
    try:
        return datetime.fromisoformat(stamp).timestamp(), event, level
    except ValueError:
        return None


def log_facts(lines: Iterable[str], windows: Sequence[tuple[float, float]]) -> tuple[LogFacts, ...]:
    """The facts of each window (start, end) of ``windows`` in the lines of the log, read once. Pure."""
    errors: list[Counter[str]] = [Counter() for _ in windows]
    stuck: list[int] = [0 for _ in windows]
    restarts: list[int] = [0 for _ in windows]
    for line in lines:
        read: tuple[float, str, str] | None = _entry(line)
        if read is None:
            continue
        at, event, level = read
        for index, (start, end) in enumerate(windows):
            if not start <= at < end:
                continue
            if level in _ERROR_LEVELS:
                errors[index][event] += 1
            if event == STUCK_EVENT:
                stuck[index] += 1
            elif event == WATCHDOG_RESTART_EVENT:
                restarts[index] += 1
    return tuple(
        LogFacts(
            errors=sum(errors[index].values()),
            top_errors=tuple(Counted(name=name, count=count) for name, count in errors[index].most_common(TOP)),
            stuck=stuck[index],
            watchdog_restarts=restarts[index],
        )
        for index in range(len(windows))
    )


def _lines(log_file: Path) -> Iterator[str]:
    """The lines of the log at ``log_file`` and of the one rotated before it (``.1``), the older first; a file that is
    not there holds none."""
    for path in (log_file.with_name(f"{log_file.name}.1"), log_file):
        with contextlib.suppress(FileNotFoundError), path.open(encoding="utf-8", errors="replace") as handle:
            yield from handle


def read_log_facts(log_file: Path, windows: Sequence[tuple[float, float]]) -> tuple[LogFacts, ...]:
    """The facts of each window in the log at ``log_file`` and the one rotated before it. Blocking."""
    return log_facts(_lines(log_file), windows)
