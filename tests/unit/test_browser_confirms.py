"""A page's confirm() in a batch that accepts dialogs (item 2565): in a mode that reviews a step before it runs, the
confirm is accepted only when its words ask for nothing beyond what the step that opened it was judged as and approved
for (a deletion for a click on "Delete account", nothing for one on "Open details"), so ``accept_dialogs`` stands for
no yes the owner was not asked. A harmless confirm is accepted as before, a payment's never. Yolo and free mode accept
as before (docs/freedom.md)."""

import asyncio
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from playwright.async_api import Dialog

from dotagent.agent.judge import ClickFacts, ClickJudgment
from dotagent.browser.pages import Tab, _on_dialog
from dotagent.browser.safety import dialog_flags, focus_seen, presses_at_focus
from dotagent.browser.snapshot import SnapshotLine, focused_ref, line_for_ref, parse_snapshot
from dotagent.browser.types import ActOutcome, JudgedRun, PageView, Step
from dotagent.config import load_default_config
from dotagent.core.errors import ApprovalRejected
from dotagent.policy.elements import Element
from dotagent.policy.types import ActionInfo, ApprovalMode, Flag
from dotagent.tools.base import PreparedCall
from dotagent.tools.browser import build_browser_tools
from dotagent.tools.context import ToolContext

URL: str = "https://app.example/settings"
PAGE: str = """- generic [ref=e1]:
  - button "Open details" [ref=e2]
  - button "Delete account" [ref=e3]
  - button "Tidy up" [ref=e4]
  - button "Send message" [ref=e5]"""
DELETES: str = "Are you sure you want to delete your account?"


@pytest.mark.parametrize(
    ("message", "flags"),
    [
        (DELETES, {"destructive"}),
        ("Send this message now?", {"external_send", "message_send"}),
        ("Publish this post?", {"public_post"}),
        ("Proceed?", set()),
        ("Leave this page? Changes you made may not be saved.", set()),
    ],
)
def test_a_confirm_is_judged_by_its_words_as_a_control_of_that_label(message: str, flags: set[str]) -> None:
    assert dialog_flags(message) == flags


class _Dialog:
    type: str = "confirm"

    def __init__(self, message: str) -> None:
        self.message: str = message
        self.answer: str = ""

    async def accept(self) -> None:
        self.answer = "accepted"

    async def dismiss(self) -> None:
        self.answer = "dismissed"


async def _answer(message: str, accept_confirms: bool, effects: frozenset[Flag] | None) -> tuple[str, str]:
    tab: Any = SimpleNamespace(events=0, accept_confirms=accept_confirms, confirm_effects=effects, notes=[])
    dialog: _Dialog = _Dialog(message)
    await _on_dialog(cast(Tab, tab), cast(Dialog, dialog))
    return dialog.answer, tab.notes[-1]


@pytest.mark.parametrize(
    ("message", "effects", "answer"),
    [
        # The step that opened it was a deletion: its confirm is its own.
        (DELETES, frozenset({"destructive"}), "accepted"),
        # A harmless step's confirm that deletes, sends or posts is no yes of the owner's.
        (DELETES, frozenset(), "dismissed"),
        ("Send this message now?", frozenset({"destructive"}), "dismissed"),
        ("Publish this post?", frozenset({"external_send", "message_send"}), "dismissed"),
        # A confirm that asks for nothing of the sort is accepted, as before.
        ("Proceed?", frozenset(), "accepted"),
        # A payment's never, whatever the step.
        ("Pay $19.90 now?", frozenset({"financial", "destructive"}), "dismissed"),
        # Yolo and free mode bind nothing: as before.
        (DELETES, None, "accepted"),
    ],
)
async def test_a_confirm_is_accepted_for_what_its_step_was_approved_as_and_no_more(
    message: str, effects: frozenset[Flag] | None, answer: str
) -> None:
    got, note = await _answer(message, True, effects)

    assert got == answer
    assert note.startswith(f"confirm dialog {answer}: {message}")


async def test_the_model_is_told_why_a_confirm_its_step_was_not_approved_for_was_dismissed() -> None:
    _, note = await _answer(DELETES, True, frozenset())

    assert "it asks for destructive, which the step that opened it was not judged and approved as" in note
    _, plain = await _answer(DELETES, False, frozenset())
    assert "repeat the batch with accept_dialogs=true" in plain
    _, paying = await _answer("Pay $19.90 now?", True, None)
    assert "it asks to pay, which Dot never accepts" in paying
    assert "repeat the batch" not in paying


def _view() -> PageView:
    return PageView(
        tab_index=0,
        url=URL,
        title="Settings",
        status=200,
        mode="full",
        body="",
        overlay="",
        overlays=0,
        offscreen_refs=0,
        tabs=(),
        notes=(),
    )


async def _no_text() -> str:
    """The page's text, which names no amount."""
    return ""


@dataclass
class _Browser:
    """The browser as a batch is judged and run on it: its last snapshot, what has the focus as a key goes down
    (``live``, the snapshot's own focus unless a test moved it), how it was asked to run the batch (``plain``: with no
    confirm bound to a step, whether it accepts them; ``bound``: what each step's confirm may ask for), and the steps
    that went out. A key that presses what has the focus goes through the batch's press check first, as
    :meth:`BrowserSession.act_judged` runs it: a refusal leaves it, and the steps after it, unsent."""

    lines: tuple[SnapshotLine, ...]
    live: tuple[SnapshotLine, ...] | None = None
    plain: list[bool] = field(default_factory=list)
    bound: list[tuple[frozenset[Flag], ...]] = field(default_factory=list)
    # The elements the card named, which a step that names one checks right before it acts (item 2647).
    names: list[Mapping[str, Element]] = field(default_factory=list)
    sent: list[tuple[Step, ...]] = field(default_factory=list)

    def peek_lines(self, thread_id: str) -> None:
        # No snapshot to read a site action's locators from (item 2638): the batch is not noted for one.
        return None

    def holds_back(self, thread_id: str) -> bool:
        return False

    def peek_line(self, thread_id: str, ref: str) -> str | None:
        return line_for_ref(self.lines, ref)

    def peek_near(self, thread_id: str, ref: str) -> tuple[str, ...]:
        return ()

    def peek_at(self, thread_id: str, x: float, y: float) -> tuple[str, ...]:
        return ()

    def peek_focus(self, thread_id: str) -> str | None:
        return focused_ref(self.lines)

    def current_url(self, thread_id: str) -> str:
        return URL

    def held_back(self, thread_id: str, text: str) -> str:
        return text

    def mask_held(self, thread_id: str, error: Exception) -> None:
        return None

    async def act_judged(
        self,
        thread_id: str,
        steps: Sequence[Step],
        judged: JudgedRun,
        secret_check: object,
        hide: bool,
        approved: Mapping[str, Element],
    ) -> ActOutcome:
        if judged.effects is None:
            self.plain.append(judged.accept_confirms)
        else:
            self.bound.append(judged.effects)
        self.names.append(dict(approved))
        went: list[Step] = []
        for index, step in enumerate(steps, start=1):
            if presses_at_focus(step):
                try:
                    await judged.press_check(index, step, focus_seen(self.live or self.lines), _no_text)
                except ApprovalRejected:
                    break
            went.append(step)
        self.sent.append(tuple(went))
        return ActOutcome(steps=(), stopped=None, view=_view())


class _Gate:
    """The run's gate asked about a key as it goes down: it records what it was asked and says no."""

    def __init__(self) -> None:
        self.asked: list[ActionInfo] = []

    async def authorize(self, info: ActionInfo) -> str:
        self.asked.append(info)
        raise ApprovalRejected("the owner said no", {"tool": info.tool})


@dataclass(frozen=True)
class _Judge:
    """The typed judge: it finds a deletion in "Tidy up", whose label no pattern knows."""

    async def judge_click(self, facts: ClickFacts, run_id: str) -> ClickJudgment:
        return ClickJudgment(reasons=("destructive",) if facts.label == "Tidy up" else (), note="")


async def _run(steps: list[str], accept: bool, approvals: ApprovalMode, free: bool) -> _Browser:
    browser: _Browser = _Browser(parse_snapshot(PAGE))
    runtime: Any = SimpleNamespace(config=load_default_config(), approvals=SimpleNamespace(free=free), judge=_Judge())
    ctx: ToolContext = ToolContext(
        runtime=cast(Any, runtime),
        browser=cast(Any, browser),
        run_id="run_confirms",
        agent_id=None,
        thread_id="thr_confirms",
        mode="task",
        approvals=approvals,
        questions="leave",
        workspace=Path("."),
        gate=cast(Any, None),
        cancel=asyncio.Event(),
        output_chars=20_000,
        facts=cast(Any, lambda: None),
    )
    tool = next(tool for tool in build_browser_tools() if tool.spec.name == "browser_act")
    prepared: PreparedCall = await tool.prepare(
        {"steps": [{"action": "click", "ref": ref} for ref in steps], "accept_dialogs": accept}, ctx
    )
    await prepared.run(ctx)
    return browser


@pytest.mark.parametrize("approvals", ["supervised", "auto", "ask"])
async def test_each_step_of_a_reviewed_batch_binds_the_confirms_it_opens_to_its_own_judgement(
    approvals: ApprovalMode,
) -> None:
    """Step A deletes and step B opens details: a confirm A opens may delete, one B opens may not, though the batch was
    approved as a deletion."""
    browser: _Browser = await _run(["e3", "e2"], True, approvals, False)

    assert browser.bound == [(frozenset({"destructive"}), frozenset())]
    assert browser.plain == []


async def test_a_step_the_typed_judge_read_may_be_confirmed_as_what_the_judge_found() -> None:
    """The judge's findings are the batch's: the step whose label it read may carry what it found, and only that."""
    browser: _Browser = await _run(["e4", "e5"], True, "supervised", False)

    assert browser.bound == [(frozenset({"destructive"}), frozenset({"external_send", "message_send"}))]


async def test_a_reviewed_batch_that_accepts_no_dialogs_runs_as_before() -> None:
    browser: _Browser = await _run(["e3"], False, "supervised", False)

    assert browser.plain == [False]
    assert browser.bound == []


@pytest.mark.parametrize(
    ("approvals", "free"), [("yolo", False), ("yolo", True), ("supervised", True), ("auto", True), ("ask", True)]
)
async def test_yolo_and_free_mode_accept_confirms_as_before(approvals: ApprovalMode, free: bool) -> None:
    browser: _Browser = await _run(["e3", "e2"], True, approvals, free)

    assert browser.plain == [True]
    assert browser.bound == []


async def test_a_reviewed_key_whose_focus_moved_onto_more_than_was_approved_is_asked_and_not_pressed_on_a_no() -> None:
    """The focus moved from "Open details" to "Delete account" between the judgement and the press: the key would
    press a deletion nobody approved, so it is put to the gate naming "Delete account", and the no leaves it
    unpressed."""
    browser: _Browser = _Browser(
        parse_snapshot(PAGE.replace('"Open details" [ref=e2]', '"Open details" [active] [ref=e2]'))
    )
    gate: _Gate = _Gate()
    ctx: ToolContext = _context(browser, "supervised", False, False, gate)
    tool = next(tool for tool in build_browser_tools() if tool.spec.name == "browser_act")
    prepared: PreparedCall = await tool.prepare({"steps": [{"action": "press", "key": "Enter"}]}, ctx)
    assert prepared.action.flags == ()
    browser.lines = parse_snapshot(PAGE.replace('"Delete account" [ref=e3]', '"Delete account" [active] [ref=e3]'))

    await prepared.run(ctx)
    assert [("destructive" in info.flags, "Delete account" in info.summary) for info in gate.asked] == [(True, True)]
    assert browser.sent == [()]


def _context(browser: _Browser, approvals: ApprovalMode, spoken: bool, approved: bool, gate: _Gate) -> ToolContext:
    runtime: Any = SimpleNamespace(config=load_default_config(), approvals=SimpleNamespace(free=False), judge=_Judge())
    return ToolContext(
        runtime=cast(Any, runtime),
        browser=cast(Any, browser),
        run_id="run_confirms",
        agent_id=None,
        thread_id="thr_confirms",
        mode="task",
        approvals=approvals,
        questions="leave",
        workspace=Path("."),
        gate=cast(Any, gate),
        cancel=asyncio.Event(),
        output_chars=20_000,
        facts=cast(Any, lambda: None),
        approved=approved,
        spoken=lambda: spoken,
    )


async def test_a_key_bound_to_the_focus_keeps_the_name_check_of_a_batch_said_yes_to_when_it_accepts_dialogs() -> None:
    """The owner said yes to Enter on the focused "Delete account" (item 2564) in a batch that accepts dialogs: the
    card names the bound ref, and the batch, run bound to its confirms (item 2565), still checks right before the key
    that the element is still "Delete account" (item 2647)."""
    browser: _Browser = _Browser(
        parse_snapshot(PAGE.replace('"Delete account" [ref=e3]', '"Delete account" [active] [ref=e3]'))
    )
    gate: _Gate = _Gate()
    ctx: ToolContext = _context(browser, "supervised", False, True, gate)
    tool = next(tool for tool in build_browser_tools() if tool.spec.name == "browser_act")
    prepared: PreparedCall = await tool.prepare(
        {"steps": [{"action": "press", "key": "Enter"}], "accept_dialogs": True}, ctx
    )
    await prepared.run(ctx)

    assert gate.asked == []
    assert browser.sent == [(Step(action="press", key="Enter"),)]
    assert browser.bound == [(frozenset({"destructive"}),)]
    assert browser.names == [{"e3": Element(role="button", name="Delete account")}]


@pytest.mark.parametrize("approvals", ["yolo", "supervised"])
async def test_a_run_started_by_voice_binds_its_confirms_to_its_steps_in_yolo_too(approvals: ApprovalMode) -> None:
    """A task started by voice waits for a tap before it deletes, in every mode (item 2652): a click on "Open details"
    in a batch that accepts dialogs accepts no confirm that deletes, in yolo as in a reviewed mode. In yolo it refuses
    only what the voice guard asks: a confirm that follows an account is accepted, as it was."""
    browser: _Browser = _Browser(parse_snapshot(PAGE))
    ctx: ToolContext = _context(browser, approvals, True, False, _Gate())
    tool = next(tool for tool in build_browser_tools() if tool.spec.name == "browser_act")
    prepared: PreparedCall = await tool.prepare(
        {"steps": [{"action": "click", "ref": "e2"}], "accept_dialogs": True}, ctx
    )
    await prepared.run(ctx)

    assert browser.plain == []
    [(effects,)] = browser.bound
    assert (await _answer("Delete your account?", True, effects))[0] == "dismissed"
    assert (await _answer("Proceed?", True, effects))[0] == "accepted"
    follow: str = (await _answer("Follow this account?", True, effects))[0]
    assert follow == ("accepted" if approvals == "yolo" else "dismissed")


# Two controls of one kind: the owner approved Enter on the focused "Delete draft"; the page then moved the focus.
TWO_DELETES: str = """- generic [ref=e1]:
  - button "Delete draft" [active] [ref=e3]
  - button "Delete account" [ref=e9]"""


@pytest.mark.parametrize("accept", [True, False])
async def test_a_key_approved_on_one_control_is_not_pressed_where_the_focus_moved_onto_another_of_its_kind(
    accept: bool,
) -> None:
    """The batch was judged and said yes to as Enter on "Delete draft" (e3, a deletion). As the key goes down the focus
    is on "Delete account" (e9), a deletion too, so the flags still match: the yes to "Delete draft" is no yes to
    "Delete account" (item 2647), so the press is put to the gate naming it, and the no leaves it unpressed."""
    browser: _Browser = _Browser(parse_snapshot(TWO_DELETES))
    gate: _Gate = _Gate()
    ctx: ToolContext = _context(browser, "supervised", False, True, gate)
    tool = next(tool for tool in build_browser_tools() if tool.spec.name == "browser_act")
    prepared: PreparedCall = await tool.prepare(
        {"steps": [{"action": "press", "key": "Enter"}], "accept_dialogs": accept}, ctx
    )
    assert "destructive" in prepared.action.flags
    browser.live = parse_snapshot(
        TWO_DELETES.replace(" [active] [ref=e3]", " [ref=e3]").replace("[ref=e9]", "[active] [ref=e9]")
    )

    await prepared.run(ctx)
    assert ["Delete account" in info.summary for info in gate.asked] == [True]
    assert browser.sent == [()]


@pytest.mark.parametrize("approvals", ["yolo", "supervised"])
async def test_a_key_tapped_on_one_control_is_asked_again_where_the_focus_moved_in_a_run_started_by_voice(
    approvals: ApprovalMode,
) -> None:
    """The same in a run started by voice, in yolo too, where no card's names are checked otherwise (item 2652)."""
    browser: _Browser = _Browser(parse_snapshot(TWO_DELETES))
    gate: _Gate = _Gate()
    ctx: ToolContext = _context(browser, approvals, True, False, gate)
    tool = next(tool for tool in build_browser_tools() if tool.spec.name == "browser_act")
    prepared: PreparedCall = await tool.prepare({"steps": [{"action": "press", "key": "Enter"}]}, ctx)
    browser.live = parse_snapshot(
        TWO_DELETES.replace(" [active] [ref=e3]", " [ref=e3]").replace("[ref=e9]", "[active] [ref=e9]")
    )

    await prepared.run(ctx)
    assert ["Delete account" in info.summary for info in gate.asked] == [True]
    assert browser.sent == [()]


async def test_a_key_approved_on_a_control_whose_focus_stayed_is_pressed_there_with_its_name_checked() -> None:
    browser: _Browser = _Browser(parse_snapshot(TWO_DELETES))
    gate: _Gate = _Gate()
    ctx: ToolContext = _context(browser, "supervised", False, True, gate)
    tool = next(tool for tool in build_browser_tools() if tool.spec.name == "browser_act")
    prepared: PreparedCall = await tool.prepare(
        {"steps": [{"action": "press", "key": "Enter"}], "accept_dialogs": True}, ctx
    )
    await prepared.run(ctx)

    assert gate.asked == []
    assert browser.sent == [(Step(action="press", key="Enter"),)]
    assert browser.names == [{"e3": Element(role="button", name="Delete draft")}]
