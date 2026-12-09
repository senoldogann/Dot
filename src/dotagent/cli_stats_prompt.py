"""``dotx stats prompt`` (item 3006): the baseline of the prompt and tool diet, read from the run history without
changing it (:mod:`dotagent.store.stats_prompt`), printed as tables and, with ``--json``, written as one JSON file."""

import asyncio
import sys
import time
from collections.abc import Sequence
from datetime import UTC, date, datetime
from pathlib import Path

from dotagent.agent.cache_report import CacheCell
from dotagent.cli_commands import Command, StatsPromptCommand
from dotagent.core.errors import InvalidValueError
from dotagent.core.paths import db_path
from dotagent.store.stats_prompt import (
    Baseline,
    GroupUse,
    Slice,
    SourceTurnOn,
    Spread,
    ToolUse,
    collect_baseline,
)

_DAY_S: float = 86400.0
_DEFAULT_DAYS: int = 30
# The tools listed for the scope "all", and for each mode and source.
_TOOLS_ALL: int = 40
_TOOLS_SCOPE: int = 12
# The turn-ons by source and group listed.
_TURN_ONS_SHOWN: int = 20
_NONE: str = "-"


def window_of(command: StatsPromptCommand, now: float) -> tuple[float, float]:
    """The runs the command counts, as the times they were created from and before. A date is UTC midnight; with
    neither ``since`` nor ``until`` the window is the last ``days`` days up to ``now``, and with one of them the other
    is the beginning of time or ``now``."""
    if command.since is None and command.until is None:
        days: int = _DEFAULT_DAYS if command.days is None else command.days
        return now - days * _DAY_S, now
    since: float = 0.0 if command.since is None else _midnight(command.since)
    until: float = now if command.until is None else _midnight(command.until)
    if until <= since:
        raise InvalidValueError(
            "the window ends before it begins", {"since": str(command.since), "until": str(command.until)}
        )
    return since, until


def _midnight(day: date) -> float:
    return datetime(day.year, day.month, day.day, tzinfo=UTC).timestamp()


def _number(value: float | None, digits: int = 0) -> str:
    if value is None:
        return _NONE
    return f"{value:,.{digits}f}"


def _median(spread: Spread, digits: int = 0) -> str:
    return _number(spread.median, digits)


def _percent(share: float | None, digits: int = 0) -> str:
    return _NONE if share is None else f"{100 * share:.{digits}f}%"


def _table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    """``rows`` under ``header`` as aligned lines: the first column to the left, the others to the right."""
    widths: list[int] = [max(len(line[index]) for line in [header, *rows]) for index in range(len(header))]

    def line(cells: Sequence[str]) -> str:
        first: str = cells[0].ljust(widths[0])
        return "  ".join([first, *(cell.rjust(width) for cell, width in zip(cells[1:], widths[1:], strict=True))])

    return ["  " + line(header), *("  " + line(row) for row in rows)]


_CUT_HEADER: tuple[str, ...] = (
    "key",
    "runs",
    "seen",
    "system chars",
    "tools chars",
    "tools tok",
    "turned on",
    "1st call s",
    "1st word s",
    "bad args",
    "cache",
    "wrong/100",
)


def _cut_row(entry: Slice) -> list[str]:
    turn_ons = entry.turn_ons
    return [
        entry.key or "(none)",
        str(entry.runs),
        str(entry.context.snapshots),
        _median(entry.context.system_chars),
        _median(entry.context.tools_chars),
        _median(entry.context.tools_tokens),
        _NONE if turn_ons.runs_recorded == 0 else f"{turn_ons.runs_with_turn_on}/{turn_ons.runs_recorded}",
        _median(entry.timing.first_call_s, 1),
        _median(entry.timing.first_word_s, 1),
        _percent(entry.arguments.rate, 1),
        _percent(entry.cache.share, 1),
        _number(entry.wrong.per_100_runs, 1),
    ]


def render_cut(title: str, slices: Sequence[Slice]) -> list[str]:
    """One cut of the report: a row for each key. A dash is a column the runs did not record."""
    return ["", title, *_table(_CUT_HEADER, [_cut_row(entry) for entry in slices])]


def render_tools(scope: ToolUse, shown: int) -> list[str]:
    """The tools of one scope, most runs first, each with the share of the scope's runs that called it."""
    head: str = f"Tools by runs, not calls: {scope.scope} ({scope.runs} runs; reviews left out)"
    if not scope.tools:
        return ["", head, "  none called"]
    rows: list[list[str]] = [
        [tool.tool, tool.group, str(tool.runs), _percent(tool.share, 1), str(tool.calls)]
        for tool in scope.tools[:shown]
    ]
    more: int = len(scope.tools) - shown
    tail: list[str] = [f"  ... and {more} more"] if more > 0 else []
    return ["", head, *_table(("tool", "group", "runs", "of runs", "calls"), rows), *tail]


def render_groups(groups: Sequence[GroupUse]) -> list[str]:
    """Each tool group: the runs that started with it on, the runs that turned it on while they worked, and the runs
    that called one of its tools."""
    if not groups:
        return ["", "Tool groups: no run recorded its groups."]
    rows: list[list[str]] = [
        [use.group, str(use.started_on), str(use.turned_on_runs), str(use.turn_ons), str(use.used_runs)]
        for use in groups
    ]
    header: tuple[str, ...] = ("group", "started on", "turned on in runs", "turn-ons", "called in runs")
    return ["", "Tool groups (runs that recorded their groups, not reviews):", *_table(header, rows)]


def render_turn_ons(turn_ons: Sequence[SourceTurnOn]) -> list[str]:
    """The groups turned on while runs worked, by source."""
    if not turn_ons:
        return ["", "Groups turned on mid-run: none."]
    rows: list[list[str]] = [[entry.source, entry.group, str(entry.runs), str(entry.turn_ons)] for entry in turn_ons]
    more: int = len(rows) - _TURN_ONS_SHOWN
    tail: list[str] = [f"  ... and {more} more (all of them are in the JSON)"] if more > 0 else []
    return [
        "",
        "Groups turned on mid-run, by source:",
        *_table(("source", "group", "runs", "turn-ons"), rows[:_TURN_ONS_SHOWN]),
        *tail,
    ]


def render_cache(title: str, cells: Sequence[CacheCell]) -> list[str]:
    """The cache split by provider and harness."""
    rows: list[list[str]] = [
        [
            f"{cell.provider} / {cell.harness}",
            str(cell.calls),
            _number(cell.input_tokens),
            _number(cell.cached_tokens),
            _number(cell.cache_write_tokens),
            _percent(cell.share, 1),
        ]
        for cell in cells
    ]
    return ["", title, *_table(("provider / harness", "calls", "input", "cached", "written", "cached/input"), rows)]


def render_baseline(baseline: Baseline) -> list[str]:
    """The whole report as lines of text."""
    lines: list[str] = [
        f"Prompt baseline: runs created from {baseline.window.since} to before {baseline.window.until}.",
        "A dash is a column those runs did not record: a run on a program (the Claude plan's, OpenCode) records no",
        "first-step parts and no tool groups; 'seen' is the runs that recorded their first step.",
    ]
    if baseline.total.runs == 0:
        return [*lines, "", "No runs in that window."]
    lines.extend(render_cut("All runs", [baseline.total]))
    for dimension, slices in baseline.cuts.items():
        lines.extend(render_cut(f"By {dimension}", slices))
    lines.extend(render_cache("Cache, step calls (cached over input tokens):", baseline.cache_cells))
    lines.extend(render_cache("Cache, every purpose's calls:", baseline.cache_cells_all_calls))
    lines.extend(render_groups(baseline.groups))
    lines.extend(render_turn_ons(baseline.turn_ons_by_source))
    for scope in baseline.tools:
        lines.extend(render_tools(scope, _TOOLS_ALL if scope.scope == "all" else _TOOLS_SCOPE))
    return lines


def _write_json(baseline: Baseline, target: Path) -> None:
    """``baseline`` as JSON in ``target``, never over the store itself."""
    if target.resolve() == db_path().resolve():
        raise InvalidValueError("the report is not written over the store", {"path": str(target)})
    target.write_text(baseline.model_dump_json(indent=2) + "\n", encoding="utf-8")


async def cmd_stats_prompt(command: StatsPromptCommand) -> int:
    since, until = window_of(command, time.time())
    baseline: Baseline = await asyncio.to_thread(collect_baseline, db_path(), since, until)
    sys.stdout.write("\n".join(render_baseline(baseline)) + "\n")
    if command.json_path is not None:
        await asyncio.to_thread(_write_json, baseline, Path(command.json_path))
        sys.stdout.write(f"\nWrote {command.json_path}\n")
    return 0


async def dispatch(command: Command) -> int:
    """Carry out this module's command."""
    if isinstance(command, StatsPromptCommand):
        return await cmd_stats_prompt(command)
    raise InvalidValueError("not a command of this module", {"name": command.name})
