"""What each preset asks about, and what it lets through, as the decision engine answers it on Linux (item 2193). The
shell guard's own tests run on macOS alone, where the kernel names a path (``tests/unit/conftest.py``); the flags a
classifier hands the engine are asserted here, so a change to a preset's list is seen on the pull request.
"""

import pytest

from dotagent.policy.engine import decide
from dotagent.policy.types import ActionInfo, Flag, Preset, Risk, Verdict

_INSTALL: tuple[Flag, ...] = ("install",)
_DESTRUCTIVE: tuple[Flag, ...] = ("destructive",)
_OWNERS: tuple[tuple[Flag, ...], ...] = (
    ("privilege",),
    ("system_settings",),
    ("install",),
    ("protected_read",),
)


def _info(flags: tuple[Flag, ...] = (), risk: Risk = "high") -> ActionInfo:
    return ActionInfo(tool="shell", kind="shell", risk=risk, summary="a step", target="a step", flags=flags)


@pytest.mark.parametrize("preset", ["aggressive", "balanced", "cautious"])
def test_no_preset_lets_an_install_go_unasked(preset: Preset) -> None:
    """Software an install puts on the Mac stays there and runs with your rights after the run ended (item 2193)."""
    decision = decide(_info(_INSTALL, risk="medium"), "task", False, preset, [], None)
    assert (decision.verdict, decision.source) == ("ask", "preset"), decision


def test_an_ordinary_step_carries_the_aggressive_preset_through() -> None:
    """What the preset is for: work that is no one's call but the run's goes ahead."""
    decision = decide(_info(risk="low"), "task", False, "aggressive", [], None)
    assert (decision.verdict, decision.source) == ("allow", "preset"), decision


@pytest.mark.parametrize(
    ("preset", "verdict"),
    [("aggressive", "allow"), ("balanced", "ask"), ("cautious", "ask")],
)
def test_a_destructive_step_is_the_balanced_presets_to_ask(preset: Preset, verdict: Verdict) -> None:
    """A process ended carries ``destructive`` (item 2193); the aggressive preset asks of one outside the workspace."""
    assert decide(_info(_DESTRUCTIVE, risk="medium"), "task", False, preset, [], None).verdict == verdict


@pytest.mark.parametrize("preset", ["balanced", "cautious"])
def test_what_only_the_owner_decides_asks_in_every_preset_that_asks(preset: Preset) -> None:
    for flags in _OWNERS:
        decision = decide(_info(flags), "task", False, preset, [], None)
        assert (decision.verdict, decision.source) == ("ask", "preset"), (flags, decision)
