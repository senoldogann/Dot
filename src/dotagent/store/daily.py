"""Each day's numbers of how Dot did (item 2304): faster, smarter, more fluid, cheaper, kept day by day.

Everything else Dot measures is read on demand from the runs' events, which a prune or a fresh start deletes; so no
number lasted from one day to the next. Once a day the scheduler reads the day before from the events and the runs
(:func:`read_day`) and keeps its rows in the ``daily_metrics`` table and in ``metrics.jsonl`` beside the database's
copies (``[store] backup_dir``), which a fresh start leaves; an empty table takes the file's days back first. Nothing
leaves the Mac.

A row is ``(day, name, dim, value, n)``: the local day (``[scheduler] timezone``), the number's name, what it is for (a
model, a source, an ending; ``""`` for the whole day), its value and how many samples it was made of. The names:

- Faster. ``first_text_p50``/``first_text_p95``: seconds from a chat's run starting to the first words of its own the
  owner saw (``first_text``, item 2303), by the run's model. ``first_token_p50``/``first_token_p95``: a step's first
  token, by model. ``gap_daemon_p95``: Dot's own seconds between two steps (:mod:`dotagent.store.perf`).
  ``run_done_p50``: the seconds a chat's run took from its start to its end, of those that ended done.
  ``daemon_ready_max``: the longest start of the day to serving (``daemon_ready``), ``n`` the starts.
- Smarter. ``ending``: the runs the owner meets (a chat's, a team's, a schedule's) by how they ended (``dim``).
  ``goal_check``: the final goal checks by decision; ``achieved_share`` the share of them that said achieved.
  ``retries`` (the Retry button, ``retried``), ``steers`` (the owner's own words to a run at work, the answers to its
  questions aside), ``questions`` (a question a run left the owner), ``thumbs_down`` (👎 still on an answer).
- Fluid. ``stalls`` (the watchdog's warnings), ``queue_holds`` (a chat's queue held, as the holds stand),
  ``tool_errors`` of ``tool_calls`` (value the failed calls, ``n`` the calls).
- Cheaper. ``tokens_per_done``: the tokens of the runs the owner meets (their helpers' among them) over those that
  ended done with no parent, ``n`` those goals. ``tokens`` by source. ``cache_share``: the share of a step's input
  the provider's cache served, by model.
- ``runs``: the runs of the day by source, and ``""`` for all of them; a day with nothing has its ``runs`` row of 0,
  which says it was read.

The reader opens the database read-only; the rest is pure.
"""

import json
import math
import sqlite3
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import Field, ValidationError

from dotagent.core.dataless import materializing
from dotagent.core.errors import StoreError
from dotagent.core.types import FrozenModel
from dotagent.llm.calls import CALL_EVENT
from dotagent.store.failed import failed_result_sql
from dotagent.store.perf import PerfEvent, PerfSample, percentile, perf_events, run_samples

# The file beside the database's copies that keeps every day's rows, one JSON object a line.
METRICS_FILE: str = "metrics.jsonl"
# How far back a first roll-up reads: the events of older days are mostly pruned.
FIRST_DAYS: int = 60
_BUSY_TIMEOUT_S: float = 10.0
# The sources of the runs the owner meets: a chat's, typed or spoken (item 2652), a team's, a schedule's
# (``server.UI_SOURCE``, ``VOICE_SOURCE``, ``TEAM_SOURCE``, ``SCHEDULE_SOURCE``, which the store cannot import).
_OWNER_SOURCES: tuple[str, ...] = ("ui", "voice", "team", "schedule")
_CHAT_SOURCE: str = "ui"
# What a steer that carries the owner's answer to a run's question starts with (``agent.manager``): an answer, not a
# correction.
_ANSWER_PREFIX: str = "Answer to your question “"
# The event names of items 2303 (``agent.first_text``, ``events``), which the store cannot import.
_FIRST_TEXT: str = "first_text"
_RETRIED: str = "retried"
_DAEMON_READY: str = "daemon_ready"


class DailyMetric(FrozenModel):
    """One number of one day: see the module's docstring for the names."""

    day: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    name: str = Field(min_length=1, max_length=64)
    dim: str = Field(max_length=200)
    value: float
    n: int = Field(ge=0)


class DayRun(FrozenModel):
    """What the day's numbers read of a run (of the runs table or of the ledger of deleted chats)."""

    id: str
    source: str
    model: str
    status: str
    end_reason: str | None
    parent_run_id: str | None
    created_at: float
    finished_at: float | None
    tokens: int


class DayCall(FrozenModel):
    """What the day's numbers read of a step's model call: its model, input and cached tokens."""

    model: str
    input_tokens: int
    cached_tokens: int


class DayFacts(FrozenModel):
    """What one day held, as :func:`read_day` reads it: its runs, the step calls, the perf samples, the first words
    seen, the starts, the final goal checks and the counts of the rest."""

    runs: tuple[DayRun, ...]
    calls: tuple[DayCall, ...]
    samples: tuple[PerfSample, ...]
    first_text: tuple[tuple[str, float], ...]
    ready: tuple[float, ...]
    goal_checks: tuple[str, ...]
    retries: int
    steers: int
    questions: int
    thumbs_down: int
    stalls: int
    queue_holds: int
    tool_calls: int
    tool_errors: int


def day_bounds(day: date, zone: ZoneInfo) -> tuple[float, float]:
    """The epoch seconds ``day`` begins and ends at in ``zone`` (a day of 23 or 25 hours at a change of the clocks)."""
    start: datetime = datetime(day.year, day.month, day.day, tzinfo=zone)
    following: date = day + timedelta(days=1)
    end: datetime = datetime(following.year, following.month, following.day, tzinfo=zone)
    return start.timestamp(), end.timestamp()


def local_day(at: float, zone: ZoneInfo) -> date:
    return datetime.fromtimestamp(at, zone).date()


def days_due(last: date | None, first_seen: float | None, now: float, zone: ZoneInfo) -> list[date]:
    """The days to read at ``now``: each whole day after ``last``, the newest one read, up to yesterday. With none
    read, from the day of the first thing the store holds (``first_seen``), at most :data:`FIRST_DAYS` back; none when
    the store holds nothing. Pure."""
    yesterday: date = local_day(now, zone) - timedelta(days=1)
    if last is not None:
        begin: date = last + timedelta(days=1)
    elif first_seen is not None:
        begin = max(local_day(first_seen, zone), yesterday - timedelta(days=FIRST_DAYS - 1))
    else:
        return []
    return [begin + timedelta(days=offset) for offset in range((yesterday - begin).days + 1)]


def _row(day: str, name: str, dim: str, value: float, n: int) -> DailyMetric:
    return DailyMetric(day=day, name=name, dim=dim, value=round(value, 4), n=n)


def _spread(day: str, name: str, dim: str, values: Sequence[float]) -> list[DailyMetric]:
    """The 50th and 95th percentiles of ``values`` as ``<name>_p50`` and ``<name>_p95``; nothing for no values."""
    if not values:
        return []
    ordered: list[float] = sorted(values)
    return [
        _row(day, f"{name}_p50", dim, percentile(ordered, 50), len(ordered)),
        _row(day, f"{name}_p95", dim, percentile(ordered, 95), len(ordered)),
    ]


def _by_dim(day: str, name: str, pairs: Iterable[tuple[str, float]]) -> list[DailyMetric]:
    """The spread of ``pairs`` (dim, value) for each dim and for all of them (``""``)."""
    grouped: dict[str, list[float]] = defaultdict(list)
    for dim, value in pairs:
        grouped[dim].append(value)
    rows: list[DailyMetric] = _spread(day, name, "", [value for values in grouped.values() for value in values])
    for dim in sorted(grouped):
        rows.extend(_spread(day, name, dim, grouped[dim]))
    return rows


def _counts(day: str, name: str, counted: Counter[str]) -> list[DailyMetric]:
    total: int = sum(counted.values())
    return [_row(day, name, dim, count, count) for dim, count in sorted(counted.items())] + (
        [_row(day, name, "", total, total)] if counted else []
    )


def _speed(day: str, facts: DayFacts) -> list[DailyMetric]:
    rows: list[DailyMetric] = _by_dim(day, "first_text", facts.first_text)
    rows.extend(
        _by_dim(
            day,
            "first_token",
            ((sample.name, sample.seconds) for sample in facts.samples if sample.stage == "first_token"),
        )
    )
    gaps: list[float] = sorted(sample.seconds for sample in facts.samples if sample.stage == "gap_daemon")
    if gaps:
        rows.append(_row(day, "gap_daemon_p95", "", percentile(gaps, 95), len(gaps)))
    done: list[float] = sorted(
        run.finished_at - run.created_at
        for run in facts.runs
        if run.source == _CHAT_SOURCE and run.parent_run_id is None and run.status == "done" and run.finished_at
    )
    if done:
        rows.append(_row(day, "run_done_p50", "", percentile(done, 50), len(done)))
    if facts.ready:
        rows.append(_row(day, "daemon_ready_max", "", max(facts.ready), len(facts.ready)))
    return rows


def _smart(day: str, facts: DayFacts) -> list[DailyMetric]:
    endings: Counter[str] = Counter(
        run.end_reason or run.status
        for run in facts.runs
        if run.source in _OWNER_SOURCES and run.parent_run_id is None and run.finished_at is not None
    )
    rows: list[DailyMetric] = _counts(day, "ending", endings)
    checks: Counter[str] = Counter(facts.goal_checks)
    rows.extend(_counts(day, "goal_check", checks))
    if checks:
        total: int = sum(checks.values())
        rows.append(_row(day, "achieved_share", "", checks["achieved"] / total, total))
    for name, count in (
        ("retries", facts.retries),
        ("steers", facts.steers),
        ("questions", facts.questions),
        ("thumbs_down", facts.thumbs_down),
    ):
        rows.append(_row(day, name, "", count, count))
    return rows


def _fluid(day: str, facts: DayFacts) -> list[DailyMetric]:
    return [
        _row(day, "stalls", "", facts.stalls, facts.stalls),
        _row(day, "queue_holds", "", facts.queue_holds, facts.queue_holds),
        _row(day, "tool_errors", "", facts.tool_errors, facts.tool_calls),
    ]


def _owner_goal_tokens(runs: tuple[DayRun, ...], roots: list[DayRun]) -> int:
    """Count the tokens of the day's owner goals and their descendants among the day's runs."""
    children: dict[str, list[DayRun]] = defaultdict(list)
    for run in runs:
        if run.parent_run_id is not None:
            children[run.parent_run_id].append(run)
    pending: list[DayRun] = list(roots)
    total: int = 0
    while pending:
        run = pending.pop()
        total += run.tokens
        pending.extend(children[run.id])
    return total


def _cost(day: str, facts: DayFacts) -> list[DailyMetric]:
    rows: list[DailyMetric] = []
    owners: list[DayRun] = [run for run in facts.runs if run.parent_run_id is None and run.source in _OWNER_SOURCES]
    goals: int = sum(1 for run in owners if run.status == "done")
    if goals:
        owned: int = _owner_goal_tokens(facts.runs, owners)
        rows.append(_row(day, "tokens_per_done", "", owned / goals, goals))
    by_source: Counter[str] = Counter()
    for run in facts.runs:
        by_source[run.source] += run.tokens
    spent: int = sum(by_source.values())
    rows.extend(_row(day, "tokens", source, tokens, tokens) for source, tokens in sorted(by_source.items()))
    rows.append(_row(day, "tokens", "", spent, spent))
    read: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    for call in facts.calls:
        for key in (call.model, ""):
            read[key][0] += call.input_tokens
            read[key][1] += call.cached_tokens
            read[key][2] += 1
    rows.extend(
        _row(day, "cache_share", model, cached / sent, calls)
        for model, (sent, cached, calls) in sorted(read.items())
        if sent > 0
    )
    return rows


def day_metrics(day: date, facts: DayFacts) -> tuple[DailyMetric, ...]:
    """The rows of ``day`` from what it held. Pure."""
    label: str = day.isoformat()
    sources: Counter[str] = Counter(run.source for run in facts.runs)
    rows: list[DailyMetric] = [_row(label, "runs", "", len(facts.runs), len(facts.runs))]
    rows.extend(_row(label, "runs", source, count, count) for source, count in sorted(sources.items()))
    for part in (_speed, _smart, _fluid, _cost):
        rows.extend(part(label, facts))
    return tuple(rows)


# The runs created in the day, with those of deleted chats the ledger keeps (a run is in one of the two, never both).
_RUNS_SQL: str = (
    "SELECT id, source, model, status, end_reason, parent_run_id, created_at, finished_at,"
    " input_tokens + output_tokens FROM runs WHERE created_at >= ? AND created_at < ?"
    " UNION ALL SELECT id, source, model, status, end_reason, parent_run_id, created_at, finished_at,"
    " input_tokens + output_tokens FROM run_ledger WHERE created_at >= ? AND created_at < ?"
)
_CALLS_SQL: str = (
    "SELECT json_extract(data, '$.model'), COALESCE(json_extract(data, '$.input_tokens'), 0),"
    " COALESCE(json_extract(data, '$.cached_tokens'), 0) FROM events WHERE kind = ? AND ts >= ? AND ts < ?"
    " AND json_extract(data, '$.purpose') = 'step' AND json_extract(data, '$.error') IS NULL"
)
_FIRST_TEXT_SQL: str = (
    "SELECT json_extract(data, '$.model'), json_extract(data, '$.seconds') FROM events"
    " WHERE kind = ? AND ts >= ? AND ts < ? AND json_type(data, '$.seconds') IN ('real', 'integer')"
)
_READY_SQL: str = (
    "SELECT json_extract(data, '$.seconds') FROM events WHERE kind = ? AND ts >= ? AND ts < ?"
    " AND json_type(data, '$.seconds') IN ('real', 'integer')"
)
_CHECKS_SQL: str = (
    "SELECT json_extract(data, '$.decision') FROM events WHERE kind = 'goal_check' AND ts >= ? AND ts < ?"
    " AND json_extract(data, '$.final') = 1 AND json_type(data, '$.decision') = 'text'"
)
_COUNT_SQL: str = "SELECT COUNT(*) FROM events WHERE kind = ? AND ts >= ? AND ts < ?"
_STEERS_SQL: str = (
    "SELECT COUNT(*) FROM events WHERE kind = 'steer' AND ts >= ? AND ts < ?"
    " AND json_extract(data, '$.vouches') IS NULL AND substr(json_extract(data, '$.text'), 1, ?) != ?"
)
_THUMBS_SQL: str = (
    "SELECT COUNT(*) FROM reactions WHERE created_at >= ? AND created_at < ?"
    " AND reaction = 'wrong' AND removed_at IS NULL"
)
_HOLDS_SQL: str = "SELECT COUNT(*) FROM queue_holds WHERE held_at >= ? AND held_at < ?"
_TOOLS_SQL: str = (
    "SELECT COALESCE(SUM(kind = 'tool_call'), 0),"
    f" COALESCE(SUM(kind = 'tool_result' AND {failed_result_sql('data')}), 0)"
    " FROM events WHERE kind IN ('tool_call', 'tool_result') AND ts >= ? AND ts < ?"
)


def _number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise StoreError("a number of the day's events is not a number", {"value": repr(value)[:80]})
    return float(value)


def _count(connection: sqlite3.Connection, sql: str, params: Sequence[object]) -> int:
    row: tuple[object, ...] | None = connection.execute(sql, params).fetchone()
    return 0 if row is None else int(_number(row[0]))


def _samples(events: Sequence[PerfEvent]) -> tuple[PerfSample, ...]:
    by_run: dict[str, list[PerfEvent]] = defaultdict(list)
    for event in events:
        by_run[event.run_id].append(event)
    return tuple(sample for run_events in by_run.values() for sample in run_samples(run_events))


def _facts(connection: sqlite3.Connection, start: float, end: float) -> DayFacts:
    span: tuple[float, float] = (start, end)
    runs: tuple[DayRun, ...] = tuple(
        DayRun(
            id=str(row[0]),
            source=str(row[1]),
            model=str(row[2]),
            status=str(row[3]),
            end_reason=None if row[4] is None else str(row[4]),
            parent_run_id=None if row[5] is None else str(row[5]),
            created_at=_number(row[6]),
            finished_at=None if row[7] is None else _number(row[7]),
            tokens=int(_number(row[8])),
        )
        for row in connection.execute(_RUNS_SQL, (*span, *span)).fetchall()
    )
    calls: tuple[DayCall, ...] = tuple(
        DayCall(model=str(row[0]), input_tokens=int(_number(row[1])), cached_tokens=int(_number(row[2])))
        for row in connection.execute(_CALLS_SQL, (CALL_EVENT, *span)).fetchall()
    )
    tools: tuple[object, ...] = connection.execute(_TOOLS_SQL, span).fetchone() or (0, 0)
    return DayFacts(
        runs=runs,
        calls=calls,
        samples=_samples(perf_events(connection, start, end)),
        first_text=tuple(
            (str(row[0]), _number(row[1])) for row in connection.execute(_FIRST_TEXT_SQL, (_FIRST_TEXT, *span))
        ),
        ready=tuple(_number(row[0]) for row in connection.execute(_READY_SQL, (_DAEMON_READY, *span))),
        goal_checks=tuple(str(row[0]) for row in connection.execute(_CHECKS_SQL, span)),
        retries=_count(connection, _COUNT_SQL, (_RETRIED, *span)),
        steers=_count(connection, _STEERS_SQL, (*span, len(_ANSWER_PREFIX), _ANSWER_PREFIX)),
        questions=_count(connection, _COUNT_SQL, ("question_left", *span)),
        thumbs_down=_count(connection, _THUMBS_SQL, span),
        stalls=_count(connection, _COUNT_SQL, ("stall", *span)),
        queue_holds=_count(connection, _HOLDS_SQL, span),
        tool_calls=int(_number(tools[0])),
        tool_errors=int(_number(tools[1])),
    )


def read_day(database: Path, day: date, zone: ZoneInfo, until: float) -> tuple[DailyMetric, ...]:
    """The rows of ``day`` (local to ``zone``), read up to ``until`` (the day's end, or now for today) on a read-only
    connection. Blocking."""
    start, end = day_bounds(day, zone)
    try:
        with closing(sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True, timeout=_BUSY_TIMEOUT_S)) as connection:
            facts: DayFacts = _facts(connection, start, min(end, until))
    except sqlite3.Error as error:
        raise StoreError(
            "the day's numbers could not be read",
            {"database": str(database), "day": day.isoformat(), "error": str(error)},
        ) from error
    return day_metrics(day, facts)


def metrics_line(row: DailyMetric) -> str:
    """One line of :data:`METRICS_FILE`."""
    return json.dumps(row.model_dump(mode="json"), ensure_ascii=False, separators=(",", ":"))


def append_metrics(path: Path, rows: Sequence[DailyMetric]) -> None:
    """Add ``rows`` to the end of the file at ``path``, made private when new (only the owner reads it); a file iCloud
    left dataless is downloaded first (:mod:`dotagent.core.dataless`). Blocking."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with materializing(), path.open("a", encoding="utf-8") as handle:
        handle.write("".join(f"{metrics_line(row)}\n" for row in rows))
    path.chmod(0o600)


def read_metrics(path: Path) -> tuple[DailyMetric, ...]:
    """The rows the file at ``path`` keeps, the last of each day, name and dim winning; none for a file that is not
    there. A line that is no row raises, naming the line. Blocking."""
    try:
        with materializing():
            text: str = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ()
    kept: dict[tuple[str, str, str], DailyMetric] = {}
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row: DailyMetric = DailyMetric.model_validate_json(line)
        except ValidationError as error:
            raise StoreError(
                "a line of the daily numbers' file is not a row",
                {"path": str(path), "line": number, "error": str(error)},
            ) from error
        kept[(row.day, row.name, row.dim)] = row
    return tuple(kept.values())


def as_day(text: str) -> date:
    return date.fromisoformat(text)
