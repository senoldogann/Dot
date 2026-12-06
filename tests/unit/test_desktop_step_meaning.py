"""Desktop steps written as the model meant them, where that is plain (item 2694): in the owner's runs, desktop_act
batches failed whole on a click_at (the browser's name for a click at a point), on a paste given the ref of its field
(which the paste goes into), and on a key step whose key came as text, each costing a model round trip."""

import pytest
from pydantic import ValidationError

from dotagent.desktop.types import Step


def test_a_click_at_a_point_is_a_click() -> None:
    step: Step = Step.model_validate({"action": "click_at", "x": 214, "y": 99})
    assert (step.action, step.x, step.y, step.ref) == ("click", 214, 99, None)
    # One that names an element too is not plain, and fails as before.
    with pytest.raises(ValidationError):
        Step.model_validate({"action": "click_at", "ref": "a3", "x": 1, "y": 2})


def test_a_paste_takes_the_ref_of_its_field() -> None:
    # Only the types are loaded: the tool's module needs macOS frameworks, which the Linux checks do not have.
    step: Step = Step.model_validate({"action": "paste", "ref": "a77", "text": "x"})
    assert (step.action, step.ref, step.text) == ("paste", "a77", "x")
    with pytest.raises(ValidationError, match="paste does not use"):
        Step.model_validate({"action": "paste", "x": 1, "y": 2, "text": "x"})


def test_a_key_step_with_its_key_as_text_presses_that_key() -> None:
    step: Step = Step.model_validate({"action": "key", "text": "escape"})
    assert (step.action, step.key, step.text) == ("key", "escape", None)
    with pytest.raises(ValidationError, match="key needs a key"):
        Step.model_validate({"action": "key"})
