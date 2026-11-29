"""``dotx perf`` (item 2003): the table of where the runs' seconds went in the last 24 hours or 7 days, stage by
stage (:mod:`dotagent.store.perf`). The database is only read."""

import asyncio
import re
import sys
import time
from collections.abc import Sequence
from datetime import datetime
from typing import cast

from dotagent.cli_commands import Command, PerfCommand
from dotagent.core.errors import InvalidValueError
from dotagent.core.paths import db_path
from dotagent.store.perf import SLOW_S, STAGES, PerfRow, PerfStage, PerfTable, read_perf

# How each stage is headed in the table.
STAGE_TITLES: dict[PerfStage, str] = {
    "start": "Start of a run",
    "start_read": "Reads of a run's start",
    "gap": "Between two steps",
    "gap_daemon": "Between two steps, Dot's own time",
    "model": "Model calls (model · purpose)",
    "first_token": "First word of a step's reply",
    "tool": "Tool calls (running time)",
}
_NAME_CHARS: int = 52
# A budget as it is named on the command line: `stage=seconds`, e.g. `gap_daemon=0.05` for fifty milliseconds.
_BUDGET = re.compile(r"([a-z_]+)=(\d+(?:\.\d+)?)")


def _seconds(value: float) -> str:
    return f"{value:.1f}" if value < 100 else f"{value:.0f}"


def render_row(row: PerfRow) -> str:
    name: str = row.name if len(row.name) <= _NAME_CHARS else f"{row.name[: _NAME_CHARS - 1]}…"
    cells: list[str] = [_seconds(value) for value in (row.p50, row.p95, row.p99, row.max)]
    return (
        f"  {name:<{_NAME_CHARS}} {row.n:>6} {cells[0]:>7} {cells[1]:>7} {cells[2]:>7} {cells[3]:>7} {row.over_3s:>6}"
    )


def render_table(table: PerfTable) -> list[str]:
    """The table as lines: a heading per stage, then its rows; seconds throughout."""
    since: str = datetime.fromtimestamp(table.since).strftime("%Y-%m-%d %H:%M")
    lines: list[str] = [
        f"Where the seconds went: the last {table.window} (since {since}), {table.runs} runs",
        f"  {'':<{_NAME_CHARS}} {'n':>6} {'p50':>7} {'p95':>7} {'p99':>7} {'max':>7} {f'>{SLOW_S:g}s':>6}",
    ]
    if not table.rows:
        return [*lines, "  nothing was recorded in this window"]
    stage: PerfStage | None = None
    for row in table.rows:
        if row.stage != stage:
            stage = row.stage
            lines.append(STAGE_TITLES[stage])
        lines.append(render_row(row))
    return lines


def parse_budgets(items: Sequence[str]) -> tuple[tuple[PerfStage, float], ...]:
    """The ``stage=seconds`` budgets ``dotx perf`` was given, as the stage and the seconds it allows; an
    :class:`InvalidValueError` for a stage the table does not print, a line that is no ``stage=seconds``, or a number
    that is not positive."""
    budgets: list[tuple[PerfStage, float]] = []
    for item in items:
        found: re.Match[str] | None = _BUDGET.fullmatch(item.strip())
        if found is None or found.group(1) not in STAGES:
            raise InvalidValueError(
                "a budget is stage=seconds, of the stages the table prints",
                {"budget": item, "stages": list(STAGES)},
            )
        seconds: float = float(found.group(2))
        if seconds <= 0:
            raise InvalidValueError("a budget allows more than no seconds", {"budget": item})
        budgets.append((cast(PerfStage, found.group(1)), seconds))
    return tuple(budgets)


def budget_check(table: PerfTable, budgets: Sequence[tuple[PerfStage, float]]) -> tuple[list[str], int]:
    """A line for each budget: the slowest row of its stage in the window (by its 95th) against the seconds it allows,
    and the exit code, 1 when one is over or its stage has no row at all — a budget nothing answered is not a pass."""
    lines: list[str] = []
    code: int = 0
    for stage, allowed in budgets:
        rows: list[PerfRow] = [row for row in table.rows if row.stage == stage]
        if not rows:
            lines.append(f"  {stage}: no samples in the last {table.window}, so nothing answered its budget")
            code = 1
            continue
        worst: PerfRow = max(rows, key=lambda row: row.p95)
        over: bool = worst.p95 > allowed
        code = 1 if over else code
        lines.append(
            f"  {stage}: {worst.p95:.2f}s p95 ({worst.name}) against {allowed:g}s: {'over' if over else 'within'}"
        )
    return lines, code


async def cmd_perf(command: PerfCommand) -> int:
    budgets: tuple[tuple[PerfStage, float], ...] = parse_budgets(command.budget)
    table: PerfTable = await asyncio.to_thread(read_perf, db_path(), command.window, time.time())
    lines: list[str] = render_table(table)
    code: int = 0
    if budgets:
        checked, code = budget_check(table, budgets)
        lines = [*lines, "", "Budgets", *checked]
    sys.stdout.write("\n".join(lines) + "\n")
    return code


async def dispatch(command: Command) -> int:
    """Carry out one of this module's commands."""
    match command:
        case PerfCommand():
            return await cmd_perf(command)
        case _:
            raise InvalidValueError("not a command of this module", {"name": command.name})
