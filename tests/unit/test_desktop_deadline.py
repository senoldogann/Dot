"""A desktop step never holds a run for minutes unseen (item 2220): the look after a batch has a deadline of
its own. Fakes stand in for accessibility and the events, so nothing
reaches the screen."""

import time
from pathlib import Path

import pytest

from dotagent.config import DesktopConfig, load_default_config
from dotagent.core.outcomes import StepReport
from dotagent.desktop import actions, ax, session
from dotagent.desktop.actions import Effect, Inspection, StepEnv
from dotagent.desktop.safety import StepContext
from dotagent.desktop.session import DesktopSession, StepReview, closing_timeout_note, no_browser_chrome
from dotagent.desktop.types import ActOutcome, AppInfo, DisplayInfo, Rect, Step

_CHROME: AppInfo = AppInfo(
    pid=900, name="Google Chrome", bundle_id="com.google.Chrome", bundle_path="", kind="regular", frontmost=True
)
# The deadline the tests give the look after a batch, and how long a fake that hangs holds the worker thread.
_DEADLINE_S: float = 0.3
_HANG_S: float = 2.0


def _env(tmp_path: Path) -> StepEnv:
    return StepEnv(
        app=_CHROME,
        app_element="app-element",
        elements={},
        running=(_CHROME,),
        displays=(DisplayInfo(display_id=1, bounds=Rect(0, 0, 2000, 1200), main=True),),
        scale=1.0,
        source=object(),
        config=load_default_config().desktop,
        failsafe_file=tmp_path / "STOP",
        expected_front=_CHROME.pid,
        expected_pointer=None,
        preferred=frozenset(),
        secure_field=lambda inspection, what: None,
        owner_here=False,
    )


def _session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> DesktopSession:
    """A session on fakes whose steps go at once (nobody at the Mac); the look after the batch is the test's."""
    monkeypatch.setattr(session.apps, "ensure_window_server", lambda: None)
    monkeypatch.setattr(DesktopSession, "_prepare_acting", lambda self: None)
    monkeypatch.setattr(session, "_needs_front", lambda steps, nodes: False)
    monkeypatch.setattr(session, "CLOSING_DEADLINE_S", _DEADLINE_S)

    def open_env(self: DesktopSession, state: object, name: object, steps: object, secure_field: object) -> StepEnv:
        return _env(tmp_path)

    monkeypatch.setattr(DesktopSession, "_open_env", open_env)
    monkeypatch.setattr(
        actions,
        "inspect_step",
        lambda env, step, lines: Inspection(
            target="the account row",
            context=StepContext(role="other", app="Google Chrome", element=None, secure=False, line=None),
        ),
    )
    monkeypatch.setattr(actions, "execute_step", lambda env, step, reviewed: Effect("done", None, False, None))
    config: DesktopConfig = load_default_config().desktop.model_copy(
        update={"show_pointer": False, "give_front_back": False}
    )
    return DesktopSession(config, tmp_path / "STOP", no_browser_chrome, None, None)


async def _allow(review: StepReview) -> None:
    return None


async def _click(held: DesktopSession) -> tuple[ActOutcome, float]:
    began: float = time.monotonic()
    outcome: ActOutcome = await held.act(
        "thread", None, [Step(action="click", x=773.0, y=409.0)], _allow, lambda inspection, what: None, 1000
    )
    return outcome, time.monotonic() - began


def _assert_sent_and_unread(outcome: ActOutcome, took: float) -> None:
    # Well before the hung look would have let go: the result came from the deadline, not from the look ending.
    assert took < _HANG_S - 0.8, f"the batch took {took:.1f} s, its look's deadline being {_DEADLINE_S} s"
    reports: tuple[StepReport, ...] = outcome.steps
    assert [(report.outcome, report.dispatched) for report in reports] == [("done", "sent")]
    assert outcome.view is None
    assert outcome.view_note == closing_timeout_note(_DEADLINE_S)
    assert "desktop_snapshot" in (outcome.view_note or "")


async def test_a_window_that_never_settles_does_not_hold_the_batch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    held: DesktopSession = _session(tmp_path, monkeypatch)
    monkeypatch.setattr(ax, "wait_until_quiet", lambda pid, quiet_s, max_s: time.sleep(_HANG_S))
    try:
        outcome, took = await _click(held)
        _assert_sent_and_unread(outcome, took)
    finally:
        await held.close()


async def test_a_read_of_the_window_that_blocks_does_not_hold_the_batch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    held: DesktopSession = _session(tmp_path, monkeypatch)
    monkeypatch.setattr(ax, "wait_until_quiet", lambda pid, quiet_s, max_s: None)

    async def blocked_look(self: DesktopSession, state: object, app: object, request: object) -> object:
        # The accessibility walk of a window that does not answer, on the desktop's one worker thread.
        return await self._call(lambda: time.sleep(_HANG_S))

    monkeypatch.setattr(DesktopSession, "_look", blocked_look)
    try:
        outcome, took = await _click(held)
        _assert_sent_and_unread(outcome, took)
    finally:
        await held.close()
