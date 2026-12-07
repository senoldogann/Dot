"""A schedule's browser steps recorded from its runs that end done, and replayed at its next firing before the model's
first step (item 2742; the rules are :mod:`dotagent.browser.job_replay`'s).

The replay is made of the run's own calls, by the path ``code_run``'s take
(:func:`dotagent.agent.executor.run_nested_calls`): a ``browser_open`` of the recording's first page, then one
``browser_act`` per recorded batch, each locator resolved to a ref on the page as it is now, each call validated,
classified on the element its ref names now, decided by the run's gate (the owner's rules, the approvals, the taint,
the pace) and shown in the run as one of the model's, with ``via`` ``job_replay``. Before a batch is sent it is
classified once more on its own: a batch the page now has send, post or change anything (any flag) is not sent. A step
whose element the page no longer shows as recorded, a refused or failed call, and a tab that is not on the recorded
scheme, host, port and path after the open or a batch each stop the replay before the next batch. A stop of the run and
the emergency stop end it as they end any call.

The run then goes to its model, whichever harness runs it, with a note of Dot's under its goal: how many steps went
through, where it stopped and why, and to read the page and go on without doing them again. No page text is in the
note. A replay that went through whole still hands the run to its model: a schedule's work goes on after its browser
part (reading what the page shows now, a log, a notification, a draft), which only the run's model, with its goal and
tools, can do; the text an earlier run read is not this firing's, and a separate summary call could do none of that.
"""

import asyncio
import time
from dataclasses import dataclass, replace
from pathlib import Path

from dotagent.agent.executor import run_nested_calls
from dotagent.agent.handover import agent_tools, tool_context
from dotagent.agent.loop import AgentRun
from dotagent.browser.job_replay import (
    MIN_BATCHES,
    JobBinding,
    JobCandidate,
    JobRecording,
    ParamSpan,
    ReplayReport,
    StopReason,
    action_name_of,
    after_run,
    batches_fit,
    goal_digest,
    goal_params,
    job_action,
    job_chain,
    replay_note,
    report_event_data,
    report_of,
    same_place,
    steps_digest,
    values_of,
)
from dotagent.browser.job_replay_store import (
    bound_action,
    change_recording,
    job_replays_dir,
    read_recording,
    write_action,
)
from dotagent.browser.site_actions import ActionBatch, Draft, SiteAction, TrailEntry, act_step, path_of, resolve
from dotagent.browser.site_trail import PeekedLines
from dotagent.codemode.inner import NestedCalls, NestedResult
from dotagent.core.errors import DotError
from dotagent.core.logs import get_logger
from dotagent.core.types import JsonObject
from dotagent.llm.router import ModelRef, parse_model_ref
from dotagent.llm.types import ModelInfo
from dotagent.runtime import Runtime
from dotagent.scheduler import SCHEDULE_SOURCE
from dotagent.store.models import RunRecord, ScheduleRecord
from dotagent.tools.base import PreparedCall, RegisteredTool
from dotagent.tools.browser_actions import kept_version, replay_went_through
from dotagent.tools.context import ToolContext
from dotagent.tools.registry import ToolRegistry

JOB_REPLAY_EVENT: str = "job_replay"
JOB_REPLAY_VIA: str = "job_replay"
_OPEN: str = "browser_open"
_SNAPSHOT: str = "browser_snapshot"
_ACT: str = "browser_act"
_NEEDED: tuple[str, ...] = (_OPEN, _SNAPSHOT, _ACT)
_DESCRIPTION: str = "Browser steps recorded from a schedule's runs"

log = get_logger(__name__)


async def _schedule_of(runtime: Runtime, run: RunRecord) -> ScheduleRecord | None:
    """The schedule a firing is of, while its goal is still the run's: a goal edited since says another job."""
    if run.source != SCHEDULE_SOURCE:
        return None
    schedule_id: str | None = await runtime.store.schedule_of_thread(run.thread_id)
    if schedule_id is None:
        return None
    schedule: ScheduleRecord = await runtime.store.get_schedule(schedule_id)
    return schedule if schedule.goal == run.goal else None


# ------------------------------------------------------------------------------------------------------- recording


@dataclass(frozen=True, slots=True)
class _Made:
    """What a run that ended done made: the schedule, the action its chain is recorded as, and its parameters'
    places in the goal."""

    schedule_id: str
    action: SiteAction
    goal: str
    params: tuple[ParamSpan, ...]
    run_id: str


def _moved(recording: JobRecording | None, made: _Made, root: Path) -> JobRecording | None:
    """The recording after a run that ended done made ``made`` (:func:`after_run`); ``None`` when it stays as it is.
    The action's version is written only as it is bound, by the second run that made it alike."""
    steps_sha: str = steps_digest(made.action)
    goal_sha: str = goal_digest(made.goal)
    move = after_run(recording, steps_sha, goal_sha)
    if move == "keep":
        return None
    binding: JobBinding | None = None if recording is None else recording.binding
    if move == "wait":
        return JobRecording(
            schedule_id=made.schedule_id,
            binding=binding,
            candidate=JobCandidate(
                steps_sha256=steps_sha, goal_sha256=goal_sha, run_id=made.run_id, seen_at=time.time()
            ),
        )
    first: str = "" if recording is None or recording.candidate is None else recording.candidate.run_id
    placed, file_sha = write_action(root, made.schedule_id, made.action)
    return JobRecording(
        schedule_id=made.schedule_id,
        binding=JobBinding(
            site=placed.site,
            name=placed.name,
            version=placed.version,
            file_sha256=file_sha,
            steps_sha256=steps_sha,
            goal_sha256=goal_sha,
            params=made.params,
            run_ids=(first, made.run_id),
            bound_at=time.time(),
        ),
        candidate=None,
    )


async def record_job(runtime: Runtime, run: RunRecord, entries: tuple[TrailEntry, ...], tainted: bool) -> None:
    """Record what the schedule's run ``run``, which ended done, did in the browser (``entries``, its ``browser_act``
    batches that went through, a replay's among them): its chain, when it has one of :data:`MIN_BATCHES` batches or
    more, waits for the next run to make it alike, or binds it when the run before made it; ``tainted`` says the run
    read content third parties can author."""
    config = runtime.config.browser
    if not entries or not config.job_replay:
        return
    schedule: ScheduleRecord | None = await _schedule_of(runtime, run)
    if schedule is None:
        return
    chain: tuple[TrailEntry, ...] = job_chain(entries, run.goal, config.max_batch_steps)
    if len(chain) < MIN_BATCHES:
        return
    values, spans = goal_params(chain, run.goal)
    draft: Draft = Draft(
        name=action_name_of(schedule.id),
        description=_DESCRIPTION,
        params=values,
        run_id=run.id,
        tainted=tainted,
        created_at=time.time(),
    )
    action: SiteAction | None = job_action(chain, draft)
    kept: SiteAction | None = None if action is None else await kept_version(action, runtime.browser, run.thread_id)
    if kept is None:
        log.info("job_not_recorded", run_id=run.id, schedule_id=schedule.id, reason="personal or secret text")
        return
    root: Path = job_replays_dir()
    made: _Made = _Made(schedule.id, kept, run.goal, spans, run.id)
    changed: JobRecording | None = await asyncio.to_thread(
        change_recording, root, schedule.id, lambda recording: _moved(recording, made, root)
    )
    bound: JobBinding | None = None if changed is None else changed.binding
    log.info(
        "job_recorded",
        run_id=run.id,
        schedule_id=schedule.id,
        batches=len(chain),
        move="kept" if changed is None else "bound" if changed.candidate is None and bound is not None else "waits",
        version=None if bound is None else bound.version,
    )


# ---------------------------------------------------------------------------------------------------------- replay


@dataclass(frozen=True, slots=True)
class _Plan:
    """What a firing replays: the bound action, exactly as bound, and its parameters' values read from the goal."""

    action: SiteAction
    values: dict[str, str]


async def _plan_of(runtime: Runtime, schedule: ScheduleRecord) -> _Plan | None:
    """The schedule's bound recording, ``None`` when it has none, when its goal changed since, when the bound file
    changed since, or when a batch holds more steps than ``[browser] max_batch_steps`` takes now."""
    root: Path = job_replays_dir()
    recording: JobRecording | None = await asyncio.to_thread(read_recording, root, schedule.id)
    binding: JobBinding | None = None if recording is None else recording.binding
    if binding is None:
        return None
    values: dict[str, str] | None = values_of(binding, schedule.goal)
    if values is None:
        return None
    action: SiteAction | None = await asyncio.to_thread(
        bound_action, root, schedule.id, binding.site, binding.name, binding.version, binding.file_sha256
    )
    if action is None:
        log.warning("job_replay_file_changed", schedule_id=schedule.id, version=binding.version)
        return None
    if not batches_fit(action.batches, runtime.config.browser.max_batch_steps):
        return None
    return _Plan(action=action, values=values)


async def _replay_tools(runtime: Runtime, run: RunRecord) -> ToolRegistry | None:
    """The browser tools a replay calls, as the run has them: ``None`` when its mode, its agent's bounds or the
    configuration leave one out."""
    found: dict[str, RegisteredTool] = {}
    for name in _NEEDED:
        tool: RegisteredTool | None = runtime.registry.tools.get(name)
        if tool is None or run.mode not in tool.modes:
            return None
        found[name] = tool
    bounds: frozenset[str] | None = await agent_tools(runtime, run.agent_id)
    if bounds is not None and not all(name in bounds for name in _NEEDED):
        return None
    return ToolRegistry(tools=found)


def _refs(batch: ActionBatch, peeked: PeekedLines | None) -> tuple[str | None, ...] | None:
    """The ref of each step's element on the page as its last view read it; ``None`` when one is not found, or when
    the view was of a part of the page."""
    if peeked is None or peeked.partial:
        return None
    refs: list[str | None] = []
    for step in batch.steps:
        if step.target is None:
            refs.append(None)
            continue
        ref: str | None = resolve(peeked.lines, step.target)
        if ref is None:
            return None
        refs.append(ref)
    return tuple(refs)


def _stopped(result: NestedResult) -> StopReason:
    return "refused" if result.refused else "failed"


async def _flagged_now(registry: ToolRegistry, arguments: JsonObject, ctx: ToolContext) -> bool:
    """Whether ``browser_act`` classifies the batch, on the page as it is now, with any flag (or refuses it): the
    rule a chain was recorded by, held again before anything of the batch is sent."""
    try:
        prepared: PreparedCall = await registry.tools[_ACT].prepare(arguments, ctx)
    except DotError as error:
        log.info("job_replay_batch_refused", run_id=ctx.run_id, error=error.message)
        return True
    weighed = prepared.weighed if prepared.weighed is not None else prepared.action
    return bool(prepared.action.flags or weighed.flags)


@dataclass(frozen=True, slots=True)
class _Replay:
    plan: _Plan
    nested: NestedCalls
    registry: ToolRegistry
    ctx: ToolContext


async def _played(replay: _Replay) -> tuple[int, StopReason | None]:
    """How many batches went through, and why the replay stopped (``None``: it did not)."""
    action: SiteAction = replay.plan.action
    ctx: ToolContext = replay.ctx
    opened: NestedResult = await replay.nested.call(_OPEN, {"url": action.start_url})
    if opened.is_error:
        return 0, _stopped(opened)
    if not same_place(ctx.browser.current_url(ctx.thread_id) or "", action.start_url, path_of(action.start_url)):
        return 0, "failed"
    for index, batch in enumerate(action.batches):
        refs: tuple[str | None, ...] | None = _refs(batch, ctx.browser.peek_lines(ctx.thread_id))
        if refs is None:
            # The page may still have been drawing: read once more, as a model would, then stop.
            again: NestedResult = await replay.nested.call(_SNAPSHOT, {})
            if again.is_error:
                return index, _stopped(again)
            refs = _refs(batch, ctx.browser.peek_lines(ctx.thread_id))
            if refs is None:
                return index, "not_found"
        arguments: JsonObject = {
            "steps": [act_step(step, ref, replay.plan.values) for step, ref in zip(batch.steps, refs, strict=True)]
        }
        if await _flagged_now(replay.registry, arguments, ctx):
            return index, "flagged"
        result: NestedResult = await replay.nested.call(_ACT, arguments)
        if not replay_went_through(result, len(batch.steps)):
            return index, _stopped(result)
        if not same_place(ctx.browser.current_url(ctx.thread_id) or "", action.start_url, batch.url_path):
            return index + 1, "failed"
    return len(action.batches), None


async def replayed_first(agent: AgentRun) -> AgentRun:
    """``agent`` after its schedule's recording was replayed, its opening with Dot's note of how it went; ``agent``
    itself when there is nothing to replay: not a schedule's firing (or one resumed, or a command's), a firing stopped
    already, a schedule with no bound recording for its goal, a run whose tools leave a browser tool out, or
    ``[browser] job_replay`` off."""
    runtime: Runtime = agent.runtime
    run: RunRecord = agent.run
    config = runtime.config.browser
    if not (config.enabled and config.job_replay) or agent.cancel.is_set():
        return agent
    if agent.opening.resumed is not None or agent.opening.command is not None:
        return agent
    schedule: ScheduleRecord | None = await _schedule_of(runtime, run)
    if schedule is None:
        return agent
    try:
        plan: _Plan | None = await _plan_of(runtime, schedule)
    except DotError as error:
        # The run does its work as it would with nothing recorded; the file that could not be read is logged.
        log.error("job_replay_unread", run_id=run.id, schedule_id=schedule.id, error=error.message)
        return agent
    registry: ToolRegistry | None = None if plan is None else await _replay_tools(runtime, run)
    if plan is None or registry is None:
        return agent
    ref: ModelRef = parse_model_ref(run.model)
    info: ModelInfo = await runtime.router.model_info(ref)
    ctx: ToolContext = await tool_context(agent, ref, info, frozenset(registry.tools), None)
    started: float = time.monotonic()
    nested: NestedCalls = run_nested_calls(registry, ctx, agent.gate, f"replay-{run.id}", JOB_REPLAY_VIA)
    went, reason = await _played(_Replay(plan, nested, registry, ctx))
    report: ReplayReport = report_of(plan.action, went, reason, time.monotonic() - started)
    await runtime.bus.emit(run.id, JOB_REPLAY_EVENT, report_event_data(report), True)
    log.info(
        "job_replayed",
        run_id=run.id,
        schedule_id=schedule.id,
        steps=report.steps,
        total=report.total,
        seconds=report.seconds,
        reason=report.reason,
    )
    noted: str = f"{agent.opening.text}\n\n{replay_note(report)}"
    return replace(agent, opening=agent.opening.model_copy(update={"text": noted}))
