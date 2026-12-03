"""``dotx replay check RUN`` (item 2584): a saved run read as a trace (:mod:`dotagent.evals.recorded_run`), from Dot's
record opened read-only. It says whether the trace is recovered and which spans a replay cannot serve, and why, and
what today's code decides of its evidence end (:mod:`dotagent.evals.replay_evidence`, item 2585). No runtime is opened,
and no model, tool, program or service is reached."""

import asyncio
import json
import sys
from collections import Counter

from pydantic import JsonValue

from dotagent.cli_commands import Command, ReplayCheckCommand
from dotagent.core.errors import InvalidValueError
from dotagent.core.paths import db_path
from dotagent.evals.recorded_run import (
    AMBIGUOUS,
    REASON_WORDS,
    RecordedRun,
    RunHeader,
    Span,
    SpanReason,
    parse_run,
    trace_recovered,
    unreplayable,
)
from dotagent.evals.replay_evidence import NOT_REPLAYED_WORDS, UNKNOWN_WORDS, EvidenceReplay, replay_evidence
from dotagent.store.recorded import read_recorded

# The reasons whose spans are listed one by one; the others are counted.
_LISTED: frozenset[SpanReason] = AMBIGUOUS | {"stranded"}


def trace_lines(run: RecordedRun) -> list[str]:
    """The trace of ``run`` as the command prints it: the run, whether its trace is recovered, and the spans a replay
    cannot serve, counted by reason, the ambiguous and stranded ones each on a line."""
    header: RunHeader = run.header
    recovered: bool = trace_recovered(run)
    left: tuple[Span, ...] = unreplayable(run)
    calls: int = len(run.calls)
    lines: list[str] = [
        f"Run {header.id} ({header.model}, {header.mode}, ended {header.ending}, {run.harness})",
        f"Trace: {'recovered' if recovered else 'not recovered'}: {len(run.steps)} steps, {calls} calls"
        + ("" if run.finished else "; its end is not on record"),
    ]
    if not left:
        return [*lines, "Every span can be replayed."]
    lines.append(f"Spans a replay cannot serve: {len(left)}")
    counts: Counter[SpanReason] = Counter(span.reason for span in left if span.reason is not None)
    for reason, count in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
        lines.append(f"  {count} {reason}: {REASON_WORDS[reason]}")
        lines.extend(
            f"    event {span.event_id}: {span.label}" for span in left if span.reason == reason and reason in _LISTED
        )
    return lines


def trace_json(run: RecordedRun) -> dict[str, JsonValue]:
    """The trace of ``run`` as the command's JSON line holds it."""
    return {
        "run_id": run.header.id,
        "harness": run.harness,
        "ending": run.header.ending,
        "recovered": trace_recovered(run),
        "steps": len(run.steps),
        "calls": len(run.calls),
        "unreplayable": [span.model_dump(mode="json") for span in unreplayable(run)],
    }


def evidence_lines(replay: EvidenceReplay) -> list[str]:
    """The evidence end decided again (item 2585) as the command prints it."""
    title: str = "Evidence end (item 2096), decided again by today's code:"
    if not replay.replayed:
        reason: str = "" if replay.not_replayed is None else NOT_REPLAYED_WORDS[replay.not_replayed]
        return [title, f"  not replayed: {reason}"]
    lines: list[str] = [
        title,
        f"  recorded: {replay.recorded}",
        f"  today: {replay.fewest} with the fewest open acts the record allows, {replay.most} with the most",
        f"  {'reproduced' if replay.recorded == 'unverified' else 'agrees'}: {replay.reproduced}",
    ]
    if replay.reminder_agrees is not None:
        lines.append(f"  where the run was sent back, today's open acts agree: {replay.reminder_agrees}")
    lines.extend(f"  the record lacks {UNKNOWN_WORDS[unknown]}" for unknown in replay.unknowns)
    lines.extend(f"  open: {act.kind} {act.target} ({act.tool})" for act in replay.open_acts)
    return lines


async def cmd_replay_check(command: ReplayCheckCommand) -> int:
    header, events = await asyncio.to_thread(read_recorded, db_path(), command.run_id)
    run: RecordedRun = parse_run(header, events)
    replay: EvidenceReplay = replay_evidence(run)
    if command.as_json:
        line: dict[str, JsonValue] = {**trace_json(run), "evidence_end": replay.model_dump(mode="json")}
        sys.stdout.write(json.dumps(line, ensure_ascii=False) + "\n")
    else:
        sys.stdout.write("\n".join([*trace_lines(run), *evidence_lines(replay)]) + "\n")
    return 0


async def dispatch(command: Command) -> int:
    """Carry out one of this module's commands."""
    match command:
        case ReplayCheckCommand():
            return await cmd_replay_check(command)
        case _:
            raise InvalidValueError("not a command of this module", {"name": command.name})
