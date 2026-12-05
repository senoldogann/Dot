"""Enter or Space that names no element (item 2564): in a mode that reviews a step before it runs, the first such key of
a batch is judged as a press of the control the tab's last snapshot shows with the focus (Playwright marks it
``[active]``), as a click on it is, and is pressed there. Where the snapshot shows no such element, Enter
is still judged as a send, and so is Enter held with a modifier, a page's shortcut wherever the focus is. Yolo and free
mode do as before (docs/freedom.md) but for a payment, which they ask too (item 2140): the key is moved only onto a
focused control that pays, and a run started by voice binds it as a reviewed mode does (item 2652)."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from dotagent.agent.judge import ClickFacts, ClickJudgment
from dotagent.browser.snapshot import SnapshotLine, controls_near, focused_ref, line_for_ref, parse_snapshot
from dotagent.browser.types import ActOutcome, PageView, Step
from dotagent.config import load_default_config
from dotagent.core.errors import ApprovalRejected
from dotagent.policy.types import ActionInfo, ApprovalMode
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
ON_PAY: str = ON_DELETE.replace('"Delete account" [active] [ref=e3]', '"Pay now" [active] [ref=e3]')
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
    acted: list[tuple[Step, ...]] = field(default_factory=list)
    # The page's address, and a value the password manager filled into it, which the browser holds back (item 493).
    url: str = URL
    secret: str = ""

    def peek_lines(self, thread_id: str) -> None:
        # No snapshot to read a site action's locators from (item 2638): the batch is not noted for one.
        return None

    def holds_back(self, thread_id: str) -> bool:
        return False

    def peek_line(self, thread_id: str, ref: str) -> str | None:
        return line_for_ref(self.lines, ref)

    def peek_near(self, thread_id: str, ref: str) -> tuple[str, ...]:
        return controls_near(self.lines, ref)

    def peek_at(self, thread_id: str, x: float, y: float) -> tuple[str, ...]:
        return ()

    def peek_focus(self, thread_id: str) -> str | None:
        return focused_ref(self.lines)

    def current_url(self, thread_id: str) -> str:
        return self.url

    def held_back(self, thread_id: str, text: str) -> str:
        return text.replace(self.secret, "[held back]") if self.secret else text

    def mask_held(self, thread_id: str, error: Exception) -> None:
        return None

    async def read_text(self, thread_id: str, ref: str | None, offset: int, limit: int) -> SimpleNamespace:
        # A payment's classification looks for its amount in the page's text: this page names none.
        return SimpleNamespace(text="")

    async def act(
        self, thread_id: str, steps: Sequence[Step], accept_dialogs: bool, secret_check: object, hide: bool
    ) -> ActOutcome:
        self.acted.append(tuple(steps))
        return ActOutcome(steps=(), stopped=None, view=_view())


class _Judge:
    """A typed judge that finds nothing in a label."""

    async def judge_click(self, facts: ClickFacts, run_id: str) -> ClickJudgment:
        return ClickJudgment(reasons=(), note="")


def _context(browser: _Browser, approvals: ApprovalMode, free: bool, spoken: bool) -> ToolContext:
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
        spoken=lambda: spoken,
    )


async def _prepared(
    snapshot: str, steps: list[dict[str, str]], approvals: ApprovalMode, free: bool
) -> tuple[PreparedCall, _Browser, ToolContext]:
    return await _prepared_spoken(snapshot, steps, approvals, free, False)


async def _prepared_spoken(
    snapshot: str, steps: list[dict[str, str]], approvals: ApprovalMode, free: bool, spoken: bool
) -> tuple[PreparedCall, _Browser, ToolContext]:
    browser: _Browser = _Browser(parse_snapshot(snapshot))
    ctx: ToolContext = _context(browser, approvals, free, spoken)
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


FREE_WAYS: list[tuple[ApprovalMode, bool]] = [
    ("yolo", False),
    ("yolo", True),
    ("supervised", True),
    ("auto", True),
    ("ask", True),
]
MODIFIERS: list[str] = ["Meta", "Control", "Shift", "Alt", "ControlOrMeta", "Control+Shift"]


@pytest.mark.parametrize(("approvals", "free"), FREE_WAYS)
@pytest.mark.parametrize("key", ["Enter", "Space"])
async def test_yolo_and_free_mode_judge_and_press_a_key_as_before_where_it_pays_nothing(
    approvals: ApprovalMode, free: bool, key: str
) -> None:
    """With "Delete account" focused, which yolo and free mode do not ask, the key is judged as before (Enter as a
    send, Space as nothing) and goes to the live focus, unmoved: reading the focus for a payment adds no other ask."""
    prepared, browser, ctx = await _prepared(ON_DELETE, [{"action": "press", "key": key}], approvals, free)

    assert (set(prepared.action.flags) >= SENDS) == (key == "Enter")
    assert "destructive" not in prepared.action.flags
    await prepared.run(ctx)
    assert browser.acted == [(Step(action="press", key=key),)]


@pytest.mark.parametrize(("approvals", "free"), FREE_WAYS)
@pytest.mark.parametrize("key", ["Enter", "Space", "NumpadEnter"])
async def test_yolo_and_free_mode_judge_a_key_on_a_focused_pay_button_as_a_payment_and_press_it_there(
    approvals: ApprovalMode, free: bool, key: str
) -> None:
    """A payment is asked in every mode (item 2140): with "Pay now" focused the key is judged as its press, and is
    pressed there, on what was asked."""
    prepared, browser, ctx = await _prepared(ON_PAY, [{"action": "press", "key": key}], approvals, free)

    assert "financial" in prepared.action.flags
    await prepared.run(ctx)
    assert browser.acted == [(Step(action="press", key=key, ref="e3"),)]


class _Gate:
    """The run's gate asked again as a batch starts: it records what it was asked, and says no when ``refuses``."""

    def __init__(self, refuses: bool) -> None:
        self.refuses: bool = refuses
        self.asked: list[ActionInfo] = []

    async def authorize(self, info: ActionInfo) -> str:
        self.asked.append(info)
        if self.refuses:
            raise ApprovalRejected("the owner said no", {"tool": info.tool})
        return ""


@pytest.mark.parametrize(("approvals", "free"), FREE_WAYS)
@pytest.mark.parametrize("refuses", [True, False], ids=["no", "yes"])
async def test_yolo_and_free_mode_ask_the_payment_when_the_focus_moved_onto_pay_after_the_batch_was_judged(
    approvals: ApprovalMode, free: bool, refuses: bool
) -> None:
    """Judged with "Open details" focused (a send these modes waive), the focus is on "Pay now" by the time the batch
    runs: the key bound there is a payment, which is put to the gate as every payment is (item 2140), not refused
    outright; the owner's no presses nothing, their yes presses Pay now."""
    prepared, browser, ctx = await _prepared(ON_DETAILS, [{"action": "press", "key": "Enter"}], approvals, free)
    assert "financial" not in prepared.action.flags
    browser.lines = parse_snapshot(ON_PAY)
    gate: _Gate = _Gate(refuses)
    asked: ToolContext = replace(ctx, gate=gate)

    if refuses:
        with pytest.raises(ApprovalRejected):
            await prepared.run(asked)
        assert browser.acted == []
    else:
        await prepared.run(asked)
        assert browser.acted == [(Step(action="press", key="Enter", ref="e3"),)]
    assert ["financial" in info.flags for info in gate.asked] == [True]


@pytest.mark.parametrize(("approvals", "free"), FREE_WAYS)
async def test_yolo_and_free_mode_press_the_pay_control_that_was_asked_not_one_the_focus_moved_onto(
    approvals: ApprovalMode, free: bool
) -> None:
    """The payment asked was Enter on "Pay now" (e3); by the time the batch runs the focus is on another control that
    pays. The key is pressed on e3, the one the owner was asked about, not on the other, and nothing more is asked."""
    two: str = ON_PAY.replace('"Post update" [ref=e4]', '"Pay $500 now" [ref=e4]')
    prepared, browser, ctx = await _prepared(two, [{"action": "press", "key": "Enter"}], approvals, free)
    assert "financial" in prepared.action.flags
    browser.lines = parse_snapshot(
        two.replace(" [active] [ref=e3]", " [ref=e3]").replace('now" [ref=e4]', 'now" [active] [ref=e4]')
    )
    gate: _Gate = _Gate(True)

    await prepared.run(replace(ctx, gate=gate))
    assert gate.asked == []
    assert browser.acted == [(Step(action="press", key="Enter", ref="e3"),)]


async def test_the_payment_asked_again_is_shown_with_the_values_the_password_manager_filled_held_back() -> None:
    """A page whose address holds a login (a form sent by GET) is asked about masked, as every browser step is."""
    prepared, browser, ctx = await _prepared(ON_DETAILS, [{"action": "press", "key": "Enter"}], "yolo", False)
    browser.lines = parse_snapshot(ON_PAY)
    browser.secret = "hunter2"
    browser.url = f"{URL}?password=hunter2"
    gate: _Gate = _Gate(False)

    await prepared.run(replace(ctx, gate=gate))
    assert [info.target for info in gate.asked] == [f"{URL}?password=[held back]"]
    assert all("hunter2" not in f"{info.summary} {info.target}" for info in gate.asked)


async def test_a_batch_that_still_does_what_it_was_judged_as_is_not_asked_again() -> None:
    prepared, browser, ctx = await _prepared(ON_PAY, [{"action": "press", "key": "Enter"}], "yolo", False)
    gate: _Gate = _Gate(True)

    await prepared.run(replace(ctx, gate=gate))
    assert gate.asked == []
    assert browser.acted == [(Step(action="press", key="Enter", ref="e3"),)]


@pytest.mark.parametrize(("approvals", "free"), FREE_WAYS)
@pytest.mark.parametrize("key", ["Enter", "Space"])
async def test_a_run_started_by_voice_binds_the_key_to_the_focus_in_yolo_and_free_mode(
    approvals: ApprovalMode, free: bool, key: str
) -> None:
    """A task started by voice waits for a tap before it deletes, in every mode (item 2652): the key is judged as the
    press of the focused "Delete account", which the gate's voice guard asks, and pressed there."""
    prepared, browser, ctx = await _prepared_spoken(ON_DELETE, [{"action": "press", "key": key}], approvals, free, True)

    assert "destructive" in prepared.action.flags
    await prepared.run(ctx)
    assert browser.acted == [(Step(action="press", key=key, ref="e3"),)]


@pytest.mark.parametrize("enter", ["Enter", "NumpadEnter"])
@pytest.mark.parametrize("modifier", MODIFIERS)
@pytest.mark.parametrize(("approvals", "free"), [("supervised", False), ("auto", False), ("ask", False), *FREE_WAYS])
async def test_enter_held_with_a_modifier_is_a_send_and_not_a_press_of_the_focused_control(
    approvals: ApprovalMode, free: bool, modifier: str, enter: str
) -> None:
    """Cmd+Enter sends a mail from whatever control of its compose window has the focus ("Attach files", "Open
    details"): a shortcut is not a press of that control, so the key is not bound to it and is judged as a send."""
    key: str = f"{modifier}+{enter}"
    prepared, browser, ctx = await _prepared(ON_DETAILS, [{"action": "press", "key": key}], approvals, free)

    assert SENDS.issubset(prepared.action.flags)
    await prepared.run(ctx)
    assert browser.acted == [(Step(action="press", key=key),)]


@pytest.mark.parametrize("modifier", MODIFIERS)
async def test_enter_held_with_a_modifier_on_a_named_control_is_a_send(modifier: str) -> None:
    """The same shortcut given a ref, or after a click put the focus there, is judged as a send too, not by the
    harmless label of the control it lands on."""
    key: str = f"{modifier}+Enter"
    named, _, _ = await _prepared(ON_DETAILS, [{"action": "press", "key": key, "ref": "e2"}], "supervised", False)
    after: PreparedCall = (
        await _prepared(
            ON_DETAILS, [{"action": "click", "ref": "e2"}, {"action": "press", "key": key}], "supervised", False
        )
    )[0]

    assert SENDS.issubset(named.action.flags)
    assert SENDS.issubset(after.action.flags)


@pytest.mark.parametrize("key", ["Shift+Space", "Control+Space"])
async def test_space_held_with_a_modifier_is_still_judged_as_a_press_of_the_focused_control(key: str) -> None:
    """Space held with a modifier still presses the focused button and carries no send to lose: bound and judged by the
    control, as plain Space is."""
    prepared, browser, ctx = await _prepared(ON_DELETE, [{"action": "press", "key": key}], "supervised", False)

    assert "destructive" in prepared.action.flags
    await prepared.run(ctx)
    assert browser.acted == [(Step(action="press", key=key, ref="e3"),)]
