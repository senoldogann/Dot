"""Enter or Space that names no element (item 2564, and the independent re-check of it).

Two places judge such a key. The classification, for the card: in a mode that reviews a step before it runs (and in a
run started by voice, item 2652), the first such key of a batch is judged as a press of the control the tab's last
snapshot shows with the focus (Playwright marks it ``[active]``), as a click on it is; where the snapshot shows no such
control, Enter is judged as a send, and so is Enter in any combination with another key, a page's shortcut wherever the
focus is. And the press itself: every key that presses what has the focus (Enter, NumpadEnter or Space, alone or in a
combination, whatever came before it in the batch) is judged again right before it goes down, by the element that has
the focus then, and put to the gate when it does what its step was not approved for; the owner's no leaves it
unpressed. Yolo and free mode ask there only what they ask anywhere: a payment (item 2140) and, in a run started by
voice, a message, a post, a release or a deletion (docs/freedom.md)."""

import asyncio
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from dotagent.agent.judge import ClickFacts, ClickJudgment
from dotagent.browser.safety import focus_seen, key_tokens, presses_at_focus
from dotagent.browser.snapshot import SnapshotLine, controls_near, line_for_ref, parse_snapshot
from dotagent.browser.types import ActOutcome, FocusSeen, JudgedRun, PageView, Step
from dotagent.config import load_default_config
from dotagent.core.errors import ApprovalRejected
from dotagent.policy.elements import Element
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
FREE_WAYS: list[tuple[ApprovalMode, bool]] = [
    ("yolo", False),
    ("yolo", True),
    ("supervised", True),
    ("auto", True),
    ("ask", True),
]
REVIEWED_WAYS: list[tuple[ApprovalMode, bool]] = [("supervised", False), ("auto", False), ("ask", False)]
MODIFIERS: list[str] = ["Meta", "Control", "Shift", "Alt", "ControlOrMeta", "Control+Shift"]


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


async def _no_text() -> str:
    """The page's text, which names no amount."""
    return ""


@dataclass
class _Browser:
    """The browser as a batch is judged and run on it: its last snapshot, what has the focus as each key goes down
    (``live``: the snapshot's own focus unless a test moved it), and the steps that went out. A key that presses what
    has the focus goes through the batch's press check first, as :meth:`BrowserSession.act_judged` runs it: a refusal
    leaves it, and the steps after it, unsent."""

    lines: tuple[SnapshotLine, ...]
    live: tuple[SnapshotLine, ...] | None = None
    # What has the focus as a key goes down where a snapshot could not show it (a shadow root, an unread element).
    seen: FocusSeen | None = None
    acted: list[tuple[Step, ...]] = field(default_factory=list)
    runs: list[JudgedRun] = field(default_factory=list)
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
        seen: str | None = None
        for line in self.lines:
            if line.ref is not None and "active" in line.attrs:
                seen = line.ref
        return seen

    def current_url(self, thread_id: str) -> str:
        return self.url

    def held_back(self, thread_id: str, text: str) -> str:
        return text.replace(self.secret, "[held back]") if self.secret else text

    def mask_held(self, thread_id: str, error: Exception) -> None:
        return None

    async def read_text(self, thread_id: str, ref: str | None, offset: int, limit: int) -> SimpleNamespace:
        # A payment's classification looks for its amount in the page's text: this page names none.
        return SimpleNamespace(text="")

    async def act_judged(
        self,
        thread_id: str,
        steps: Sequence[Step],
        judged: JudgedRun,
        secret_check: object,
        hide: bool,
        approved: Mapping[str, Element],
    ) -> ActOutcome:
        self.runs.append(judged)
        sent: list[Step] = []
        for index, step in enumerate(steps, start=1):
            if presses_at_focus(step):
                try:
                    await judged.press_check(index, step, self.seen or focus_seen(self.live or self.lines), _no_text)
                except ApprovalRejected:
                    break
            sent.append(step)
        self.acted.append(tuple(sent))
        return ActOutcome(steps=(), stopped=None, view=_view())


class _Judge:
    """A typed judge that finds nothing in a label."""

    async def judge_click(self, facts: ClickFacts, run_id: str) -> ClickJudgment:
        return ClickJudgment(reasons=(), note="")


class _Gate:
    """The run's gate asked about a key as it goes down: it records what it was asked, and says no unless ``agrees``."""

    def __init__(self, agrees: bool) -> None:
        self.agrees: bool = agrees
        self.asked: list[ActionInfo] = []

    async def authorize(self, info: ActionInfo) -> str:
        self.asked.append(info)
        if not self.agrees:
            raise ApprovalRejected("the owner said no", {"tool": info.tool})
        return ""


def _context(browser: _Browser, approvals: ApprovalMode, free: bool, spoken: bool, gate: _Gate) -> ToolContext:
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
        gate=cast(Any, gate),
        cancel=asyncio.Event(),
        output_chars=20_000,
        facts=cast(Any, lambda: None),
        spoken=lambda: spoken,
    )


@dataclass
class _Call:
    prepared: PreparedCall
    browser: _Browser
    ctx: ToolContext
    gate: _Gate


async def _call(
    snapshot: str, steps: list[dict[str, str]], approvals: ApprovalMode, free: bool, spoken: bool = False
) -> _Call:
    """``steps`` judged on ``snapshot`` in that mode, with a gate that says no to any key it is asked about again."""
    browser: _Browser = _Browser(parse_snapshot(snapshot))
    gate: _Gate = _Gate(False)
    ctx: ToolContext = _context(browser, approvals, free, spoken, gate)
    tool = next(tool for tool in build_browser_tools() if tool.spec.name == "browser_act")
    return _Call(await tool.prepare({"steps": steps}, ctx), browser, ctx, gate)


def _press(key: str) -> Step:
    return Step(action="press", key=key)


# ----------------------------------------------------------------------------- the classification (the card)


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
    call: _Call = await _call(snapshot, [{"action": "press", "key": key}], "supervised", False)

    assert flag in call.prepared.action.flags
    assert not SENDS & set(call.prepared.action.flags)
    assert name in call.prepared.action.summary
    await call.prepared.run(call.ctx)
    # The focus is where it was judged: the key goes down there with nothing asked again.
    assert call.browser.acted == [(_press(key),)]
    assert call.gate.asked == []


async def test_enter_on_a_harmless_control_is_not_judged_as_a_send() -> None:
    call: _Call = await _call(ON_DETAILS, [{"action": "press", "key": "Enter"}], "auto", False)

    assert call.prepared.action.flags == ()
    assert "Open details" in call.prepared.action.summary


async def test_enter_in_a_focused_field_is_still_judged_as_a_send() -> None:
    """A field's name and the buttons near it may say nothing of what Enter sends from it (a chat's box with no Send
    beside it): the key asks as a send, and goes down with nothing asked again."""
    call: _Call = await _call(ON_MESSAGE, [{"action": "press", "key": "Enter"}], "ask", False)

    assert SENDS.issubset(call.prepared.action.flags)
    await call.prepared.run(call.ctx)
    assert call.browser.acted == [(_press("Enter"),)]
    assert call.gate.asked == []


@pytest.mark.parametrize("key", ["Enter", "Space"])
async def test_a_key_where_the_snapshot_shows_no_control_with_the_focus_is_judged_as_before(key: str) -> None:
    call: _Call = await _call(ON_NOTHING, [{"action": "press", "key": key}], "supervised", False)

    # Enter sends what is not known (item 682); Space presses nothing Dot can name.
    assert (set(call.prepared.action.flags) >= SENDS) == (key == "Enter")
    assert "destructive" not in call.prepared.action.flags
    await call.prepared.run(call.ctx)
    assert call.browser.acted == [(_press(key),)]


@pytest.mark.parametrize("enter", ["Enter", "NumpadEnter"])
@pytest.mark.parametrize("modifier", MODIFIERS)
@pytest.mark.parametrize(("approvals", "free"), [*REVIEWED_WAYS, *FREE_WAYS])
async def test_enter_held_with_a_modifier_is_a_send_and_not_a_press_of_the_focused_control(
    approvals: ApprovalMode, free: bool, modifier: str, enter: str
) -> None:
    """Cmd+Enter sends a mail from whatever control of its compose window has the focus ("Attach files", "Open
    details"): a shortcut is not a press of that control, so the key is judged as a send, and goes down as approved."""
    key: str = f"{modifier}+{enter}"
    call: _Call = await _call(ON_DETAILS, [{"action": "press", "key": key}], approvals, free)

    assert SENDS.issubset(call.prepared.action.flags)
    assert "Open details" not in call.prepared.action.summary
    await call.prepared.run(call.ctx)
    assert call.browser.acted == [(_press(key),)]
    assert call.gate.asked == []


@pytest.mark.parametrize("key", ["Enter+Shift", "Enter+Meta", "Shift+Enter+Alt", "NumpadEnter+Control"])
async def test_enter_in_a_combination_is_a_send_in_any_order(key: str) -> None:
    """Playwright holds every key of a combination but the last: "Enter+Shift" puts Enter down first, so it is an
    Enter with a modifier however the keys are ordered."""
    call: _Call = await _call(ON_DETAILS, [{"action": "press", "key": key}], "supervised", False)

    assert SENDS.issubset(call.prepared.action.flags)


def test_a_key_combination_is_read_key_by_key() -> None:
    assert key_tokens("Enter+Shift") == ("enter", "shift")
    assert key_tokens("Control++") == ("control", "+")
    assert key_tokens(" ") == (" ",)
    assert key_tokens("+") == ("+",)


@pytest.mark.parametrize("modifier", MODIFIERS)
async def test_enter_held_with_a_modifier_on_a_named_control_is_a_send(modifier: str) -> None:
    """The same shortcut given a ref, or after a click put the focus there, is judged as a send too, not by the
    harmless label of the control it lands on."""
    key: str = f"{modifier}+Enter"
    named: _Call = await _call(ON_DETAILS, [{"action": "press", "key": key, "ref": "e2"}], "supervised", False)
    after: _Call = await _call(
        ON_DETAILS, [{"action": "click", "ref": "e2"}, {"action": "press", "key": key}], "supervised", False
    )

    assert SENDS.issubset(named.prepared.action.flags)
    assert SENDS.issubset(after.prepared.action.flags)


@pytest.mark.parametrize("key", ["Shift+Space", "Control+Space"])
async def test_space_held_with_a_modifier_is_still_judged_as_a_press_of_the_focused_control(key: str) -> None:
    """Space held with a modifier still presses the focused button and carries no send to lose: judged by the
    control, as plain Space is."""
    call: _Call = await _call(ON_DELETE, [{"action": "press", "key": key}], "supervised", False)

    assert "destructive" in call.prepared.action.flags
    await call.prepared.run(call.ctx)
    assert call.browser.acted == [(_press(key),)]
    assert call.gate.asked == []


# ----------------------------------------------------------------------------- the press, judged as it goes down


@pytest.mark.parametrize(
    ("snapshot", "steps", "approvals", "free", "spoken", "flag"),
    [
        # A harmless step first: the classification binds only a first key, the press check every one.
        (
            ON_DELETE,
            [{"action": "hover", "ref": "e2"}, {"action": "press", "key": "Space"}],
            "yolo",
            False,
            True,
            "destructive",
        ),
        (
            ON_PAY,
            [{"action": "scroll_into_view", "ref": "e4"}, {"action": "press", "key": "Space"}],
            "yolo",
            False,
            False,
            "financial",
        ),
        (
            ON_PAY,
            [{"action": "press", "key": "Shift"}, {"action": "press", "key": "Space"}],
            "supervised",
            True,
            False,
            "financial",
        ),
        (
            ON_PAY,
            [{"action": "hover", "ref": "e2"}, {"action": "press", "key": "Enter"}],
            "yolo",
            False,
            False,
            "financial",
        ),
        (
            ON_DELETE,
            [{"action": "hover", "ref": "e2"}, {"action": "press", "key": "Space"}],
            "supervised",
            False,
            False,
            "destructive",
        ),
    ],
    ids=["voice-yolo-hover-delete", "yolo-scroll-pay", "free-shift-pay", "yolo-hover-enter-pay", "supervised-hover"],
)
async def test_a_key_after_a_harmless_step_is_judged_by_the_focus_as_it_goes_down(
    snapshot: str, steps: list[dict[str, str]], approvals: ApprovalMode, free: bool, spoken: bool, flag: str
) -> None:
    """The batch was judged as a harmless step and a key that names no element (nothing, or a send yolo waives); the
    focus is on a control whose press the mode asks about. The key is put to the gate as that press before it goes
    down, and the owner's no leaves it unpressed."""
    call: _Call = await _call(snapshot, steps, approvals, free, spoken)
    assert flag not in call.prepared.action.flags

    await call.prepared.run(call.ctx)
    assert [flag in info.flags for info in call.gate.asked] == [True]
    assert call.browser.acted == [(Step.model_validate(steps[0]),)]


@pytest.mark.parametrize(("approvals", "free"), [*REVIEWED_WAYS, ("supervised", True)])
async def test_a_key_after_a_tab_is_judged_by_where_the_tab_put_the_focus(approvals: ApprovalMode, free: bool) -> None:
    """A Tab moves the focus where Dot cannot tell before the batch runs (the Space after it is judged as nothing):
    as the Space goes down the focus is on "Pay now", so it is asked as a payment."""
    call: _Call = await _call(
        ON_DETAILS, [{"action": "press", "key": "Tab"}, {"action": "press", "key": "Space"}], approvals, free
    )
    assert "financial" not in call.prepared.action.flags
    call.browser.live = parse_snapshot(ON_PAY)

    await call.prepared.run(call.ctx)
    assert [("financial" in info.flags, "Pay now" in info.summary) for info in call.gate.asked] == [(True, True)]
    assert call.browser.acted == [(_press("Tab"),)]


@pytest.mark.parametrize(("approvals", "free"), FREE_WAYS)
@pytest.mark.parametrize("agrees", [True, False], ids=["yes", "no"])
async def test_the_payment_is_asked_when_the_focus_moved_onto_pay_after_the_batch_was_judged(
    approvals: ApprovalMode, free: bool, agrees: bool
) -> None:
    """Judged with "Open details" focused (a send yolo and free mode waive), the focus is on "Pay now" by the time the
    key goes down: it is a payment, put to the gate as every payment is (item 2140); the owner's no presses nothing,
    their yes presses it."""
    call: _Call = await _call(ON_DETAILS, [{"action": "press", "key": "Enter"}], approvals, free)
    assert "financial" not in call.prepared.action.flags
    call.browser.live = parse_snapshot(ON_PAY)
    call.gate.agrees = agrees

    await call.prepared.run(call.ctx)
    assert ["financial" in info.flags for info in call.gate.asked] == [True]
    assert call.browser.acted == [(_press("Enter"),) if agrees else ()]


@pytest.mark.parametrize(("approvals", "free"), FREE_WAYS)
async def test_a_payment_asked_on_one_pay_control_is_asked_again_where_the_focus_moved_onto_another(
    approvals: ApprovalMode, free: bool
) -> None:
    """The payment asked was Enter on "Pay now" (e3); by the time the key goes down the focus is on "Pay $500 now", a
    payment too, so the flags match: the press is asked again, naming the control it would press."""
    two: str = ON_PAY.replace('"Post update" [ref=e4]', '"Pay $500 now" [ref=e4]')
    call: _Call = await _call(two, [{"action": "press", "key": "Enter"}], approvals, free)
    assert "financial" in call.prepared.action.flags
    call.browser.live = parse_snapshot(
        two.replace(" [active] [ref=e3]", " [ref=e3]").replace('now" [ref=e4]', 'now" [active] [ref=e4]')
    )

    await call.prepared.run(call.ctx)
    assert ["Pay $500 now" in info.summary for info in call.gate.asked] == [True]
    assert call.browser.acted == [()]


@pytest.mark.parametrize(("approvals", "free"), FREE_WAYS)
@pytest.mark.parametrize("key", ["Enter", "Space"])
async def test_yolo_and_free_mode_ask_nothing_more_for_a_press_they_do_not_ask_about(
    approvals: ApprovalMode, free: bool, key: str
) -> None:
    """With "Delete account" focused, which yolo and free mode do not ask, the key is judged as before (Enter as a
    send, Space as nothing) and goes down with nothing asked: the press check adds no other ask."""
    call: _Call = await _call(ON_DELETE, [{"action": "press", "key": key}], approvals, free)

    assert (set(call.prepared.action.flags) >= SENDS) == (key == "Enter")
    assert "destructive" not in call.prepared.action.flags
    await call.prepared.run(call.ctx)
    assert call.gate.asked == []
    assert call.browser.acted == [(_press(key),)]


@pytest.mark.parametrize(("approvals", "free"), FREE_WAYS)
@pytest.mark.parametrize("key", ["Enter", "Space", "NumpadEnter"])
async def test_yolo_and_free_mode_judge_a_key_on_a_focused_pay_button_as_a_payment(
    approvals: ApprovalMode, free: bool, key: str
) -> None:
    """A payment is asked in every mode (item 2140): with "Pay now" focused the key is judged as its press, and goes
    down on that yes with nothing asked again."""
    call: _Call = await _call(ON_PAY, [{"action": "press", "key": key}], approvals, free)

    assert "financial" in call.prepared.action.flags
    await call.prepared.run(call.ctx)
    assert call.gate.asked == []
    assert call.browser.acted == [(_press(key),)]


@pytest.mark.parametrize(("approvals", "free"), FREE_WAYS)
@pytest.mark.parametrize("key", ["Enter", "Space"])
async def test_a_run_started_by_voice_judges_the_key_by_the_focus_in_yolo_and_free_mode(
    approvals: ApprovalMode, free: bool, key: str
) -> None:
    """A task started by voice waits for a tap before it deletes, in every mode (item 2652): the key is judged as the
    press of the focused "Delete account", which the gate's voice guard asks."""
    call: _Call = await _call(ON_DELETE, [{"action": "press", "key": key}], approvals, free, True)

    assert "destructive" in call.prepared.action.flags
    await call.prepared.run(call.ctx)
    assert call.gate.asked == []
    assert call.browser.acted == [(_press(key),)]


async def test_the_press_asked_again_is_shown_with_the_values_the_password_manager_filled_held_back() -> None:
    """A page whose address holds a login (a form sent by GET) is asked about masked, as every browser step is."""
    call: _Call = await _call(ON_DETAILS, [{"action": "press", "key": "Enter"}], "yolo", False)
    call.browser.live = parse_snapshot(ON_PAY)
    call.browser.secret = "hunter2"
    call.browser.url = f"{URL}?password=hunter2"

    await call.prepared.run(call.ctx)
    assert [info.target for info in call.gate.asked] == [f"{URL}?password=[held back]"]
    assert all("hunter2" not in f"{info.summary} {info.target}" for info in call.gate.asked)


async def test_a_field_with_the_focus_is_judged_by_the_buttons_enter_may_press_there() -> None:
    """Enter in a focused field after a hover presses its form's "Pay now" (item 682): asked as a payment in yolo."""
    form: str = """- generic [ref=e1]:
  - button "Open details" [ref=e2]
  - form [ref=e5]:
    - textbox "Card number" [active] [ref=e6]
    - button "Pay now" [ref=e7]"""
    call: _Call = await _call(
        form, [{"action": "hover", "ref": "e2"}, {"action": "press", "key": "Enter"}], "yolo", False
    )
    assert "financial" not in call.prepared.action.flags

    await call.prepared.run(call.ctx)
    assert ["financial" in info.flags for info in call.gate.asked] == [True]


@pytest.mark.parametrize(
    ("approvals", "free", "spoken"),
    [("supervised", False, False), ("ask", False, False), ("yolo", False, True), ("yolo", True, True)],
)
@pytest.mark.parametrize("key", ["Enter", "Shift+Enter"])
async def test_enter_in_a_field_the_batch_filled_is_judged_as_the_card_judged_it(
    approvals: ApprovalMode, free: bool, spoken: bool, key: str
) -> None:
    """[fill the search box, press Enter]: the card judged the Enter by the field the fill put the focus on and its
    buttons (item 682), nothing outward; as the key goes down the focus is on that field, so it is judged the same and
    nothing is asked again, in a voice-started run too (no new tap)."""
    search: str = """- generic [ref=e1]:
  - searchbox "Search" [active] [ref=e4]
  - button "Search" [ref=e5]"""
    call: _Call = await _call(
        search,
        [{"action": "fill", "ref": "e4", "text": "shoes"}, {"action": "press", "key": key}],
        approvals,
        free,
        spoken,
    )
    assert not SENDS & set(call.prepared.action.flags)

    await call.prepared.run(call.ctx)
    assert call.gate.asked == []
    assert len(call.browser.acted[0]) == 2


async def test_enter_in_a_field_the_batch_did_not_fill_is_still_asked_as_a_send() -> None:
    """The batch filled the search box, but as the key goes down the focus is in a message box: not what was judged,
    so Enter there is a send, asked."""
    two: str = """- generic [ref=e1]:
  - searchbox "Search" [active] [ref=e4]
  - textbox "Message" [ref=e6]"""
    call: _Call = await _call(
        two, [{"action": "fill", "ref": "e4", "text": "hi"}, {"action": "press", "key": "Enter"}], "supervised", False
    )
    call.browser.live = parse_snapshot(
        two.replace(" [active] [ref=e4]", " [ref=e4]").replace('"Message" [ref=e6]', '"Message" [active] [ref=e6]')
    )

    await call.prepared.run(call.ctx)
    assert [set(info.flags) >= SENDS for info in call.gate.asked] == [True]


@pytest.mark.parametrize("key", ["Space", "Enter"])
@pytest.mark.parametrize(("approvals", "free"), FREE_WAYS)
async def test_a_focused_element_of_no_control_role_is_judged_by_its_name_as_a_click_is(
    approvals: ApprovalMode, free: bool, key: str
) -> None:
    """A ``div`` with a tab stop that shows "Pay now" (role generic) is pressed by Space or Enter: as the key goes down
    it is judged by its name, as a click on it is, and asked as the payment it is (the independent re-check)."""
    page: str = """- generic [ref=e1]:
  - button "Open details" [ref=e2]
  - generic [active] [ref=e9] [cursor=pointer]: Pay now"""
    call: _Call = await _call(
        page, [{"action": "hover", "ref": "e2"}, {"action": "press", "key": key}], approvals, free
    )
    assert "financial" not in call.prepared.action.flags

    await call.prepared.run(call.ctx)
    assert ["financial" in info.flags for info in call.gate.asked] == [True]
    assert call.browser.acted == [(Step(action="hover", ref="e2"),)]


@pytest.mark.parametrize(
    ("approvals", "free", "spoken"), [*[(*way, False) for way in FREE_WAYS], ("supervised", False, False)]
)
async def test_a_focused_element_whose_role_and_name_cannot_be_read_is_asked_as_a_press_that_may_pay(
    approvals: ApprovalMode, free: bool, spoken: bool
) -> None:
    """Something has the focus (a shadow root Chrome would not describe) whose role and name cannot be read: a payment
    cannot be ruled out, so the key is asked as one in every mode, and the card says why (fail closed)."""
    call: _Call = await _call(
        ON_DETAILS, [{"action": "press", "key": "Tab"}, {"action": "press", "key": "Space"}], approvals, free, spoken
    )
    call.browser.seen = FocusSeen(element=None, near=(), unread=True)

    await call.prepared.run(call.ctx)
    assert [("financial" in info.flags, "could not be read" in info.summary) for info in call.gate.asked] == [
        (True, True)
    ]
    assert call.browser.acted == [(_press("Tab"),)]


async def test_enter_in_a_box_one_types_into_beside_a_send_is_asked_as_a_send() -> None:
    """A contenteditable composer shows in a snapshot as ``generic "Message"``, so the card judges Enter after a click
    on it by that name; as the key goes down it is read as a box one types into, beside "Send" (item 682), and asked as
    a send."""
    page: str = """- generic [ref=e1]:
  - generic "Message" [active] [ref=e2]: hi
  - button "Send" [ref=e3]"""
    call: _Call = await _call(
        page, [{"action": "click", "ref": "e2"}, {"action": "press", "key": "Enter"}], "supervised", False
    )
    assert not SENDS & set(call.prepared.action.flags)
    call.browser.seen = FocusSeen(
        element=Element(role="textbox", name="Message"), near=(Element(role="button", name="Send"),), unread=False
    )

    await call.prepared.run(call.ctx)
    assert [set(info.flags) >= SENDS for info in call.gate.asked] == [True]
