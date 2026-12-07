"""Tool execution: validate, authorise, run under a timeout, and turn every failure into a readable result."""

import asyncio
import time
from collections.abc import Awaitable, Callable, Coroutine, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from urllib.parse import urlsplit

from dotagent.agent.authorization import Authorization, StepDecision
from dotagent.agent.budget import keep_to_budget
from dotagent.agent.failure_lessons import LessonsNote, hand_failure_lessons
from dotagent.agent.gate import RunGate, hold_note, masked_action
from dotagent.agent.held_secrets import all_held_values
from dotagent.agent.limits import LIMIT_TOOLS
from dotagent.agent.narration import tell_call
from dotagent.agent.playbooks import arguments_name_dot, daemon_addresses, dot_names
from dotagent.agent.sites import hand_outside_site_lessons
from dotagent.agent.yolo_log import note_checkpoint
from dotagent.codemode.inner import CODE_RUN_TOOL, SITE_ACTION_RUN_TOOL, NestedResult
from dotagent.core.errors import (
    ApprovalNoted,
    ApprovalParked,
    ApprovalRejected,
    DotError,
    FailSafeTriggered,
    HandedOff,
    McpError,
    PolicyDenied,
    RunCancelled,
    ToolInputError,
    ToolSteer,
    WebError,
    WebTransportError,
)
from dotagent.core.logs import get_logger
from dotagent.core.text import mask_known, redact_json, redact_known, strip_blobs_keep_text, truncate_middle
from dotagent.core.types import JsonObject
from dotagent.llm.types import ImageData, ToolCall, ToolSpec, invalid_arguments_text
from dotagent.mcp.masking import masked_error
from dotagent.policy.types import TAINTING_KINDS, ActionInfo
from dotagent.secrets import known_secrets
from dotagent.store.models import OwnerWord
from dotagent.tools.apple import APPLE_SCRIPT_TOOL, script_apps
from dotagent.tools.base import PreparedCall, RegisteredTool, ToolResult, fail, ok, refuse
from dotagent.tools.channels import channel_of
from dotagent.tools.context import Gate, ToolContext
from dotagent.tools.meta import FINISH_TOOL
from dotagent.tools.registry import ToolRegistry

log = get_logger(__name__)

_EVENT_TEXT_CHARS: int = 4000
_BROKEN_ARGUMENTS_CHARS: int = 600
# How far past its own limit a tool may run before the call says so in the log (item 1406): a page that closes or a
# process that is killed as the call is cut takes a few seconds, and more means the tool held the cut call.
_OVERRUN_GRACE_S: float = 5.0
# Read-only tools: a failed one may be tried once more, as a second call changes nothing. A tool that acts on a page or
# a window is never in this set: a second call could repeat the action.
_READ_ONLY_TOOLS: frozenset[str] = frozenset(
    {
        "web_search",
        "web_fetch",
        "read_file",
        "list_dir",
        "search_files",
        "find_files",
        "desktop_snapshot",
        "desktop_read",
        "browser_snapshot",
        "browser_read_text",
    }
)
# The read-only tools that go on while the owner holds the run (a takeover of its browser or its screen) in `auto` and
# `yolo` (item 809): they touch neither the browser nor the screen the owner has taken, so they read nothing of what the
# owner types or sees there (a password being typed). A tool that reads the page or the screen waits as before, and so
# do `web_fetch` and `web_search`, which may open a tab of their own in the run's browser (a page that refuses a plain
# request, the browser at the foot of the ladder of search engines).
_HOLD_FREE_TOOLS: frozenset[str] = frozenset({"read_file", "list_dir", "search_files", "find_files"})
_HOLD_FREE_APPROVALS: frozenset[str] = frozenset({"auto", "yolo"})
# When an acting tool's call answers with an error, the page or the window is read instead (item 809): the reader's
# result says the action was not performed, never that it succeeded. The reader takes its own arguments
# (:func:`_failover_arguments`).
_TOOL_FAILOVERS: dict[str, str] = {"browser_act": "browser_snapshot", "desktop_act": "desktop_snapshot"}
# The kinds of action whose target does not show what the call acts on: an MCP call's is the name of its server.
_BY_ARGUMENTS: frozenset[str] = frozenset({"mcp", "mcp_read"})


@dataclass(frozen=True)
class ToolOutcome:
    """A call that ended: its result as the chat keeps it, how long it took, the action it was classified as, and
    ``shown``, the lessons saved while reading outside content that its run's requests show next to the result and
    that are stored nowhere (item 1192; empty for none). ``waited_s`` is the part of the seconds it spent at the gate,
    ``refused`` whether the gate, the owner or the review refused it (the result is then an error that says so, and
    nothing was done), and ``nested`` the calls a tool made in it, in order (``code_run``, item 1501): each is a call of
    the run's own, with its own events, which the run's facts read as they read the calls of the model's."""

    call: ToolCall
    result: ToolResult
    seconds: float
    action: ActionInfo | None
    shown: str
    waited_s: float = 0.0
    refused: bool = False
    nested: tuple["ToolOutcome", ...] = ()


def with_nested(outcomes: Sequence[ToolOutcome]) -> list[ToolOutcome]:
    """``outcomes`` and, after each, the calls its tool made in it (item 1501): what the run's facts are read from."""
    flat: list[ToolOutcome] = []
    for outcome in outcomes:
        flat.append(outcome)
        flat.extend(with_nested(outcome.nested))
    return flat


def _safe_json(value: JsonObject, known: Sequence[str]) -> JsonObject:
    # A command or a script longer than a blob's size stays readable in the call's row; only a picture's base64 goes.
    # Secrets are masked first: a cut in the middle of a key would leave halves no pattern knows (item 431), and the
    # secrets Dot holds (``known``) word for word, whatever their form (item 525).
    sanitized = strip_blobs_keep_text(redact_json(value, known), _EVENT_TEXT_CHARS)
    return sanitized if isinstance(sanitized, dict) else {}


def reached_sites(call: ToolCall, action: ActionInfo | None) -> tuple[str, ...]:
    """The sites a call reached: the host of the page for a browser action, the application for a desktop one and the
    applications a script names (item 308), and none for every other tool (a file path or a command is not a site)."""
    if action is None:
        return ()
    if action.kind.startswith("browser_"):
        host: str = urlsplit(action.target).hostname or ""
        return (host,) if host else ()
    if call.name == APPLE_SCRIPT_TOOL:
        return script_apps(action.target)
    return (action.target,) if call.name.startswith("desktop_") and action.target.strip() else ()


def _site(call: ToolCall, action: ActionInfo | None) -> str:
    """Where a call acted, for the statistics and the site of a learned skill: the first site it reached."""
    return next(iter(reached_sites(call, action)), "")


def _names_dot(call: ToolCall, action: ActionInfo | None, ctx: ToolContext) -> str:
    """What the arguments of an MCP call name that Dot guards or loads, or ``""`` (item 585). The policy knows nothing
    of what an MCP server does with its arguments, and the step's target is the server's name, so the skill bar
    (:func:`dotagent.agent.playbooks.touched_dot`) could not tell a write of Dot's configuration through a server of
    files from a write of a note. It is decided here, where the call has been classified and its arguments and the
    places Dot guards are at hand, and stored with the step."""
    if action is None or action.kind not in _BY_ARGUMENTS:
        return ""
    runtime = ctx.runtime
    names: tuple[str, ...] = dot_names(
        (*runtime.protected, *runtime.dot_paths), daemon_addresses(runtime.config.server.port), Path.home()
    )
    return arguments_name_dot(call.arguments, names) or ""


def batch_steps(arguments: JsonObject) -> int:
    """How many steps a batched call (``browser_act``, ``desktop_act``) carried; 0 for a call without a step list."""
    steps: object = arguments.get("steps")
    return len(steps) if isinstance(steps, list) else 0


def failed_call(result: ToolResult) -> bool:
    """Whether ``result`` is a failed call: an error that is neither Dot's rule turning the call another way (item 1722)
    nor a call the policy or a tool refused (item 2245), which did not run at all."""
    return result.is_error and not result.steered and not result.refused


def _describe_failure(exc: Exception, tool: RegisteredTool) -> str:
    """The text the model sees for a call that failed: what an expected error says, or the kind and the words of one
    that no tool expects (a fault in Dot, not in what the call asked)."""
    if isinstance(exc, ToolInputError):
        return exc.message
    if isinstance(exc, ApprovalParked):
        # Kept for the owner (item 482): its words say it did not happen, that it waits, and how to go on. It opens as
        # the owner's say does, which the look at Dot's problems does not take for a defect of Dot's (item 972).
        return f"Nothing was done: {exc.message}"
    if isinstance(exc, ApprovalNoted):
        # A yes with a note (item 1140): its words say the step waits for the note, and may be done again once.
        return f"Not done yet: {exc.message}."
    if isinstance(exc, PolicyDenied | ApprovalRejected):
        return f"Not allowed: {exc.message}. Do not retry this action or look for a way around it."
    if isinstance(exc, HandedOff):
        return f"The user handled this step themselves ({exc.message}). Continue from there."
    if isinstance(exc, McpError):
        message, context = masked_error(exc)
        return str(McpError(message, context))
    if isinstance(exc, DotError):
        return str(exc)
    if isinstance(exc, TimeoutError):
        return f"{tool.spec.name} timed out after {tool.timeout_s:.0f}s."
    if isinstance(exc, OSError):
        return f"Operating system error: {exc}"
    return f"{tool.spec.name} failed with an unexpected error ({type(exc).__name__}): {exc}"


def _may_hold_outside_words(exc: Exception) -> bool:
    """Whether the error of a call that reached outside may hold words that third parties write: what an MCP server
    answered a call with, and what the engines of a search answered with (item 551). A failure in transit holds none,
    nor does a refusal of the gate."""
    return isinstance(exc, McpError | WebError) and not isinstance(exc, WebTransportError)


class _GateTime:
    """The seconds one call spends at the gate: its own question (the gate's checks, an approval, the review model's
    answer) and the questions its tool asks while it runs."""

    def __init__(self) -> None:
        self.seconds: float = 0.0


class _ToolTime:
    """The seconds one call spends in its tool, which the tool's own limit is meant to hold (item 1406): each attempt's
    run and what the tool does while it is cut, less the time its running tool waited at the gate. A call's seconds
    hold more (the gate before it, a hold of the run, the lessons after it), so they say nothing of an overrun."""

    def __init__(self, run_id: str, tool: str, limit_s: float) -> None:
        self.seconds: float = 0.0
        # How many times the tool was run: none for a call the gate, the owner or another run stopped before it.
        self.attempts: int = 0
        self._run_id: str = run_id
        self._tool: str = tool
        self._limit_s: float = limit_s

    @contextmanager
    def attempt(self, at_gate: _GateTime) -> Iterator[None]:
        """One attempt of the tool, around its ``asyncio.timeout``: an attempt that took more than the limit and
        :data:`_OVERRUN_GRACE_S` is logged, whether it ended or was cut."""
        started: float = time.monotonic()
        gate_before: float = at_gate.seconds
        self.attempts += 1
        try:
            yield
        finally:
            took: float = max(time.monotonic() - started - (at_gate.seconds - gate_before), 0.0)
            self.seconds += took
            if took > self._limit_s + _OVERRUN_GRACE_S:
                log.warning(
                    "tool_overran", run_id=self._run_id, tool=self._tool, limit_s=self._limit_s, took_s=round(took, 2)
                )


class _PausedClock:
    """The gate a running tool asks again for a step it did not know about up front. The tool's own timeout stands
    still while the user decides: waiting for an answer is not time the tool spent working. The time these questions
    take is added to ``spent``."""

    def __init__(self, inner: Gate, scope: asyncio.Timeout, spent: _GateTime) -> None:
        self._inner: Gate = inner
        self._scope: asyncio.Timeout = scope
        self._spent: _GateTime = spent

    async def authorize(self, info: ActionInfo, weighed: ActionInfo | None = None) -> str:
        # ``weighed`` goes on only when a tool has one: a step with nothing masked is asked as it always was.
        return await self.off_clock(
            self._inner.authorize(info) if weighed is None else self._inner.authorize(info, weighed)
        )

    async def off_clock[T](self, waiting: Awaitable[T]) -> T:
        """Await ``waiting`` with the tool's clock stopped (item 1890): the owner's answer, or a batch of desktop steps
        that waits for them to step away."""
        loop: asyncio.AbstractEventLoop = asyncio.get_running_loop()
        deadline: float | None = self._scope.when()
        remaining: float | None = None if deadline is None else max(deadline - loop.time(), 0.0)
        self._scope.reschedule(None)
        asked_at: float = time.monotonic()
        try:
            return await waiting
        finally:
            self._spent.seconds += time.monotonic() - asked_at
            self._scope.reschedule(None if remaining is None else loop.time() + remaining)

    def add_instruction(self, text: str) -> None:
        self._inner.add_instruction(text)

    def add_words(self, words: tuple[OwnerWord, ...]) -> None:
        self._inner.add_words(words)

    def lasting(self) -> tuple[OwnerWord, ...]:
        return self._inner.lasting()


def _with_approval_note(result: ToolResult, note: str) -> ToolResult:
    """The result followed by what the user wrote when approving the action, so the model reads both together."""
    if note == "":
        return result
    return result.model_copy(update={"text": f"{result.text}\n\n[The user approved this action and wrote: “{note}”]"})


def _failover_arguments(call: ToolCall) -> JsonObject:
    """The arguments of the reader a failed ``call`` falls over to: none, but the app a desktop step named, so that the
    window read is the one it acted in."""
    app: object = call.arguments.get("app")
    return {"app": app} if call.name == "desktop_act" and isinstance(app, str) and app else {}


@dataclass(frozen=True)
class _Checked:
    """What a call that reached its tool came to. ``waited_s`` is the time it spent at the gate (:class:`_GateTime`),
    which its seconds include; ``decision`` what the gate decided of it (item 468), ``None`` when it did not let it
    through or the call never reached it."""

    result: ToolResult
    action: ActionInfo | None
    waited_s: float
    decision: StepDecision | None
    # The seconds the call spent in its tool, under the tool's own limit (:class:`_ToolTime`); 0 for a call that never
    # ran.
    ran_s: float = 0.0
    # Whether the tool was run at all (item 2356): a call stopped before it (the gate, the owner's no, another run at
    # work) did nothing, while one that failed once it ran may have done part of it.
    ran: bool = False
    # Whether the gate, the owner or the review refused the call, or the owner did the step themselves: it did not
    # happen.
    refused: bool = False


class _Nesting:
    """The calls a ``code_run`` makes (item 1501), run by :func:`_execute_one` itself: the same validation and
    classification, the same check against the other runs, the same gate (the owner's rules, the preset, the taint, the
    approvals, the review), the same time limit, masking and events as a call of the model's, with the run's own
    context and gate and no tool group to turn on. A call's events carry ``via`` and the call it was made in
    (``parent_call_id``), and its id is that call's, a dot and its number. ``ctx`` is the run's own context with room
    for whole results and no nesting of its own: a call made here cannot make calls."""

    def __init__(
        self, registry: ToolRegistry, ctx: ToolContext, gate: RunGate, parent_call_id: str, via_kind: str
    ) -> None:
        self._registry: ToolRegistry = registry
        self._ctx: ToolContext = ctx
        self._gate: RunGate = gate
        self._parent: str = parent_call_id
        self._via: str = via_kind
        self.outcomes: list[ToolOutcome] = []

    def specs(self) -> Mapping[str, ToolSpec]:
        given: frozenset[str] | None = self._ctx.run_tools
        if given is None:
            return {}
        return {
            name: tool.spec
            for name, tool in self._registry.tools.items()
            if name in given and self._ctx.mode in tool.modes
        }

    async def call(self, name: str, arguments: JsonObject) -> NestedResult:
        made: ToolCall = ToolCall(id=f"{self._parent}.{len(self.outcomes) + 1}", name=name, arguments=arguments)
        outcome: ToolOutcome = await _execute_one(
            made, self._registry, {}, self._ctx, self._gate, None, self._parent, self._via
        )
        self.outcomes.append(outcome)
        return NestedResult(
            text=outcome.result.text,
            images=outcome.result.images,
            is_error=outcome.result.is_error or outcome.refused,
            untrusted=outcome.result.untrusted,
            refused=outcome.refused,
            seconds=outcome.seconds,
            waited_s=outcome.waited_s,
            reached_tool=outcome.action is not None,
            tally=outcome.result.tally,
            flags=() if outcome.action is None else tuple(outcome.action.flags),
        )


def _nesting_for(
    tool: RegisteredTool, call: ToolCall, registry: ToolRegistry, ctx: ToolContext, gate: RunGate
) -> _Nesting | None:
    """What a call of ``tool`` makes its own calls with: only ``code_run`` and ``browser_action_run`` make any. The
    results of a code's are not cut to the model's budget (item 494's cap is for what a model reads: code reads what it
    filters, and only prints reach the model); a site action's replay (item 2638) hands the model what its calls
    answer, so they keep the run's budget. The context they are made in has no nesting of its own."""
    if tool.spec.name == CODE_RUN_TOOL:
        inner: ToolContext = replace(ctx, output_chars=ctx.runtime.config.code.result_chars, nested=None)
        return _Nesting(registry, inner, gate, call.id, "code")
    if tool.spec.name == SITE_ACTION_RUN_TOOL:
        return _Nesting(registry, replace(ctx, nested=None), gate, call.id, "site_action")
    return None


def run_nested_calls(
    registry: ToolRegistry, ctx: ToolContext, gate: RunGate, parent_call_id: str, via_kind: str
) -> _Nesting:
    """Calls made for the run outside any call of a tool, by the same path as a ``code_run``'s (:class:`_Nesting`):
    a schedule's replay before the model's first step (item 2742). Each is validated, classified, decided by ``gate``
    and shown as a call of the model's would be, with ``via`` ``via_kind`` and ``parent_call_id``, and none of them can
    make calls of its own."""
    return _Nesting(registry, replace(ctx, nested=None), gate, parent_call_id, via_kind)


def answered_yes(decision: StepDecision | None) -> bool:
    """Whether the step was put to the owner or the review model and they said yes (item 2647), as
    :attr:`ToolContext.approved` hands it to the tool: not a step the policy let through, nor one a yolo run or free
    mode waived."""
    return decision is not None and decision.answered_by in ("user", "reviewer")


async def _run_checked(
    call: ToolCall, tool: RegisteredTool, ctx: ToolContext, gate: RunGate, nesting: "_Nesting | None" = None
) -> _Checked:
    action: ActionInfo | None = None
    at_gate: _GateTime = _GateTime()
    in_tool: _ToolTime = _ToolTime(ctx.run_id, tool.spec.name, tool.timeout_s)
    note: str = ""
    decision: StepDecision | None = None
    held_s: float = 0.0
    try:
        prepared: PreparedCall = await tool.prepare(call.arguments, ctx)
        action = prepared.action
        # A call that would step on another run at work does not run, and is not asked about (item 301).
        held: str | None = ctx.runtime.peers.conflict(ctx.run_id, call.name, action)
        if held is not None:
            return _Checked(result=fail(held), action=action, waited_s=0.0, decision=None)
        asked_at: float = time.monotonic()
        try:
            # The call's arguments go with it: a run that read outside content sends no secret out in them (item 525).
            authorized: Authorization = await gate.authorize_recorded(action, call.arguments, prepared.weighed)
            # What the user wrote when approving the call: the model reads it with the result, a failed one's too.
            note, decision = authorized.note, authorized.decision
            # The user may hold the run (a takeover of the browser): the call waits here, not on its own clock. In auto
            # and yolo a read that touches neither the browser nor the screen goes on (item 809); the approval above
            # decided it all the same.
            if not (tool.spec.name in _HOLD_FREE_TOOLS and ctx.approvals in _HOLD_FREE_APPROVALS):
                held_s = await gate.wait_free()
        finally:
            at_gate.seconds += time.monotonic() - asked_at
        # The wait may have been long, and another run may have taken the app or changed the file since: checked again,
        # and from here the check and the footprint are one step, before the call runs (item 305).

        taken: str | None = ctx.runtime.peers.take(ctx.run_id, call.name, action)
        if taken is not None:
            return _Checked(
                result=_with_approval_note(fail(taken), note),
                action=action,
                waited_s=at_gate.seconds,
                decision=decision,
            )

        # A read-only call that times out or fails may be tried once more: it changes nothing, so a second try is a
        # retry, not a repeated action. An acting tool is run once; if it fails, the chain has a diagnostic reader to
        # show the page or the window instead, and its result says the action itself was not performed.
        max_attempts: int = 2 if tool.spec.name in _READ_ONLY_TOOLS else 1
        fallback: str = ""
        for attempt in range(1, max_attempts + 1):
            try:
                with in_tool.attempt(at_gate):
                    async with asyncio.timeout(tool.timeout_s) as scope:
                        paused: _PausedClock = _PausedClock(ctx.gate, scope, at_gate)
                        result: ToolResult = await prepared.run(
                            replace(
                                ctx,
                                gate=paused,
                                nested=nesting,
                                off_clock=paused.off_clock,
                                approved=answered_yes(decision),
                            )
                        )
            except (RunCancelled, FailSafeTriggered):
                raise
            except (TimeoutError, DotError) as exc:
                if attempt >= max_attempts:
                    raise
                error: str = _describe_failure(exc, tool) if isinstance(exc, McpError) else str(exc)
                log.info("tool_retry", tool=tool.spec.name, attempt=attempt, error=error)
                continue
            if not result.is_error:
                break
            if attempt < max_attempts:
                log.info("tool_retry_result", tool=tool.spec.name, attempt=attempt, text=result.text)
                continue
            alt_name: str | None = _TOOL_FAILOVERS.get(tool.spec.name)
            alt_tool: RegisteredTool | None = None if alt_name is None else ctx.runtime.registry.tools.get(alt_name)
            if alt_name is not None and alt_tool is not None:
                try:
                    arguments: JsonObject = _failover_arguments(call)
                    alt_prepared: PreparedCall = await alt_tool.prepare(arguments, ctx)
                    alt_action: ActionInfo = alt_prepared.action
                    # The reader is a step as any: it is checked against the other runs, decided by the gate, and waits
                    # while the owner holds the run, before it reads the page or the window they have taken.
                    alt_held: str | None = ctx.runtime.peers.conflict(ctx.run_id, alt_name, alt_action)
                    if alt_held is None:
                        alt_authorized: Authorization = await gate.authorize_recorded(
                            alt_action, arguments, alt_prepared.weighed
                        )
                        held_s += await gate.wait_free()
                        alt_taken: str | None = ctx.runtime.peers.take(ctx.run_id, alt_name, alt_action)
                        if alt_taken is None:
                            async with asyncio.timeout(alt_tool.timeout_s):
                                result = await alt_prepared.run(replace(ctx, gate=gate))
                            action = alt_action
                            note, decision = alt_authorized.note, alt_authorized.decision
                            fallback = (
                                f"[fallback] {tool.spec.name} failed; {alt_name} answered instead. "
                                "The original action was not performed."
                            )
                except (RunCancelled, FailSafeTriggered):
                    raise
                except Exception as exc:  # noqa: BLE001 - a broken reader must not eat the original failure
                    log.info("tool_failover_failed", tool=alt_name, error=str(exc))
            break
    except (RunCancelled, FailSafeTriggered):
        raise
    except Exception as exc:
        # Any error fails the call, not the run: the model reads what went wrong and goes on. One that no tool expects
        # is a fault in Dot, logged with its traceback.
        if not isinstance(exc, DotError | TimeoutError | OSError):
            log.exception("tool_crashed", run_id=ctx.run_id, tool=tool.spec.name)
        text: str = _describe_failure(exc, tool)
        # The model reads the error of a call that reached outside as it reads an answer: the run is untrusted from then
        # on when the error may hold words that third parties write (item 551).
        if action is not None and action.kind in TAINTING_KINDS and _may_hold_outside_words(exc):
            gate.taint()
        handed_off: bool = isinstance(exc, HandedOff)
        # A call the policy said no to is a refusal, not a failure (item 2245): the first one is answered with the way
        # forward it names, and the same call refused a second time ends the run rather than looking for another way to
        # it. The owner's no to one approval, and a step handed to them, are neither: the run goes on without them.
        no_by_policy: bool = isinstance(exc, PolicyDenied)
        failed: ToolResult = _with_approval_note(
            ok(text) if handed_off else refuse(text) if no_by_policy else fail(text),
            note,
        )
        if isinstance(exc, ToolSteer):
            failed = failed.model_copy(update={"steered": True})
        failed = await _record_yolo(ctx, tool.spec.name, action, failed)
        return _Checked(
            result=failed,
            action=action,
            waited_s=at_gate.seconds,
            decision=decision,
            ran_s=in_tool.seconds,
            ran=in_tool.attempts > 0,
            refused=isinstance(exc, PolicyDenied | ApprovalRejected | HandedOff),
        )
    if action is not None and not result.is_error:
        gate.observe(action)
        ctx.runtime.peers.saw(ctx.run_id, call.name, action)
    if result.untrusted:
        gate.taint()
    if fallback:
        result = result.model_copy(update={"text": f"{fallback}\n\n{result.text}"})
    noted: ToolResult = _with_approval_note(result, note)
    if held_s > 0.0:
        noted = noted.model_copy(update={"text": f"{noted.text}\n\n{hold_note(held_s)}"})
    noted = await _record_yolo(ctx, tool.spec.name, action, noted)
    return _Checked(
        result=noted,
        action=action,
        waited_s=at_gate.seconds,
        decision=decision,
        ran_s=in_tool.seconds,
        ran=in_tool.attempts > 0,
    )


async def _record_yolo(ctx: ToolContext, tool_name: str, action: ActionInfo | None, result: ToolResult) -> ToolResult:
    """Log a yolo call and keep a checkpoint that does not wait. The result the run reads is unchanged, and a runtime
    that keeps no undo folder (a test's stand-in) only loses the line. Any other approval mode is unchanged. The summary
    is masked as the step's record masks it (item 551): a command or an address may carry a secret Dot holds."""
    if ctx.approvals != "yolo":
        return result
    known: tuple[str, ...] = await asyncio.to_thread(known_secrets, filled=True)
    summary: str = redact_known(action.summary, known) if action is not None else tool_name
    log.info(
        "yolo_step",
        run_id=ctx.run_id,
        tool=tool_name,
        ok=not result.is_error,
        summary=truncate_middle(summary, 160),
    )
    undo = getattr(ctx.runtime, "undo_dir", None)
    if isinstance(undo, Path):
        note_checkpoint(undo, ctx.run_id, tool_name, not result.is_error, summary)
    return result


def _group_turned_on_note(tool: str, group: str) -> str:
    return (
        f"{tool} is in the tool group {group}, which was off; the group is on now, and its tools are in the tool list "
        "from the next step."
    )


async def _execute_one(
    call: ToolCall,
    registry: ToolRegistry,
    hidden: Mapping[str, str],
    ctx: ToolContext,
    gate: RunGate,
    refused: str | None = None,
    parent: str | None = None,
    via_kind: str = "code",
) -> ToolOutcome:
    """Run one call, as the model's or, with ``parent`` (the id of the call it is made in), as a call that one makes:
    a code's (``code_run``, item 1501) or a proof check's (item 1853), named by ``via_kind``.
    The same path, and its two events say which (``via`` and ``parent_call_id``)."""
    started: float = time.monotonic()
    # The secrets Dot holds, masked in the step's events as the forms of keys are.
    known: tuple[str, ...] = await asyncio.to_thread(known_secrets, filled=True)
    tool: RegisteredTool | None = registry.tools.get(call.name)
    # The call's own limit goes with it (item 925): the watchdog reads a run inside a call that may take hours (a
    # helper, a wait) as busy until that limit, not as stuck.
    via: JsonObject = {} if parent is None else {"via": via_kind, "parent_call_id": parent}
    await ctx.runtime.bus.emit(
        ctx.run_id,
        "tool_call",
        {
            "call_id": call.id,
            "tool": call.name,
            "args": _safe_json(call.arguments, known),
            "timeout_s": tool.timeout_s if tool is not None else 0.0,
            **via,
        },
        True,
    )
    action: ActionInfo | None = None
    waited_s: float = 0.0
    ran_s: float = 0.0
    ran: bool = False
    was_refused: bool = False
    nesting: _Nesting | None = None
    decision: StepDecision | None = None
    group: str | None = hidden.get(call.name)
    learned: LessonsNote | None = None
    outside_words: str = ""
    if refused is not None:
        result: ToolResult = fail(refused)
    elif tool is None:
        available: str = ", ".join(sorted(name for name, entry in registry.tools.items() if ctx.mode in entry.modes))
        result = fail(f"Unknown tool '{call.name}'. Available tools: {available}.")
    elif ctx.mode not in tool.modes:
        result = fail(f"Tool '{call.name}' is not available in {ctx.mode} mode.")
    elif (broken := invalid_arguments_text(call.arguments)) is not None:
        result = fail(
            f"The arguments of {call.name} were not valid JSON, so nothing ran. "
            f"Send the call again with one well-formed JSON object. What you sent: "
            f"{truncate_middle(broken, _BROKEN_ARGUMENTS_CHARS)}"
        )
    else:
        if parent is None:
            # The call told as a line of the conversation when it turns the run to other work (item 1976), once it is
            # one that can run (a refused, unknown or broken call is not); a call a code makes is part of the code's.
            await tell_call(ctx.runtime.bus, ctx.runtime.store, ctx.run_id, call.id, call.name, call.arguments, known)
        # A call a code makes has no nesting to give: code cannot start code, whatever the list of the tools it cannot
        # call says (item 1501).
        nesting = None if parent is not None else _nesting_for(tool, call, registry, ctx, gate)
        checked: _Checked = await _run_checked(call, tool, ctx, gate, nesting)
        result, action, waited_s, decision = checked.result, checked.action, checked.waited_s, checked.decision
        ran_s, ran, was_refused = checked.ran_s, checked.ran, checked.refused
        lessons_on: bool = ctx.runtime.config.agent.lessons != "off"
        # A run that is tainted now, in a context that shows them, is handed the lessons saved while reading outside
        # content too (item 1192): fenced, next to the result in its own requests, stored nowhere.
        outside_lessons: bool = gate.tainted and ctx.shows_outside_lessons
        if failed_call(result) and lessons_on:
            # What earlier runs learned about the tool, at the moment it is of use (item 1111); added after the error
            # is cut to the run's room, so that no lesson is cut in the middle.
            learned = await hand_failure_lessons(
                ctx.runtime, ctx.run_id, ctx.agent_id, call.name, ctx.lessons_lock, outside_lessons
            )
        elif lessons_on and outside_lessons:
            # What earlier runs learned, while they read outside content, on the site this call reached.
            outside_words = (
                await hand_outside_site_lessons(
                    ctx.runtime, ctx.run_id, ctx.agent_id, reached_sites(call, action), ctx.lessons_lock
                )
                or ""
            )
    if group is not None:
        # A call of a tool whose group was off ran as any call does (its arguments, the policy, the approval): the loop
        # turns the group on for the next step, and the result says so, since the model chose the call blind.
        result = result.model_copy(update={"text": f"{_group_turned_on_note(call.name, group)}\n\n{result.text}"})
    # Every secret Dot holds is masked in what any tool returns, before the run, its history or a later prompt reads it
    # (item 857): a command that prints one the owner gave a chat on a card, or writes it to a file another tool reads,
    # shows it masked. Read again after the call, so that a secret given while it waited is among them, with every
    # chat's from their files: a `dotx run` is a process of its own, and a secret given on the daemon's page is masked
    # in the daemon's memory alone.
    known = (*await asyncio.to_thread(known_secrets, filled=True), *await asyncio.to_thread(all_held_values))
    seen: str = mask_known(result.text, known)
    clipped: ToolResult = result.model_copy(update={"text": truncate_middle(seen, ctx.output_chars)})
    if learned is not None:
        if learned.kept:
            clipped = clipped.model_copy(update={"text": f"{clipped.text}\n\n{learned.kept}"})
        outside_words = learned.shown
    if outside_words:
        # The run is tainted already (only then are such lessons handed); kept so by construction.
        gate.taint()
    seconds: float = time.monotonic() - started
    # What the owner is shown. A result that carries a second picture (a browser screenshot whose model picture is
    # marked with refs) keeps that one; every other result keeps the picture the model was sent.
    kept_images: tuple[ImageData, ...] = clipped.shown_images or clipped.images
    files: list[str] = await ctx.runtime.store.save_images(kept_images) if kept_images else []
    # The step as its record shows it: a command or an address carries the secrets Dot holds as the call's arguments do,
    # masked there and so here (item 551). What the loop and the peers read of the call stays as it is.
    shown: ActionInfo | None = None if action is None else masked_action(action, known)
    await ctx.runtime.bus.emit(
        ctx.run_id,
        "tool_result",
        {
            "call_id": call.id,
            "tool": call.name,
            # Whether the call did its job; ``steered`` marks one Dot's rule turned another way (item 1722), which
            # did not, and which the counts of failed calls leave out (``store/failed.py``).
            "ok": not clipped.is_error,
            # Whether a tool or the policy refused the call (item 2245): it did not run, and it is not a tool that
            # failed — the step list draws it as Dot's own stop, not as a red cross. The owner's no to one approval and
            # a step handed to them are neither (docs/freedom.md): the run goes on without them.
            "refused": clipped.refused,
            "steered": clipped.steered,
            "text": truncate_middle(redact_known(clipped.text, known), _EVENT_TEXT_CHARS),
            "images": list(files),
            "seconds": round(seconds, 2),
            "waited_s": round(waited_s, 2),
            # The part of the seconds the call spent in its tool, which its limit holds (item 1406); the rest is the
            # gate, a hold of the run and what Dot does around the call.
            "ran_s": round(ran_s, 2),
            # Whether the call reached its tool (item 2356): one stopped before it did nothing, whatever its flags say.
            "ran": ran,
            "summary": shown.summary if shown is not None else "",
            "kind": action.kind if action is not None else "",
            "risk": action.risk if action is not None else "",
            "target": shown.target if shown is not None else "",
            "site": redact_known(_site(call, action), known),
            "steps": batch_steps(call.arguments),
            # What the steps of an act call came to, counted (item 1744): the run's account reads it.
            "tally": None if clipped.tally is None else clipped.tally.model_dump(mode="json"),
            "channel": channel_of(call.name),
            # Whether the run is tainted after this result: a run that goes on from it takes it over (item 243).
            "tainted": gate.tainted,
            # What the policy decided of the step and who answered (item 468), and the flags its action raised; a step
            # inside a batch is not one of these: the batch is, and a step of it that asked has its policy event.
            "decision": None if decision is None else decision.model_dump(mode="json"),
            "flags": [] if action is None else list(action.flags),
            # What an MCP call's arguments name of Dot's own places, address or program, which its target does not show
            # (item 585): a place of Dot's, not a secret, so it is stored as it is.
            "names_dot": _names_dot(call, action, ctx),
            **via,
        },
        True,
    )
    return ToolOutcome(
        call=call,
        result=clipped,
        seconds=seconds,
        action=action,
        shown=outside_words,
        waited_s=waited_s,
        refused=was_refused,
        nested=() if nesting is None else tuple(nesting.outcomes),
    )


def _finish_before_calls(after: Sequence[ToolCall]) -> str:
    """What a ``finish`` before other calls is told: it ended nothing, and the calls after it ran."""
    names: str = ", ".join(dict.fromkeys(call.name for call in after))
    return (
        f"finish must be the last call of a reply, so it did not end the run. The calls after it ({names}) were run: "
        "read their results, and call finish again, as the last call of its reply, once the goal is reached."
    )


def _group_calls(calls: Sequence[ToolCall], registry: ToolRegistry) -> list[list[ToolCall]]:
    """Consecutive calls to parallel-safe tools form one group; every other call stands alone."""
    groups: list[list[ToolCall]] = []
    previous_parallel: bool = False
    for call in calls:
        tool: RegisteredTool | None = registry.tools.get(call.name)
        parallel: bool = tool is not None and tool.parallel_safe
        if parallel and previous_parallel:
            groups[-1].append(call)
        else:
            groups.append([call])
        previous_parallel = parallel
    return groups


async def execute_calls(
    calls: Sequence[ToolCall],
    registry: ToolRegistry,
    hidden: Mapping[str, str],
    ctx: ToolContext,
    gate: RunGate,
    parallelism: int,
    ended: Callable[[ToolOutcome], None],
) -> list[ToolOutcome]:
    """Run the calls of one model turn in order, overlapping read-only ones. Results keep the call order; the text of
    each is clipped to the run's ``ctx.output_chars``. ``hidden`` maps the tools of the tool groups that are off to
    their group: a call of one of them runs as any call does, and its result says its group was off and is on now.
    ``ended`` is told each outcome as its call ends, so that a step cut part way still has the calls that had ended
    (item 159). A ``finish`` with calls after it does not end the run: it gets an error result, and the calls run
    (item 685)."""
    # A finish with calls after it is not taken: they were meant to run, and the run ends only on a finish that is last.
    # Known by the call itself, not its id, which a provider may leave empty or repeat.
    refused: dict[int, str] = {
        id(call): _finish_before_calls(calls[index + 1 :])
        for index, call in enumerate(calls[:-1])
        if call.name == FINISH_TOOL
    }
    # The run is held to the owner's caps of what it spends (item 1731) before anything of the step runs; a step
    # that only finishes or closes its plan is not held. Past a cap the owner stopped at, every call is refused and the
    # run's stop is set.
    if any(call.name not in LIMIT_TOOLS for call in calls):
        stopped: str | None = await keep_to_budget(
            ctx.runtime.budget, ctx.runtime.store, ctx.runtime.approvals, ctx.run_id, ctx.cancel
        )
        if stopped is not None:
            refused = {id(call): stopped for call in calls}
    slots: asyncio.Semaphore = asyncio.Semaphore(parallelism)

    async def one(call: ToolCall) -> ToolOutcome:
        outcome: ToolOutcome = await _execute_one(call, registry, hidden, ctx, gate, refused.get(id(call)))
        ended(outcome)
        return outcome

    async def bounded(call: ToolCall) -> ToolOutcome:
        async with slots:
            return await one(call)

    outcomes: list[ToolOutcome] = []
    for group in _group_calls(calls, registry):
        if len(group) == 1:
            outcomes.append(await one(group[0]))
        else:
            outcomes.extend(await _together([bounded(call) for call in group]))
    return outcomes


async def _together(calls: Sequence[Coroutine[object, object, ToolOutcome]]) -> list[ToolOutcome]:
    """Run ``calls`` at once and return their outcomes in their order. When one fails outside its tool (a stop of the
    run, an error no result tells) or the step is cancelled, the others are cancelled and awaited before the failure
    goes on, so no call of the group outlives it."""
    tasks: list[asyncio.Task[ToolOutcome]] = [asyncio.create_task(call) for call in calls]
    try:
        return await asyncio.gather(*tasks)
    except BaseException:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        raise
