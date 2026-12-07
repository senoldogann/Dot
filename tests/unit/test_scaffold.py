"""The scaffold of a run: the one context every model has, the tier that follows its refused tool calls, the reminders
of a weak model, and the profile those come from, read from a real database file."""

import sqlite3
import time
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import pytest_asyncio

from dotagent.agent.scaffold import Scaffold, choose_tier, reminder_due, scaffold_event, scaffold_for, summarise_point
from dotagent.cli_profile import render_profile
from dotagent.config import CONTEXT_TOKENS, AgentConfig, AppConfig, OllamaConfig, load_default_config
from dotagent.core.types import JsonObject
from dotagent.desktop.render import render_snapshot
from dotagent.desktop.types import AppView, Node, Snapshot, SnapshotView
from dotagent.desktop.views import ViewRequest, build_view
from dotagent.llm.ollama import num_ctx_for
from dotagent.llm.types import INVALID_ARGUMENTS_KEY
from dotagent.store.db import Store
from dotagent.store.models import RunRecord
from dotagent.store.stats import ModelProfile, RunEventCounts, read_model_profile, read_profile_runs, read_run_counts
from dotagent.tools.desktop import snapshot_budget

# The packaged defaults: tool_output_chars 12 000, scaffold "fixed", profile_min_calls 50, weak_refusal_share 0.1,
# reminder_every 6.
DEFAULTS: AgentConfig = load_default_config().agent
MEASURED: AgentConfig = DEFAULTS.model_copy(update={"scaffold": "measured"})


def _profile(model: str, tool_calls: int, refused_calls: int) -> ModelProfile:
    return ModelProfile(
        model=model,
        runs=30,
        steps=300,
        tool_calls=tool_calls,
        tool_errors=refused_calls,
        refused_calls=refused_calls,
        invalid_arguments=0,
        empty_replies=0,
        stalls=0,
        compactions=0,
    )


def test_every_model_has_the_one_context_and_a_run_summarises_at_its_share() -> None:
    quiet: ModelProfile = _profile("ollama:a", 0, 0)
    scaffold: Scaffold = scaffold_for(DEFAULTS, quiet)
    assert (CONTEXT_TOKENS, scaffold.tool_output_chars) == (400_000, 12000)
    assert summarise_point(DEFAULTS) == 340_000
    assert scaffold_event(scaffold, DEFAULTS) == {
        "model": "ollama:a",
        "context_tokens": 400_000,
        "summarise_at": 340_000,
        "tool_output_chars": 12000,
        "tier": "standard",
        "reason": '[agent] scaffold is "fixed"',
        "reminder_every": None,
    }
    # The point follows [agent] context_summarise_share, of the same context for every model.
    early: AgentConfig = DEFAULTS.model_copy(update={"context_summarise_share": 0.5})
    assert summarise_point(early) == 200_000


def test_the_text_of_a_desktop_window_keeps_half_of_a_small_tool_result() -> None:
    config: AppConfig = load_default_config()
    assert snapshot_budget(config, config.agent.tool_output_chars) == 8500
    # 3000 characters leave nothing next to the 3500 kept for the rest of a result: half of the result is the floor.
    assert snapshot_budget(config, 3000) == 1500


def test_a_window_shown_to_a_run_with_the_least_tool_output_fits_in_one_of_its_tool_results() -> None:
    # The least [agent] tool_output_chars may be set to: 2000 characters.
    config: AppConfig = load_default_config()
    least: AgentConfig = config.agent.model_copy(update={"tool_output_chars": 2000})
    output_chars: int = scaffold_for(least, _profile("ollama:a", 0, 0)).tool_output_chars
    rows: tuple[Node, ...] = tuple(
        Node(
            ref=ref,
            role="AXStaticText",
            subrole="",
            label=f"Row {ref} of a long list",
            value="",
            frame=None,
            enabled=True,
            focused=False,
            selected=False,
            indent=0,
        )
        for ref in range(1, 600)
    )
    snapshot: Snapshot = Snapshot(
        pid=1, nodes=rows, elements={}, next_ref=600, truncated=False, elapsed_ms=0.0, skipped={}
    )
    app: AppView = AppView(pid=1, name="Lister", bundle_id=None, frontmost=True, windows=())
    budget: int = snapshot_budget(config, output_chars)
    request: ViewRequest = ViewRequest(scope="window", ref=None, query=None, full=True, max_chars=budget)
    view: SnapshotView = build_view(app, "Window", snapshot, request, None, 1.0, ()).view
    shown: str = render_snapshot(view, "0" * 16)
    # The view leaves rows out and says so, and the whole of it fits: the executor has nothing to cut from its middle.
    assert (output_chars, budget) == (2000, 1000)
    assert view.omitted > 0
    assert len(shown) <= output_chars, len(shown)


def test_the_tier_is_measured_only_when_asked_and_a_hand_set_tier_always_wins() -> None:
    flaky: ModelProfile = _profile("ollama:a", 100, 10)
    assert choose_tier(DEFAULTS, flaky) == ("standard", '[agent] scaffold is "fixed"')
    assert choose_tier(MEASURED, flaky) == (
        "weak",
        "10 of 100 tool calls in the newest 30 runs were refused before they ran (10.0%), at or above 10%",
    )
    assert choose_tier(MEASURED, _profile("ollama:a", 100, 9))[0] == "standard"
    assert choose_tier(MEASURED, _profile("ollama:a", 49, 49)) == (
        "standard",
        "49 tool calls measured, 50 needed for a judgement",
    )
    by_hand: AgentConfig = DEFAULTS.model_copy(update={"tiers": {"ollama:a": "weak", "ollama:b": "standard"}})
    assert choose_tier(by_hand, _profile("ollama:a", 0, 0)) == ("weak", "set by hand in [agent] tiers")
    measured_by_hand: AgentConfig = by_hand.model_copy(update={"scaffold": "measured"})
    assert choose_tier(measured_by_hand, _profile("ollama:b", 100, 90))[0] == "standard"
    assert scaffold_for(by_hand, _profile("ollama:a", 0, 0)).reminder_every == 6
    assert scaffold_for(by_hand, _profile("ollama:b", 0, 0)).reminder_every is None


def test_a_weak_model_is_reminded_every_few_steps_of_a_task_or_research_run() -> None:
    weak: Scaffold = scaffold_for(MEASURED, _profile("ollama:a", 100, 50))
    assert not reminder_due(weak, "task", 5, 0)
    assert reminder_due(weak, "task", 6, 0)
    assert not reminder_due(weak, "task", 11, 6)
    assert reminder_due(weak, "task", 12, 6)
    assert reminder_due(weak, "research", 6, 0)
    assert not reminder_due(weak, "chat", 6, 0)
    standard: Scaffold = scaffold_for(MEASURED, _profile("ollama:a", 100, 0))
    assert not reminder_due(standard, "task", 60, 0)


def test_a_cloud_model_is_asked_for_the_cloud_window_and_a_model_on_this_mac_for_num_ctx() -> None:
    ollama: OllamaConfig = load_default_config().providers.ollama
    assert (num_ctx_for("gpt-oss:20b", ollama), num_ctx_for("deepseek-v4.1-flash:cloud", ollama)) == (65536, 262144)


def _call(call_id: str, args: JsonObject) -> tuple[str, JsonObject]:
    return "tool_call", {"call_id": call_id, "tool": "shell", "args": args}


def _result(call_id: str, ok: bool, risk: str) -> tuple[str, JsonObject]:
    return "tool_result", {"call_id": call_id, "tool": "shell", "ok": ok, "text": "", "images": [], "risk": risk}


def _reply(text: str, tools: list[str]) -> tuple[str, JsonObject]:
    return "assistant", {"step": 1, "text": text, "tool_calls": list(tools)}


async def _run(store: Store, thread_id: str, model: str, events: list[tuple[str, JsonObject]]) -> RunRecord:
    run: RunRecord = await store.create_run(
        thread_id, "goal", "task", model, None, "test", "medium", "standard", None, "ask", False, None, None
    )
    for kind, data in events:
        await store.add_event(run.id, kind, data)
    await store.set_run_steps(run.id, len(events))
    await store.add_run_tokens(run.id, 1000, 100)
    return run


@pytest_asyncio.fixture
async def database(tmp_path: Path) -> AsyncIterator[Path]:
    path: Path = tmp_path / "dot.sqlite3"
    store: Store = await Store.open(path, tmp_path / "screenshots")
    thread = await store.create_thread("t", "test")
    newest: RunRecord = await _run(
        store,
        thread.id,
        "ollama:a",
        [
            _call("1", {"command": "ls"}),
            _result("1", True, "low"),
            # Refused before it ran: arguments that were not JSON.
            _call("2", {INVALID_ARGUMENTS_KEY: "{"}),
            _result("2", False, ""),
            # Ran and failed: the environment's doing, not a refusal.
            _call("3", {"command": "false"}),
            _result("3", False, "low"),
            _reply("  ", []),
            _reply("", ["shell"]),
            _reply("The answer.", []),
            ("stall", {"warnings": 1}),
            ("compacted", {"compaction": 1}),
        ],
    )
    await store.finish_run(newest.id, "done", "answer")
    older: RunRecord = await _run(store, thread.id, "ollama:a", [_call("1", {"command": "x"}), _result("1", False, "")])
    await store.finish_run(older.id, "failed", "error")
    # Neither an unfinished run nor another model's run counts.
    await _run(store, thread.id, "ollama:a", [_call("1", {"command": "y"}), _result("1", False, "")])
    other: RunRecord = await _run(store, thread.id, "ollama:b", [_call("1", {"command": "z"}), _result("1", False, "")])
    await store.finish_run(other.id, "done", "answer")
    await store.close()
    now: float = time.time()
    with sqlite3.connect(path) as connection:
        connection.execute("UPDATE runs SET created_at = ? WHERE id = ?", (now - 100, older.id))
        connection.execute("UPDATE runs SET created_at = ? WHERE id = ?", (now - 50, newest.id))
    yield path


def test_the_profile_counts_the_newest_finished_runs_of_one_model(database: Path) -> None:
    profile: ModelProfile = read_model_profile(database, "ollama:a", 30)
    assert (profile.runs, profile.steps) == (2, 13)
    assert (profile.tool_calls, profile.tool_errors, profile.refused_calls) == (4, 3, 2)
    assert (profile.invalid_arguments, profile.empty_replies, profile.stalls, profile.compactions) == (1, 1, 1, 1)
    newest: ModelProfile = read_model_profile(database, "ollama:a", 1)
    assert (newest.runs, newest.tool_calls, newest.refused_calls) == (1, 3, 1)
    assert read_model_profile(database, "ollama:none", 30).runs == 0


def test_a_profile_and_the_scaffold_of_the_next_run_are_rendered_in_plain_words(database: Path) -> None:
    profile: ModelProfile = read_model_profile(database, "ollama:a", 30)
    assert render_profile(profile, scaffold_for(MEASURED, profile)) == [
        "ollama:a, its newest 2 finished runs: 13 steps",
        "  tools: 4 calls, 3 failed (75 %), 2 refused before they ran (50 %), 1 with arguments that were not valid "
        "JSON",
        "  replies with neither text nor a tool call 1, stalls 1, compactions 1",
        "Its next run:",
        "  context 400,000 tokens, tool output up to 12,000 characters",
        "  tier standard: 4 tool calls measured, 50 needed for a judgement",
        "  no reminders of the goal",
    ]
    unknown: ModelProfile = read_model_profile(database, "ollama:none", 30)
    weak: AgentConfig = DEFAULTS.model_copy(update={"tiers": {"ollama:none": "weak"}})
    assert render_profile(unknown, scaffold_for(weak, unknown)) == [
        "ollama:none: no finished runs yet",
        "Its next run:",
        "  context 400,000 tokens, tool output up to 12,000 characters",
        "  tier weak: set by hand in [agent] tiers",
        "  reminded of the goal every 6 steps in task and research runs",
    ]


async def test_the_store_reads_again_only_the_runs_whose_events_changed(
    database: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Item 1918: a profile read at every run's start reads the events of a finished run once, and again only when a
    run finished since or its events changed; what it gives is what a whole read gives."""
    read: list[list[str]] = []

    def counting(path: Path, model: str, run_ids: list[str]) -> dict[str, RunEventCounts]:
        read.append(list(run_ids))
        return read_run_counts(path, model, run_ids)

    monkeypatch.setattr("dotagent.store.db.read_run_counts", counting)
    store: Store = await Store.open(database, tmp_path / "screenshots")
    try:
        first: ModelProfile = await store.model_profile("ollama:a", 30)
        again: ModelProfile = await store.model_profile("ollama:a", 30)
        whole_first: ModelProfile = read_model_profile(database, "ollama:a", 30)
        older: str = read_profile_runs(database, "ollama:a", 30)[-1].id
        thread_id: str = (await store.get_run(older)).thread_id
        later: RunRecord = await _run(store, thread_id, "ollama:a", [("stall", {"warnings": 1})])
        await store.finish_run(later.id, "done", "answer")
        after_a_run: ModelProfile = await store.model_profile("ollama:a", 30)
        whole_after_a_run: ModelProfile = read_model_profile(database, "ollama:a", 30)
        await store.add_event(older, "compacted", {"compaction": 2})
        after_an_event: ModelProfile = await store.model_profile("ollama:a", 30)
        whole_after_an_event: ModelProfile = read_model_profile(database, "ollama:a", 30)
    finally:
        await store.close()
    assert first == again == whole_first
    assert (first.runs, after_a_run.runs, after_a_run.stalls) == (2, 3, 2)
    assert after_a_run == whole_after_a_run
    assert after_an_event == whole_after_an_event
    assert after_an_event.compactions == 2
    assert [len(read[0]), *read[1:]] == [2, [], [later.id], [older]]
