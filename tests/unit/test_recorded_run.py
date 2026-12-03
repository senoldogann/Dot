"""A run's stored events read as a trace (item 2584): each way a run works is read as its events show it, every span
says whether a replay can serve it, and an ambiguous span keeps the trace from being recovered."""

from dotagent.core.types import JsonObject
from dotagent.evals.recorded_run import (
    DOTS_OWN_STEP,
    OPENCODE_TOOL_PREFIX,
    RecordedCall,
    RecordedResult,
    RecordedRun,
    RunHeader,
    SpanReason,
    harness_of,
    parse_run,
    trace_recovered,
    unreplayable,
)
from dotagent.opencode.run import TOOL_PREFIX
from dotagent.store.models import EventRecord

RUN: str = "run_trace"


def _header(model: str, ending: str) -> RunHeader:
    return RunHeader(id=RUN, model=model, mode="task", status="failed", ending=ending, source="ui", parent_run_id=None)


def _events(*items: tuple[str, JsonObject]) -> list[EventRecord]:
    return [
        EventRecord(id=index, run_id=RUN, ts=1000.0 + index, kind=kind, data=data)
        for index, (kind, data) in enumerate(items, start=1)
    ]


def _reply(step: int, *tools: str) -> tuple[str, JsonObject]:
    return "assistant", {"step": step, "text": "", "tool_calls": list(tools)}


def _call(call_id: str, tool: str, args: JsonObject, parent: str | None = None) -> tuple[str, JsonObject]:
    data: JsonObject = {"call_id": call_id, "tool": tool, "args": args, "timeout_s": 30.0}
    if parent is not None:
        data = {**data, "via": "code", "parent_call_id": parent}
    return "tool_call", data


def _result(call_id: str, tool: str, kind: str, target: str, ok: bool, text: str) -> tuple[str, JsonObject]:
    decision: JsonObject = {
        "verdict": "allow",
        "source": "preset",
        "reason": "",
        "rule_id": None,
        "answered_by": "policy",
        "preset": "yolo",
        "tainted": False,
    }
    return "tool_result", {
        "call_id": call_id,
        "tool": tool,
        "ok": ok,
        "refused": False,
        "steered": False,
        "text": text,
        "images": [],
        "kind": kind,
        "risk": "low" if kind else "",
        "target": target,
        "summary": f"{tool} {target}",
        "tally": None,
        "tainted": False,
        "decision": decision if kind else None,
        "flags": [],
    }


def _call_of(run: RecordedRun, call_id: str) -> RecordedCall:
    return next(call for call in run.calls if call.call_id == call_id)


def _reasons(run: RecordedRun) -> list[SpanReason | None]:
    return [span.reason for span in unreplayable(run)]


def test_dots_loop_is_read_step_by_step_with_its_nested_calls_and_its_own_reads_before_the_first_reply() -> None:
    cut: str = "head\n...[9000 chars omitted]...\ntail"
    events: list[EventRecord] = _events(
        _call("call_skill_0_run_trace", "skill", {"name": "follow-up"}),
        _result("call_skill_0_run_trace", "skill", "read", "follow-up", True, "Skill follow-up"),
        _reply(1, "write_file", "code_run"),
        _call("c1", "write_file", {"path": "notes.md", "content": "# Notes"}),
        _result("c1", "write_file", "write", "/w/notes.md", True, "wrote notes.md"),
        _call("c2", "code_run", {"code": "print(1)"}),
        _call("c2a", "read_file", {"path": "notes.md"}, parent="c2"),
        _result("c2a", "read_file", "read", "/w/notes.md", True, "# Notes"),
        _result("c2", "code_run", "shell", "python", True, cut),
        ("evidence_reminder", {"open_acts": [{"kind": "file", "tool": "write_file", "target": "/w/notes.md"}]}),
        _reply(2, "finish"),
        _call("c3", "finish", {"success": True, "answer": "Done."}),
        _result("c3", "finish", "meta", "", True, "Finished."),
        ("steer", {"text": "use the browser", "files": []}),
        ("run_finished", {"status": "failed"}),
    )
    run: RecordedRun = parse_run(_header("anthropic:claude-sonnet-5-5", "unverified"), events)
    assert run.harness == "dot"
    assert trace_recovered(run)
    assert [step.number for step in run.steps] == [1, 2]
    assert _call_of(run, "call_skill_0_run_trace").step == DOTS_OWN_STEP
    assert [(call.call_id, call.step) for call in run.calls[1:]] == [("c1", 1), ("c2", 1), ("c2a", 1), ("c3", 2)]
    nested: RecordedCall = _call_of(run, "c2a")
    assert nested.parent_call_id == "c2"
    code_result: RecordedResult | None = _call_of(run, "c2").result
    assert code_result is not None and code_result.text_cut and code_result.action is not None
    assert code_result.action.kind == "shell"
    written: RecordedResult | None = _call_of(run, "c1").result
    assert written is not None and written.ok and not written.handed_off and written.tainted is False
    assert [act.target for act in run.reminders[0].open_acts] == ["/w/notes.md"]
    # The owner's words are a span the trace tells but no replay serves yet; everything else is replayable.
    assert _reasons(run) == ["owner_input"]


def test_a_claude_code_run_places_a_call_in_the_step_its_reply_names_and_leaves_overlapping_ones_unplaced() -> None:
    events: list[EventRecord] = _events(
        _call("mcp-1", "shell", {"command": "ls"}),
        _reply(1, "shell"),
        _result("mcp-1", "shell", "shell", "ls", True, "[exit 0]"),
        # Two calls asked in one turn, the second reply written between them: the trace cannot place them.
        _call("mcp-2", "read_file", {"path": "a.md"}),
        _reply(2, "read_file", "browser_open"),
        _call("mcp-3", "browser_open", {"url": "https://example.com"}),
        _result("mcp-2", "read_file", "read", "/w/a.md", True, "a"),
        _result("mcp-3", "browser_open", "browser_navigate", "https://example.com", True, "page"),
        _reply(3, "finish"),
        _call("mcp-4", "finish", {"success": True, "answer": "Done."}),
        _result("mcp-4", "finish", "meta", "", True, "Finished."),
        ("approval_auto", {"approval_id": "apr_1"}),
        ("run_finished", {"status": "done"}),
    )
    run: RecordedRun = parse_run(_header("claude_code:sonnet", "finished"), events)
    assert run.harness == "claude_code"
    assert trace_recovered(run)
    assert [(call.call_id, call.step) for call in run.calls] == [
        ("mcp-1", 1),
        ("mcp-2", None),
        ("mcp-3", None),
        ("mcp-4", None),
    ]
    # A recorded answer is fixture data: it is named, never served as an authorization.
    assert _reasons(run) == ["fixture_only"]


def test_an_opencode_run_marks_opencodes_own_tools_unsupported_and_keeps_dots_bridged_ones() -> None:
    events: list[EventRecord] = _events(
        _call("call-1", f"{OPENCODE_TOOL_PREFIX}bash", {"command": "ls"}),
        ("tool_result", {"call_id": "call-1", "tool": "opencode_bash", "ok": True, "text": "a\nb", "kind": ""}),
        _call("call-2", "update_plan", {"steps": []}),
        _result("call-2", "update_plan", "meta", "", True, "Plan kept."),
        _reply(1, "opencode_bash", "update_plan"),
        ("run_finished", {"status": "done"}),
    )
    run: RecordedRun = parse_run(_header("opencode:big-pickle", "finished"), events)
    assert run.harness == "opencode"
    assert _call_of(run, "call-1").native and not _call_of(run, "call-2").native
    assert _reasons(run) == ["opencode_native"]
    # An unsupported span is no ambiguity: the trace is recovered, and says what it cannot replay.
    assert trace_recovered(run)


def test_an_ambiguous_span_keeps_the_trace_from_being_recovered_and_says_why() -> None:
    events: list[EventRecord] = _events(
        _reply(1, "read_file", "read_file"),
        _call("r1", "read_file", {"path": "a.md"}),
        _result("r1", "read_file", "read", "/w/a.md", True, "a"),
        # The same id again: which result is whose cannot be told.
        _call("r1", "read_file", {"path": "b.md"}),
        _result("r1", "read_file", "read", "/w/b.md", True, "b"),
        # A result whose call is not on record, and a call stranded by a stop.
        _result("ghost", "shell", "shell", "ls", True, "x"),
        _reply(2, "shell"),
        _call("s1", "shell", {"command": "sleep 100"}),
        ("run_finished", {"status": "cancelled"}),
    )
    run: RecordedRun = parse_run(_header("anthropic:claude-sonnet-5-5", "stopped"), events)
    assert not trace_recovered(run)
    assert sorted(str(reason) for reason in _reasons(run)) == [
        "repeated_call_id",
        "repeated_call_id",
        "result_without_call",
        "stranded",
    ]


def test_a_step_whose_calls_are_not_the_ones_its_reply_named_is_ambiguous() -> None:
    events: list[EventRecord] = _events(
        _reply(1, "read_file"),
        _call("r1", "shell", {"command": "ls"}),
        _result("r1", "shell", "shell", "ls", True, "x"),
        ("run_finished", {"status": "done"}),
    )
    run: RecordedRun = parse_run(_header("ollama:gemma4:cloud", "finished"), events)
    assert _reasons(run) == ["calls_unlike_reply"]
    assert not trace_recovered(run)


def test_a_step_the_owner_did_is_told_apart_from_a_call_the_gate_let_through() -> None:
    handed: tuple[str, JsonObject] = _result("b1", "browser_act", "browser_click", "https://a.example", True, "done")
    handed[1]["decision"] = None
    events: list[EventRecord] = _events(
        _reply(1, "browser_act"),
        _call("b1", "browser_act", {"steps": []}),
        handed,
        ("run_finished", {"status": "done"}),
    )
    run: RecordedRun = parse_run(_header("anthropic:claude-sonnet-5-5", "finished"), events)
    result: RecordedResult | None = _call_of(run, "b1").result
    assert result is not None and result.handed_off


def test_a_run_without_its_end_on_record_is_not_recovered() -> None:
    events: list[EventRecord] = _events(_reply(1), ("steer", {"text": "go on", "files": []}))
    assert not trace_recovered(parse_run(_header("anthropic:claude-sonnet-5-5", "active"), events))


def test_the_harness_is_the_runs_way_and_opencode_go_is_dots_loop() -> None:
    assert [harness_of(model) for model in ("claude_code:opus", "opencode:big-pickle", "opencode_go:glm-5.3")] == [
        "claude_code",
        "opencode",
        "dot",
    ]
    assert OPENCODE_TOOL_PREFIX == TOOL_PREFIX
