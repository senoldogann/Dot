"""A helper's final check ends a reached goal as done, ``improve`` too (item 1946, the pre-push review of its merge with
main): the check cannot send the helper back, and a better result in reach is no failure."""

from dotagent.agent.helper_check import checked_end
from dotagent.agent.loop import RunOutcome
from dotagent.store.endings import GOAL_CHECK_MARK, GOAL_CHECK_UNAVAILABLE, HANDED_BACK_NOTE, classify_ending

_DONE: RunOutcome = RunOutcome(status="done", result="The cheapest flight is 120 EUR.", needs="")


def test_a_reached_goal_stands_and_one_not_reached_is_handed_back_with_the_answer_kept() -> None:
    """Item 2249: a goal the check finds not reached hands the part back to the run that asked, done, with the check's
    words (as item 2243 does for a helper's own finish); a check no model could answer fails it, the answer kept."""
    assert checked_end("achieved", "It is there.", _DONE) == _DONE
    assert checked_end("improve", "A later flight is 10 EUR cheaper.", _DONE) == _DONE
    back: RunOutcome = checked_end("continue", "No price was read.", _DONE)
    assert (back.status, back.result) == (
        "done",
        f"{_DONE.result}{GOAL_CHECK_MARK}{HANDED_BACK_NOTE} No price was read.",
    )
    assert classify_ending(back.status, back.result) == "handed_back"
    unchecked: RunOutcome = checked_end("error", f"{GOAL_CHECK_UNAVAILABLE} (no key)", _DONE)
    assert (
        unchecked.status == "failed" and classify_ending(unchecked.status, unchecked.result) == "goal_check_unavailable"
    )
