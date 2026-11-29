"""``dotx bench`` (item 2196): what Dot's own pipeline costs here, in microseconds — the table of
:mod:`dotagent.bench`, one row a path, with ``--json`` for a line to keep and compare."""

import asyncio
import sys

from dotagent.bench import BenchReport, BenchRow, run_bench
from dotagent.cli_commands import BenchCommand, Command
from dotagent.core.errors import InvalidValueError

# How wide a path's name stands in the table.
_NAME_CHARS: int = 36


def render_row(row: BenchRow) -> str:
    if row.skipped is not None:
        return f"  {row.name:<{_NAME_CHARS}} {'-':>6} {'-':>9} {'-':>9} {'-':>10}  {row.skipped}"
    return f"  {row.name:<{_NAME_CHARS}} {row.n:>6} {row.p50_us:>9.2f} {row.p95_us:>9.2f} {row.per_s:>10.1f}"


def render_report(report: BenchReport) -> list[str]:
    """The table as lines: what it ran on, then a row a path, microseconds and calls a second."""
    lines: list[str] = [
        f"What Dot's own pipeline costs here: Python {report.python}, {report.system}",
        f"  {'':<{_NAME_CHARS}} {'n':>6} {'p50 us':>9} {'p95 us':>9} {'a second':>10}",
    ]
    lines.extend(render_row(row) for row in report.rows)
    return lines


async def cmd_bench(command: BenchCommand) -> int:
    report: BenchReport = await asyncio.to_thread(run_bench, command.iterations)
    if command.as_json:
        sys.stdout.write(report.model_dump_json() + "\n")
    else:
        sys.stdout.write("\n".join(render_report(report)) + "\n")
    return 0


async def dispatch(command: Command) -> int:
    """Carry out one of this module's commands."""
    match command:
        case BenchCommand():
            return await cmd_bench(command)
        case _:
            raise InvalidValueError("not a command of this module", {"name": command.name})
