"""Enter or Space that names no element (item 2564): in a mode that reviews a step before it runs, the first such key of
a batch is judged as a press of the control the tab's last snapshot shows with the focus (Playwright marks it
``[active]``), as a click on it is, and is pressed there. Where the snapshot shows no such element, Enter
is still judged as a send. Yolo and free mode do as before: the focus is not read and the key is not moved
(docs/freedom.md)."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from dotagent.agent.judge import ClickFacts, ClickJudgment
from dotagent.browser.snapshot import SnapshotLine, controls_near, focused_ref, line_for_ref, parse_snapshot
from dotagent.browser.types import ActOutcome, PageView, Step
from dotagent.config import load_default_config
from dotagent.policy.types import ApprovalMode
from dotagent.tools.base import PreparedCall
from dotagent.tools.browser import build_browser_tools
from dotagent.tools.context import ToolContext

URL: str = "https://app.example/inbox"
# A page whose last snapshot shows the focus on the button "Delete account".
ON_DELETE: str = """- generic [ref=e1]:
  - button "Open details" [ref=e2]
  - button "Delete account" [active] [ref=e3]
  - button "Post update" [ref=e4]"""
ON_POST: str = ON_DELETE.replace(" [active]", "").replace('"Post update" [ref=e4]', '"Post update" [active] [ref=e4]')
ON_DETAILS: str = ON_DELETE.replace(" [active]", "").replace(
    '"Open details" [ref=e2]', '"Open details" [active] [ref=e2]'
)
# A chat's box with the focus, which Enter sends from with no button beside it.
ON_MESSAGE: str = """- generic [ref=e1]:
  - textbox "Message #general" [active] [ref=e2]"""
# Nothing has the focus: Playwright marks the page's root.
ON_NOTHING: str = """- generic [active] [ref=e1]:
  - button "Delete account" [ref=e3]"""
SENDS: frozenset[str] = frozenset({"external_send", "message_send"})


def _view() -> PageView:
    return PageView(
        tab_index=0,
        url=URL,
        title="Inbox",
        status=200,
        mode="full",
        body="",
        overlay="",
        overlays=0,
        offscreen_refs=0,
        tabs=(),
        notes=(),
    )


@dataclass
class _Browser:
    """The browser as a batch is judged and run on it: its last snapshot, and the steps it was handed."""

    lines: tuple[SnapshotLine, ...]
    focus_reads: int = 0
    acted: list[tuple[Step, ...]] = field(default_factory=list)

    def peek_line(self, thread_id: str, ref: str) -> str | None:
        return line_for_ref(self.lines, ref)

    def peek_near(self, thread_id: str, ref: str) -> tuple[str, ...]:
        return controls_near(self.lines, ref)

    def peek_at(self, thread_id: str, x: float, y: float) -> tuple[str, ...]:
        return ()

    def peek_focus(self, thread_id: str) -> str | None:
        self.focus_reads += 1
        return focused_ref(self.lines)

    def current_url(self, thread_id: str) -> str:
        return URL

    def held_back(self, thread_id: str, text: str) -> str:
        return text

    async def act(
        self, thread_id: str, steps: Sequence[Step], accept_dialogs: bool, secret_check: object, hide: bool
    ) -> ActOutcome:
        self.acted.append(tuple(steps))
        return ActOutcome(steps=(), stopped=None, view=_view())


class _Judge:
    """A typed judge that finds nothing in a label."""

    async def judge_click(self, facts: ClickFacts, run_id: str) -> ClickJudgment:
        return ClickJudgment(reasons=(), note="")


def _context(browser: _Browser, approvals: ApprovalMode, free: bool) -> ToolContext:
    runtime: Any = SimpleNamespace(config=load_default_config(), approvals=SimpleNamespace(free=free), judge=_Judge())
    return ToolContext(
        runtime=cast(Any, runtime),
        browser=cast(Any, browser),
        run_id="run_keys",
        agent_id=None,
        thread_id="thr_keys",
        mode="task",
        approvals=approvals,
        questions="leave",
        workspace=Path("."),
        gate=cast(Any, None),
        cancel=asyncio.Event(),
        output_chars=20_000,
        facts=cast(Any, lambda: None),
    )


async def _prepared(
    snapshot: str, steps: list[dict[str, str]], approvals: ApprovalMode, free: bool
) -> tuple[PreparedCall, _Browser, ToolContext]:
    browser: _Browser = _Browser(parse_snapshot(snapshot))
    ctx: ToolContext = _context(browser, approvals, free)
    tool = next(tool for tool in build_browser_tools() if tool.spec.name == "browser_act")
    return await tool.prepare({"steps": steps}, ctx), browser, ctx


@pytest.mark.parametrize(
    ("snapshot", "key", "flag", "name"),
    [
        (ON_DELETE, "Enter", "destructive", "Delete account"),
        (ON_DELETE, "Space", "destructive", "Delete account"),
        (ON_POST, "Enter", "public_post", "Post update"),
        (ON_POST, " ", "public_post", "Post update"),
    ],
)
async def test_a_reviewed_key_is_judged_as_a_press_of_the_control_with_the_focus_and_pressed_there(
    snapshot: str, key: str, flag: str, name: str
) -> None:
    prepared, browser, ctx = await _prepared(snapshot, [{"action": "press", "key": key}], "supervised", False)

    assert flag in prepared.action.flags
    assert not SENDS & set(prepared.action.flags)
    assert name in prepared.action.summary
    await prepared.run(ctx)
    # What was judged is what is pressed, wherever the page moved the focus since its snapshot.
    focused: str | None = focused_ref(browser.lines)
    assert browser.acted == [(Step(action="press", key=key, ref=focused),)]


async def test_enter_on_a_harmless_control_is_not_judged_as_a_send() -> None:
    prepared, _, _ = await _prepared(ON_DETAILS, [{"action": "press", "key": "Enter"}], "auto", False)

    assert prepared.action.flags == ()
    assert "Open details" in prepared.action.summary


async def test_enter_in_a_focused_field_is_still_judged_as_a_send() -> None:
    """A field's name and the buttons near it may say nothing of what Enter sends from it (a chat's box with no Send
    beside it): the key is not bound to the field, and asks as a send as before."""
    prepared, browser, ctx = await _prepared(ON_MESSAGE, [{"action": "press", "key": "Enter"}], "ask", False)

    assert SENDS.issubset(prepared.action.flags)
    await prepared.run(ctx)
    assert browser.acted == [(Step(action="press", key="Enter"),)]


@pytest.mark.parametrize("key", ["Enter", "Space"])
async def test_a_key_where_the_snapshot_shows_no_control_with_the_focus_is_judged_as_before(key: str) -> None:
    prepared, browser, ctx = await _prepared(ON_NOTHING, [{"action": "press", "key": key}], "supervised", False)

    # Enter sends what is not known (item 682); Space presses nothing Dot can name.
    assert (set(prepared.action.flags) >= SENDS) == (key == "Enter")
    assert "destructive" not in prepared.action.flags
    await prepared.run(ctx)
    assert browser.acted == [(Step(action="press", key=key),)]


async def test_only_the_first_step_is_bound_to_the_snapshots_focus() -> None:
    """A Tab moves the focus where Dot cannot tell before the batch runs: the Enter after it is judged as a send."""
    prepared, browser, ctx = await _prepared(
        ON_DETAILS, [{"action": "press", "key": "Tab"}, {"action": "press", "key": "Enter"}], "supervised", False
    )

    assert set(prepared.action.flags) >= SENDS
    await prepared.run(ctx)
    assert browser.acted == [(Step(action="press", key="Tab"), Step(action="press", key="Enter"))]


@pytest.mark.parametrize(
    ("approvals", "free"), [("yolo", False), ("yolo", True), ("supervised", True), ("auto", True), ("ask", True)]
)
@pytest.mark.parametrize("key", ["Enter", "Space"])
async def test_yolo_and_free_mode_neither_read_the_focus_nor_move_the_key(
    approvals: ApprovalMode, free: bool, key: str
) -> None:
    prepared, browser, ctx = await _prepared(ON_DELETE, [{"action": "press", "key": key}], approvals, free)

    assert (set(prepared.action.flags) >= SENDS) == (key == "Enter")
    assert "destructive" not in prepared.action.flags
    await prepared.run(ctx)
    assert browser.focus_reads == 0
    assert browser.acted == [(Step(action="press", key=key),)]
