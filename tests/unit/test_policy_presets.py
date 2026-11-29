"""What each preset asks about, and what it lets through, as the decision engine answers it on Linux (item 2193). The
shell guard's own tests run on macOS alone, where the kernel names a path (``tests/unit/conftest.py``); the flags a
classifier hands the engine are asserted here, so a change to a preset's list is seen on the pull request.
"""

import pytest

from dotagent.policy.engine import decide
from dotagent.policy.types import ActionInfo, Flag, Preset, Risk, Verdict

# The flags of what is the owner's to decide, none of them work of the run's own. A post or a message in their name
# asks through the guard rather than the preset (``policy.engine.guard``), so it is no case of this list.
_OWNERS: tuple[tuple[Flag, ...], ...] = (
    ("privilege",),
    ("system_settings",),
    ("external_send",),
    ("protected_read",),
)


def _info(flags: tuple[Flag, ...] = (), risk: Risk = "high") -> ActionInfo:
    return ActionInfo(tool="shell", kind="shell", risk=risk, summary="a step", target="a step", flags=flags)


@pytest.mark.parametrize("preset", ["aggressive", "balanced", "cautious"])
def test_no_preset_lets_an_install_go_unasked(preset: Preset) -> None:
    """Software an install puts on the Mac stays there and runs with your rights after the run ended (item 2193)."""
    decision = decide(_info(("install",), risk="medium"), "task", False, preset, [], None)
    assert (decision.verdict, decision.source) == ("ask", "preset"), decision


@pytest.mark.parametrize("flags", _OWNERS)
def test_the_aggressive_preset_asks_for_what_is_the_owners_to_decide(flags: tuple[Flag, ...]) -> None:
    """The flags it stops for though it acts without asking otherwise (``_AGGRESSIVE_ASK_FLAGS``)."""
    decision = decide(_info(flags), "task", False, "aggressive", [], None)
    assert (decision.verdict, decision.source) == ("ask", "preset"), (flags, decision)


def test_the_aggressive_preset_asks_for_a_destructive_step_outside_the_workspace() -> None:
    """What ``killall`` and ``pkill`` carry (item 2193), as a removal in the home folder does: every preset asks."""
    decision = decide(_info(("destructive", "outside_workspace")), "task", False, "aggressive", [], None)
    assert (decision.verdict, decision.source) == ("ask", "preset"), decision


@pytest.mark.parametrize(
    ("preset", "verdict"),
    [("aggressive", "allow"), ("balanced", "ask"), ("cautious", "ask")],
)
def test_a_destructive_step_is_the_balanced_presets_to_ask(preset: Preset, verdict: Verdict) -> None:
    """Ending one process carries ``destructive`` (item 2193); inside the workspace the aggressive preset leaves it."""
    assert decide(_info(("destructive",), risk="medium"), "task", False, preset, [], None).verdict == verdict


def test_an_ordinary_step_carries_the_aggressive_preset_through() -> None:
    """What the preset is for: work that is no one's call but the run's goes ahead."""
    decision = decide(_info(risk="low"), "task", False, "aggressive", [], None)
    assert (decision.verdict, decision.source) == ("allow", "preset"), decision
