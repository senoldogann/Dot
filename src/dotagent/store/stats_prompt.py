"""The baseline of the prompt and tool diet (item 3006): what the owner's runs carried to their models, which tools they
used, which tool groups they turned on while they ran, how much of their input the provider's cache served and how long
the first call and the first word took, each cut by source, harness, provider, mode and approvals. ``dotx stats
prompt`` prints it and writes it as JSON. The design (item 3005) measures every step of the diet before and after
against this one report, so it counts runs and not calls, covers every source (the owner's chats, schedules, helpers,
initiative runs, reviews) and every harness, and does not pool the providers.

The database is opened read-only (``mode=ro``) and no part of a message is read. Two guards hold that, and a test runs
the whole report against a store full of canary text:

* the connection carries an authorizer that refuses every column but the ones named in :data:`_READABLE`: no message,
  no goal, no run result, no note, no draft can be selected, whatever a query says;
* of ``events.data``, which holds a run's text as well as its numbers, a query takes only what ``json_extract`` and
  ``json_each`` name: tool names, group names, numbers, and one yes-or-no test of whether a tool's result begins with
  the fixed words Dot writes for arguments that did not fit.

Pure but for :func:`collect_baseline`: the rows are read once, and everything after is counting."""

import json
import math
import sqlite3
import statistics
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from dotagent.agent.cache_report import (
    CacheCell,
    CacheShare,
    CellCall,
    cache_cells,
    cache_share,
    harness_of,
    provider_of,
)
from dotagent.core.errors import StoreError
from dotagent.core.text import CHARS_PER_TOKEN
from dotagent.core.types import FrozenModel
from dotagent.llm.calls import CALL_EVENT
from dotagent.llm.types import INVALID_ARGUMENTS_KEY
from dotagent.store.provenance import REVIEW_RUN
from dotagent.store.stats import REJECTED_PREFIX
from dotagent.tools.groups import GROUPS_EVENT, group_of

# The version of the JSON the report is written as; a change of its fields moves it.
SCHEMA_VERSION: int = 1
_BUSY_TIMEOUT_S: float = 30.0
# The event the first step of a run records of what it carries (:mod:`dotagent.agent.context_parts`).
CONTEXT_EVENT: str = "context_parts"
# The run's own model calls, the ones its steps are (``CallPurpose``): a title, a recap or a judge is another call.
STEP_PURPOSE: str = "step"
# The cuts of the report, in the order they are printed: the column of ``runs`` each is read from.
DIMENSIONS: tuple[str, ...] = ("source", "harness", "provider", "mode", "approvals")
# Which part of a nearest-rank spread is the slow end.
_SLOW: float = 0.9

# What a connection may read, table by table (see the module's text). ``events.data`` is read through JSON functions.
_READABLE: dict[str, frozenset[str]] = {
    "runs": frozenset({"id", "source", "mode", "approvals", "model", "status", "created_at"}),
    "events": frozenset({"id", "run_id", "ts", "kind", "data"}),
    "reactions": frozenset({"run_id", "reaction", "removed_at"}),
    # The table-valued function that sums the sizes of a ``context_parts`` event (it can read no column of its own).
    "json_each": frozenset({"value"}),
}

_WINDOW: str = "r.created_at >= :since AND r.created_at < :until AND e.ts >= :since"
_RUNS_SQL: str = """
SELECT r.id, r.source, r.mode, r.approvals, r.model, r.status, r.created_at
FROM runs AS r WHERE r.created_at >= :since AND r.created_at < :until
"""
# The sizes a run's first step recorded: its system prompt, its tools and its conversation in characters (the sum of
# the parts, the heading of no section is read), the estimate of the whole request in tokens, the tools offered.
_CONTEXT_SQL: str = f"""
SELECT e.run_id,
       (SELECT COALESCE(SUM(p.value), 0) FROM json_each(e.data, '$.system') AS p),
       (SELECT COALESCE(SUM(p.value), 0) FROM json_each(e.data, '$.tools') AS p),
       (SELECT COALESCE(SUM(p.value), 0) FROM json_each(e.data, '$.history') AS p),
       json_extract(e.data, '$.tokens'), json_extract(e.data, '$.tools_offered')
FROM events AS e JOIN runs AS r ON r.id = e.run_id
WHERE e.kind = :context AND {_WINDOW}
ORDER BY e.id
"""
# The groups a run started with and each turn-on: the names of the groups, as JSON arrays.
_GROUPS_SQL: str = f"""
SELECT e.run_id, json_extract(e.data, '$.step'), json_extract(e.data, '$.on'), json_extract(e.data, '$.turned_on')
FROM events AS e JOIN runs AS r ON r.id = e.run_id
WHERE e.kind = :groups AND {_WINDOW}
ORDER BY e.id
"""
# One row per run and tool: the calls it made of it (the tool's name only; its arguments are not read).
_TOOLS_SQL: str = f"""
SELECT e.run_id, json_extract(e.data, '$.tool'), COUNT(*)
FROM events AS e JOIN runs AS r ON r.id = e.run_id
WHERE e.kind = 'tool_call' AND {_WINDOW}
GROUP BY e.run_id, json_extract(e.data, '$.tool')
"""
# One row per run: its tool calls, those whose arguments were not JSON, and the results that began with the words
# Dot writes for arguments that did not fit the tool (a turn lost each); the text itself stays in the database.
_ARGUMENTS_SQL: str = f"""
SELECT e.run_id,
       COALESCE(SUM(e.kind = 'tool_call'), 0),
       COALESCE(SUM(e.kind = 'tool_call' AND json_type(e.data, :invalid) IS NOT NULL), 0),
       COALESCE(SUM(e.kind = 'tool_result'
                    AND substr(json_extract(e.data, '$.text'), 1, :prefix_length) = :prefix), 0)
FROM events AS e JOIN runs AS r ON r.id = e.run_id
WHERE e.kind IN ('tool_call', 'tool_result') AND {_WINDOW}
GROUP BY e.run_id
"""
_CALLS_SQL: str = f"""
SELECT e.run_id, e.ts, json_extract(e.data, '$.purpose'), json_extract(e.data, '$.model'),
       json_extract(e.data, '$.seconds'), json_extract(e.data, '$.first_token_seconds'),
       json_extract(e.data, '$.input_tokens'), json_extract(e.data, '$.cached_tokens'),
       json_extract(e.data, '$.cache_write_tokens'), json_extract(e.data, '$.error') IS NULL
FROM events AS e JOIN runs AS r ON r.id = e.run_id
WHERE e.kind = :call AND {_WINDOW}
ORDER BY e.id
"""
# The runs the owner marked "wrong" and has not taken back.
_WRONG_SQL: str = """
SELECT x.run_id FROM reactions AS x JOIN runs AS r ON r.id = x.run_id
WHERE x.reaction = 'wrong' AND x.removed_at IS NULL AND r.created_at >= :since AND r.created_at < :until
"""


class RunRow(FrozenModel):
    """A run of the window: where it came from, how it was set and what it ran on."""

    run_id: str
    source: str
    mode: str
    approvals: str
    model: str
    status: str
    created_at: float


class ContextRow(FrozenModel):
    """What a run's first step carried, in characters and the estimate's tokens."""

    system_chars: int
    tools_chars: int
    history_chars: int
    request_tokens: int
    tools_offered: int


class GroupsRow(FrozenModel):
    """A ``tool_groups`` event: the step, the groups on after it and the groups it turned on."""

    step: int
    on: tuple[str, ...]
    turned_on: tuple[str, ...]


class ArgumentsRow(FrozenModel):
    """A run's tool calls, those with arguments that were not JSON, and the results that refused arguments."""

    tool_calls: int
    invalid_json: int
    rejected: int


class CallRow(FrozenModel):
    """A model call of a run: when its event was written (the call had ended), its seconds and its tokens."""

    ts: float
    purpose: str
    model: str
    seconds: float | None
    first_token_seconds: float | None
    input_tokens: int
    cached_tokens: int
    cache_write_tokens: int
    answered: bool


class Rows(FrozenModel):
    """Everything the report is drawn from, as the store returned it."""

    runs: tuple[RunRow, ...]
    contexts: dict[str, ContextRow]
    groups: dict[str, tuple[GroupsRow, ...]]
    tools: dict[str, dict[str, int]]
    arguments: dict[str, ArgumentsRow]
    calls: dict[str, tuple[CallRow, ...]]
    wrong: dict[str, int]


def authorize(action: int, table: str | None, column: str | None, *_: object) -> int:
    """The connection's authorizer: a read of a column outside :data:`_READABLE` is refused, and so is every write.
    A table's own row count (no column named) is allowed for the tables that may be read."""
    if action == sqlite3.SQLITE_READ:
        allowed: frozenset[str] | None = _READABLE.get(table or "")
        return sqlite3.SQLITE_OK if allowed is not None and (not column or column in allowed) else sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK if action in _PERMITTED else sqlite3.SQLITE_DENY


# What a read-only report does besides reading columns: select, call functions (json_extract...), read the
# table-valued ``json_each`` and a subquery's recursion. Every other action (an insert, a pragma, an attach) is refused.
_PERMITTED: frozenset[int] = frozenset({sqlite3.SQLITE_SELECT, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE})


def open_read_only(database: Path) -> sqlite3.Connection:
    """A read-only connection to ``database`` (``mode=ro``) whose authorizer is :func:`authorize`."""
    connection: sqlite3.Connection = sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True, timeout=_BUSY_TIMEOUT_S)
    connection.set_authorizer(authorize)
    return connection


def _text(value: object) -> str:
    return "" if value is None else str(value)


def _number(value: object) -> float | None:
    return float(value) if isinstance(value, int | float) else None


def _count(value: object) -> int:
    number: float | None = _number(value)
    return 0 if number is None else int(number)


def _names(value: object) -> tuple[str, ...]:
    """The group names of a JSON array a query returned (nothing for any other value)."""
    if not isinstance(value, str):
        return ()
    listed: object = json.loads(value)
    return tuple(item for item in listed if isinstance(item, str)) if isinstance(listed, list) else ()


def _runs(connection: sqlite3.Connection, bounds: Mapping[str, float]) -> tuple[RunRow, ...]:
    return tuple(
        RunRow(
            run_id=_text(row[0]),
            source=_text(row[1]),
            mode=_text(row[2]),
            approvals=_text(row[3]),
            model=_text(row[4]),
            status=_text(row[5]),
            created_at=float(row[6]),
        )
        for row in connection.execute(_RUNS_SQL, bounds)
    )


def _contexts(connection: sqlite3.Connection, bounds: Mapping[str, float]) -> dict[str, ContextRow]:
    found: dict[str, ContextRow] = {}
    for row in connection.execute(_CONTEXT_SQL, {**bounds, "context": CONTEXT_EVENT}):
        found.setdefault(
            str(row[0]),
            ContextRow(
                system_chars=_count(row[1]),
                tools_chars=_count(row[2]),
                history_chars=_count(row[3]),
                request_tokens=_count(row[4]),
                tools_offered=_count(row[5]),
            ),
        )
    return found


def _groups(connection: sqlite3.Connection, bounds: Mapping[str, float]) -> dict[str, tuple[GroupsRow, ...]]:
    found: dict[str, list[GroupsRow]] = defaultdict(list)
    for row in connection.execute(_GROUPS_SQL, {**bounds, "groups": GROUPS_EVENT}):
        found[str(row[0])].append(GroupsRow(step=_count(row[1]), on=_names(row[2]), turned_on=_names(row[3])))
    return {run_id: tuple(events) for run_id, events in found.items()}


def _tools(connection: sqlite3.Connection, bounds: Mapping[str, float]) -> dict[str, dict[str, int]]:
    found: dict[str, dict[str, int]] = defaultdict(dict)
    for run_id, tool, calls in connection.execute(_TOOLS_SQL, bounds):
        if isinstance(tool, str) and tool:
            found[str(run_id)][tool] = _count(calls)
    return dict(found)


def _arguments(connection: sqlite3.Connection, bounds: Mapping[str, float]) -> dict[str, ArgumentsRow]:
    parameters: dict[str, object] = {
        **bounds,
        "invalid": f"$.args.{INVALID_ARGUMENTS_KEY}",
        "prefix": REJECTED_PREFIX,
        "prefix_length": len(REJECTED_PREFIX),
    }
    return {
        str(row[0]): ArgumentsRow(tool_calls=_count(row[1]), invalid_json=_count(row[2]), rejected=_count(row[3]))
        for row in connection.execute(_ARGUMENTS_SQL, parameters)
    }


def _calls(connection: sqlite3.Connection, bounds: Mapping[str, float]) -> dict[str, tuple[CallRow, ...]]:
    found: dict[str, list[CallRow]] = defaultdict(list)
    for row in connection.execute(_CALLS_SQL, {**bounds, "call": CALL_EVENT}):
        found[str(row[0])].append(
            CallRow(
                ts=float(row[1]),
                purpose=_text(row[2]),
                model=_text(row[3]),
                seconds=_number(row[4]),
                first_token_seconds=_number(row[5]),
                input_tokens=_count(row[6]),
                cached_tokens=_count(row[7]),
                cache_write_tokens=_count(row[8]),
                answered=row[9] == 1,
            )
        )
    return {run_id: tuple(calls) for run_id, calls in found.items()}


def _wrong(connection: sqlite3.Connection, bounds: Mapping[str, float]) -> dict[str, int]:
    return dict(Counter(str(row[0]) for row in connection.execute(_WRONG_SQL, bounds)))


def read_rows(database: Path, since: float, until: float) -> Rows:
    """The runs created from ``since`` to ``until`` (exclusive) and what they recorded, on a read-only connection with
    the authorizer. Blocking."""
    bounds: dict[str, float] = {"since": since, "until": until}
    try:
        with closing(open_read_only(database)) as connection:
            return Rows(
                runs=_runs(connection, bounds),
                contexts=_contexts(connection, bounds),
                groups=_groups(connection, bounds),
                tools=_tools(connection, bounds),
                arguments=_arguments(connection, bounds),
                calls=_calls(connection, bounds),
                wrong=_wrong(connection, bounds),
            )
    except (sqlite3.Error, ValueError) as error:
        raise StoreError(
            "the run history could not be read", {"database": str(database), "error": str(error)}
        ) from error


class RunFacts(FrozenModel):
    """Everything the report counts of one run."""

    run: RunRow
    provider: str
    harness: str
    context: ContextRow | None
    groups_recorded: bool
    started_on: tuple[str, ...]
    turned_on: tuple[str, ...]
    tools: dict[str, int]
    arguments: ArgumentsRow
    calls: tuple[CallRow, ...]
    wrong: int

    def value_of(self, dimension: str) -> str:
        """The key of this run in a cut: its source, harness, provider, mode or approvals."""
        match dimension:
            case "source":
                return self.run.source
            case "harness":
                return self.harness
            case "provider":
                return self.provider
            case "mode":
                return self.run.mode
            case _:
                return self.run.approvals


def facts_of(rows: Rows) -> tuple[RunFacts, ...]:
    """One :class:`RunFacts` for each run of ``rows``, in the order the store returned them."""
    return tuple(_facts(run, rows) for run in rows.runs)


def _facts(run: RunRow, rows: Rows) -> RunFacts:
    events: tuple[GroupsRow, ...] = rows.groups.get(run.run_id, ())
    return RunFacts(
        run=run,
        provider=provider_of(run.model),
        harness=harness_of(run.model),
        context=rows.contexts.get(run.run_id),
        groups_recorded=any(event.step == 0 for event in events),
        started_on=next((event.on for event in events if event.step == 0), ()),
        turned_on=tuple(group for event in events if event.step > 0 for group in event.turned_on),
        tools=rows.tools.get(run.run_id, {}),
        arguments=rows.arguments.get(run.run_id, ArgumentsRow(tool_calls=0, invalid_json=0, rejected=0)),
        calls=rows.calls.get(run.run_id, ()),
        wrong=rows.wrong.get(run.run_id, 0),
    )


class Spread(FrozenModel):
    """``n`` values summed up: their median, mean and slow end (the nearest rank at 90 %); ``None`` for none."""

    n: int
    median: float | None
    mean: float | None
    p90: float | None


def spread(values: Iterable[float]) -> Spread:
    """The :class:`Spread` of ``values``, rounded to three places."""
    ordered: list[float] = sorted(values)
    if not ordered:
        return Spread(n=0, median=None, mean=None, p90=None)
    return Spread(
        n=len(ordered),
        median=round(statistics.median(ordered), 3),
        mean=round(statistics.fmean(ordered), 3),
        p90=round(ordered[max(0, math.ceil(_SLOW * len(ordered)) - 1)], 3),
    )


class ContextSlice(FrozenModel):
    """What the first step carried, over the runs that recorded it. ``tools_tokens`` is the tools' characters in the
    tokens Dot's estimate counts (:data:`dotagent.core.text.CHARS_PER_TOKEN`)."""

    snapshots: int
    system_chars: Spread
    tools_chars: Spread
    tools_tokens: Spread
    tools_offered: Spread
    request_tokens: Spread


class TurnOnSlice(FrozenModel):
    """The tool groups turned on while runs worked, over the runs that recorded their groups. A run on a program
    (the Claude plan's, OpenCode) records none, so it is not in ``runs_recorded``."""

    runs_recorded: int
    runs_with_turn_on: int
    turn_ons: int
    share: float | None


class TimingSlice(FrozenModel):
    """Seconds from a run's start to its first step call and to the first word of its reply, over the runs that had a
    step call that answered (the first word where the call measured one)."""

    first_call_s: Spread
    first_word_s: Spread


class ArgumentsSlice(FrozenModel):
    """Tool calls whose arguments did not hold up: not JSON, or JSON that did not fit the tool. ``rate`` is their sum
    over the tool calls."""

    tool_calls: int
    invalid_json: int
    rejected: int
    rate: float | None


class WrongSlice(FrozenModel):
    """The runs the owner marked "wrong", as a count and per 100 runs of the slice."""

    runs: int
    per_100_runs: float | None


class Slice(FrozenModel):
    """Every column of the report for the runs of one key of one cut. ``cache`` is over the runs' step calls."""

    key: str
    runs: int
    context: ContextSlice
    turn_ons: TurnOnSlice
    timing: TimingSlice
    arguments: ArgumentsSlice
    cache: CacheShare
    wrong: WrongSlice


def _first_step(calls: Sequence[CallRow]) -> CallRow | None:
    return next(
        (call for call in calls if call.purpose == STEP_PURPOSE and call.answered and call.seconds is not None), None
    )


def _context_slice(runs: Sequence[RunFacts]) -> ContextSlice:
    seen: list[ContextRow] = [facts.context for facts in runs if facts.context is not None]
    return ContextSlice(
        snapshots=len(seen),
        system_chars=spread(row.system_chars for row in seen),
        tools_chars=spread(row.tools_chars for row in seen),
        tools_tokens=spread(row.tools_chars / CHARS_PER_TOKEN for row in seen),
        tools_offered=spread(row.tools_offered for row in seen),
        request_tokens=spread(row.request_tokens for row in seen),
    )


def _turn_on_slice(runs: Sequence[RunFacts]) -> TurnOnSlice:
    recorded: list[RunFacts] = [facts for facts in runs if facts.groups_recorded]
    with_turn_on: int = sum(1 for facts in recorded if facts.turned_on)
    return TurnOnSlice(
        runs_recorded=len(recorded),
        runs_with_turn_on=with_turn_on,
        turn_ons=sum(len(facts.turned_on) for facts in recorded),
        share=None if not recorded else round(with_turn_on / len(recorded), 4),
    )


def _timing_slice(runs: Sequence[RunFacts]) -> TimingSlice:
    first_call: list[float] = []
    first_word: list[float] = []
    for facts in runs:
        step: CallRow | None = _first_step(facts.calls)
        if step is None or step.seconds is None:
            continue
        asked: float = step.ts - step.seconds - facts.run.created_at
        first_call.append(max(0.0, asked))
        if step.first_token_seconds is not None:
            first_word.append(max(0.0, asked + step.first_token_seconds))
    return TimingSlice(first_call_s=spread(first_call), first_word_s=spread(first_word))


def _arguments_slice(runs: Sequence[RunFacts]) -> ArgumentsSlice:
    calls: int = sum(facts.arguments.tool_calls for facts in runs)
    invalid: int = sum(facts.arguments.invalid_json for facts in runs)
    rejected: int = sum(facts.arguments.rejected for facts in runs)
    return ArgumentsSlice(
        tool_calls=calls,
        invalid_json=invalid,
        rejected=rejected,
        rate=None if calls == 0 else round((invalid + rejected) / calls, 5),
    )


def cell_calls(runs: Iterable[RunFacts], *, steps_only: bool) -> list[CellCall]:
    """The model calls of ``runs`` that answered, as the cache split reads them: the steps' only, or every purpose's."""
    return [
        CellCall(
            model=call.model,
            input_tokens=call.input_tokens,
            cached_tokens=call.cached_tokens,
            cache_write_tokens=call.cache_write_tokens,
        )
        for facts in runs
        for call in facts.calls
        if call.answered and (call.purpose == STEP_PURPOSE or not steps_only)
    ]


def slice_of(key: str, runs: Sequence[RunFacts]) -> Slice:
    """The report's columns for ``runs``, which are the runs of ``key`` in one cut."""
    wrong: int = sum(1 for facts in runs if facts.wrong)
    return Slice(
        key=key,
        runs=len(runs),
        context=_context_slice(runs),
        turn_ons=_turn_on_slice(runs),
        timing=_timing_slice(runs),
        arguments=_arguments_slice(runs),
        cache=cache_share(cell_calls(runs, steps_only=True)),
        wrong=WrongSlice(runs=wrong, per_100_runs=None if not runs else round(100 * wrong / len(runs), 2)),
    )


def cut(dimension: str, runs: Sequence[RunFacts]) -> tuple[Slice, ...]:
    """``runs`` cut by ``dimension`` (one of :data:`DIMENSIONS`): a slice for each key, the keys with the most runs
    first."""
    members: dict[str, list[RunFacts]] = defaultdict(list)
    for facts in runs:
        members[facts.value_of(dimension)].append(facts)
    ordered: list[tuple[str, list[RunFacts]]] = sorted(members.items(), key=lambda item: (-len(item[1]), item[0]))
    return tuple(slice_of(key, group) for key, group in ordered)


class ToolRuns(FrozenModel):
    """A tool, the group it is in, the runs that called it, its calls and the share of the scope's runs that did."""

    tool: str
    group: str
    runs: int
    calls: int
    share: float


class ToolUse(FrozenModel):
    """The tools the runs of one scope called, most runs first. ``runs`` are the runs of the scope; reviews are left
    out (their calls are the reviewers', not the owner's work)."""

    scope: str
    runs: int
    tools: tuple[ToolRuns, ...]


def tool_use(scope: str, runs: Sequence[RunFacts]) -> ToolUse:
    """The tools of ``runs``, each counted once for a run however often the run called it."""
    by_runs: Counter[str] = Counter()
    by_calls: Counter[str] = Counter()
    for facts in runs:
        by_runs.update(facts.tools.keys())
        by_calls.update(facts.tools)
    ranked: list[str] = sorted(by_runs, key=lambda tool: (-by_runs[tool], tool))
    return ToolUse(
        scope=scope,
        runs=len(runs),
        tools=tuple(
            ToolRuns(tool=tool, group=group_of(tool), runs=by_runs[tool], calls=by_calls[tool],
                     share=round(by_runs[tool] / len(runs), 4))
            for tool in ranked
        ),
    )  # fmt: skip


def tool_uses(runs: Sequence[RunFacts]) -> tuple[ToolUse, ...]:
    """The tools of every run that is not a review's: all of them, then each mode, then each source."""
    owned: list[RunFacts] = [facts for facts in runs if facts.run.source != REVIEW_RUN]
    scopes: list[ToolUse] = [tool_use("all", owned)]
    for dimension in ("mode", "source"):
        scopes.extend(
            tool_use(f"{dimension}:{key}", [facts for facts in owned if facts.value_of(dimension) == key])
            for key in sorted({facts.value_of(dimension) for facts in owned})
        )
    return tuple(scopes)


class GroupUse(FrozenModel):
    """A tool group over the runs that recorded their groups and are not reviews': the runs that started with it on,
    the runs that turned it on while they ran (with how many times), and the runs that called one of its tools."""

    group: str
    started_on: int
    turned_on_runs: int
    turn_ons: int
    used_runs: int


class SourceTurnOn(FrozenModel):
    """The turn-ons of one group in the runs of one source, over every source (a review's too)."""

    source: str
    group: str
    runs: int
    turn_ons: int


def group_uses(runs: Sequence[RunFacts]) -> tuple[GroupUse, ...]:
    """Each group's :class:`GroupUse`, the groups turned on most first."""
    recorded: list[RunFacts] = [facts for facts in runs if facts.groups_recorded and facts.run.source != REVIEW_RUN]
    started: Counter[str] = Counter(group for facts in recorded for group in facts.started_on)
    turned_runs: Counter[str] = Counter(group for facts in recorded for group in set(facts.turned_on))
    turned: Counter[str] = Counter(group for facts in recorded for group in facts.turned_on)
    used: Counter[str] = Counter(group for facts in recorded for group in {group_of(tool) for tool in facts.tools})
    names: set[str] = {*started, *turned, *used}
    return tuple(
        GroupUse(
            group=group,
            started_on=started[group],
            turned_on_runs=turned_runs[group],
            turn_ons=turned[group],
            used_runs=used[group],
        )
        for group in sorted(names, key=lambda name: (-turned[name], -used[name], name))
    )


def source_turn_ons(runs: Sequence[RunFacts]) -> tuple[SourceTurnOn, ...]:
    """The turn-ons by source and group, the most turned on first."""
    events: Counter[tuple[str, str]] = Counter()
    in_runs: Counter[tuple[str, str]] = Counter()
    for facts in runs:
        for group in facts.turned_on:
            events[(facts.run.source, group)] += 1
        for group in set(facts.turned_on):
            in_runs[(facts.run.source, group)] += 1
    return tuple(
        SourceTurnOn(source=source, group=group, runs=in_runs[(source, group)], turn_ons=count)
        for (source, group), count in sorted(events.items(), key=lambda item: (-item[1], item[0]))
    )


class Window(FrozenModel):
    """The runs the report counts: created from ``since`` to before ``until``, in UTC."""

    since: str
    until: str


class Baseline(FrozenModel):
    """``dotx stats prompt``'s whole report, and the JSON it is written as: numbers and names of tools, groups,
    sources and models, no text of any message."""

    schema_version: int
    window: Window
    total: Slice
    cuts: dict[str, tuple[Slice, ...]]
    cache_cells: tuple[CacheCell, ...]
    cache_cells_all_calls: tuple[CacheCell, ...]
    tools: tuple[ToolUse, ...]
    groups: tuple[GroupUse, ...]
    turn_ons_by_source: tuple[SourceTurnOn, ...]


def _stamp(at: float) -> str:
    return datetime.fromtimestamp(at, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def baseline_of(rows: Rows, since: float, until: float) -> Baseline:
    """The report of ``rows``, the runs created from ``since`` to ``until``."""
    runs: tuple[RunFacts, ...] = facts_of(rows)
    return Baseline(
        schema_version=SCHEMA_VERSION,
        window=Window(since=_stamp(since), until=_stamp(until)),
        total=slice_of("all", runs),
        cuts={dimension: cut(dimension, runs) for dimension in DIMENSIONS},
        cache_cells=cache_cells(cell_calls(runs, steps_only=True)),
        cache_cells_all_calls=cache_cells(cell_calls(runs, steps_only=False)),
        tools=tool_uses(runs),
        groups=group_uses(runs),
        turn_ons_by_source=source_turn_ons(runs),
    )


def collect_baseline(database: Path, since: float, until: float) -> Baseline:
    """The report of the runs of ``database`` created from ``since`` to ``until``, the database only read. Blocking."""
    return baseline_of(read_rows(database, since, until), since, until)
