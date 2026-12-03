"""A line break typed is one Return however it is written (item 2530): ``\\n``, ``\\r\\n`` and a bare ``\\r``. A
messaging application's review flagged a text as sending only for ``\\n``, while a bare ``\\r`` went in as the
character U+000D, which a Cocoa text field takes as Return and submits (a probe of Dot's own key events showed it).
Now the review, the choice between typing and pasting, and the keys typed read a line break by one test. No event is
posted."""

from pathlib import Path

import pytest
import Quartz

from dotagent.desktop import input as hid
from dotagent.desktop.safety import StepContext, assess_step
from dotagent.desktop.types import Step, presses_return
from dotagent.policy.elements import Element

_BREAKS: list[str] = ["see you\n", "see you\r\n", "see you\r", "see\ryou"]


def _messaging() -> StepContext:
    return StepContext(
        role="messaging", app="Messages", element=Element(role="AXTextArea", name="Message"), secure=False, line=None
    )


@pytest.mark.parametrize("text", _BREAKS, ids=repr)
def test_a_line_break_of_any_kind_typed_in_a_messaging_application_sends_the_message(text: str, tmp_path: Path) -> None:
    judged = assess_step(Step(action="type", text=text), _messaging(), tmp_path, (), ())
    assert {"external_send", "message_send"} <= set(judged.flags)
    assert presses_return(text) and hid.presses_keys(text)


def test_a_text_with_no_line_break_sends_nothing(tmp_path: Path) -> None:
    judged = assess_step(Step(action="type", text="see you"), _messaging(), tmp_path, (), ())
    assert "message_send" not in judged.flags
    assert not presses_return("see you")


def _keycodes(text: str) -> list[int]:
    return [
        Quartz.CGEventGetIntegerValueField(timed.event, Quartz.kCGKeyboardEventKeycode)
        for timed in hid.text_events(None, text)
    ]


def test_a_bare_carriage_return_is_typed_as_the_return_key() -> None:
    """The keys of ``a\\rb`` are those of ``a\\nb``: the Return key between the two letters, as the review judged."""
    assert _keycodes("a\rb") == _keycodes("a\nb") == _keycodes("a\r\nb")
    assert 36 in _keycodes("a\rb")
